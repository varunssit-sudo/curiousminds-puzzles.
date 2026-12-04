"""Posts today's uploaded puzzles to Instagram and Facebook through the Make.com webhook.

Runs daily at the posting time. For every puzzle with status "Uploaded" whose
publish_date is today (Dubai) and that hasn't been posted yet, it sends the
video link and caption to Make, which posts a Reel to Instagram and the Facebook Page.
"""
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


def main():
    hook = os.environ.get("MAKE_WEBHOOK_URL", "")
    if not hook or hook == "REPLACE_ME":
        print("MAKE_WEBHOOK_URL not set yet; nothing posted.")
        return
    cfg = config()
    bank = load_bank()
    today = dt.datetime.now(DUBAI).date().isoformat()
    posted = []
    for p in bank["puzzles"]:
        if p.get("status") != "Uploaded" or p.get("social_posted") or p.get("publish_date") != today:
            continue
        payload = {"id": p["id"], "video_url": p.get("video_url", ""), "caption": caption(p, cfg),
                   "youtube_url": f"https://youtu.be/{p.get('youtube_id', '')}", "level": p["level"]}
        req = urllib.request.Request(hook, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            r.read()
        p["social_posted"] = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")
        posted.append(p["id"])
    save_bank(bank)
    text = f"Posted to Make: {', '.join(posted) or 'nothing due today'}"
    print(text)
    (ROOT / "samples").mkdir(exist_ok=True)
    (ROOT / "samples" / "last_social.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
