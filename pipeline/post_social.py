"""Posts today's uploaded puzzles to Instagram and Facebook through the Make.com webhook.

Runs daily at the posting time. For every puzzle with status "Uploaded" whose
publish_date is today (Dubai) and that hasn't been posted yet, it sends the
video link and caption to Make, which posts a Reel to Instagram and the Facebook Page.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, config, load_bank, save_bank  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")


def caption(p, cfg):
    level = cfg["levels"][str(p["level"])]["name"]
    return (f"{p['puzzle']}\n\nComment your answer \U0001F447 Answer in the video.\n\n"
            f"Level {p['level']} · {level}\nFollow @curiousmindspuzzle for a new puzzle every day.\n\n"
            "#puzzle #brainteaser #riddle #curiousminds #logicpuzzle #mathpuzzle")


def send(hook, payload):
    req = urllib.request.Request(hook, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.read().decode(errors="replace")[:200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="post just this puzzle now, whatever its date or status (test)")
    a = ap.parse_args()
    hook = os.environ.get("MAKE_WEBHOOK_URL", "")
    if not hook or hook == "REPLACE_ME":
        print("MAKE_WEBHOOK_URL not set yet; nothing posted.")
        return
    cfg = config()
    bank = load_bank()
    today = dt.datetime.now(DUBAI).date().isoformat()
    posted = []
    for p in bank["puzzles"]:
        if a.only:
            if p["id"] != a.only:
                continue
            runs = p.get("test_runs") or []
            url = p.get("video_url") or next((r.get("video_url") for r in reversed(runs) if r.get("video_url")), "")
            yt = p.get("youtube_id") or next((r.get("youtube_id") for r in reversed(runs) if r.get("youtube_id")), "")
            if not url:
                print(f"{a.only}: no video link yet; build it first.")
                continue
            payload = {"id": p["id"], "video_url": url, "caption": caption(p, cfg),
                       "youtube_url": f"https://youtu.be/{yt}", "level": p["level"]}
            status, body = send(hook, payload)
            print(f"{a.only}: Make answered {status} {body}")
            p["social_posted"] = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M") + " (test)"
            posted.append(p["id"])
            continue
        if p.get("status") != "Uploaded" or p.get("social_posted") or p.get("publish_date") != today:
            continue
        payload = {"id": p["id"], "video_url": p.get("video_url", ""), "caption": caption(p, cfg),
                   "youtube_url": f"https://youtu.be/{p.get('youtube_id', '')}", "level": p["level"]}
        send(hook, payload)
        p["social_posted"] = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")
        posted.append(p["id"])
    save_bank(bank)
    text = f"Posted to Make: {', '.join(posted) or 'nothing due today'}"
    print(text)
    (ROOT / "samples").mkdir(exist_ok=True)
    (ROOT / "samples" / "last_social.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
