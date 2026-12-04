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
from hashtags import pick  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")


def caption(p, cfg, kind="reel"):
    level = cfg["levels"][str(p["level"])]["name"]
    tags = " ".join(pick(p, kind))
    if kind == "image":
        return (f"{p['puzzle']}\n\nCan you solve it? Comment your answer \U0001F447\n"
                f"The answer drops in tonight's Reel at {p.get('publish_time', '19:00')} Dubai.\n\n"
                f"Level {p['level']} · {level} · Follow @curiousmindspuzzle for a new puzzle every day.\n\n{tags}")
    return (f"{p['puzzle']}\n\nComment your answer \U0001F447 Answer in the video.\n\n"
            f"Level {p['level']} · {level} · Follow @curiousmindspuzzle for a new puzzle every day.\n\n{tags}")


def latest(p, key):
    runs = p.get("test_runs") or []
    return p.get(key) or next((r.get(key) for r in reversed(runs) if r.get(key)), "")


def send(hook, payload):
    req = urllib.request.Request(hook, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.read().decode(errors="replace")[:200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="post just this puzzle now, whatever its date or status (test)")
    ap.add_argument("--kind", choices=["reel", "image"], default="reel")
    ap.add_argument("--at", help="simulate this Dubai time, e.g. '2026-12-05 14:05' (with --dry-run)")
    ap.add_argument("--dry-run", action="store_true", help="show what would be posted; send nothing")
    ap.add_argument("--platform", choices=["both", "instagram", "facebook"], default="both",
                    help="post to one platform only (for tests)")
    a = ap.parse_args()
    hook = os.environ.get("MAKE_WEBHOOK_URL", "") or ("dry-run" if a.dry_run else "")
    if not hook or hook == "REPLACE_ME":
        print("MAKE_WEBHOOK_URL not set yet; nothing posted.")
        return
    cfg = config()
    bank = load_bank()
    now_ = dt.datetime.strptime(a.at, "%Y-%m-%d %H:%M").replace(tzinfo=DUBAI) if a.at else dt.datetime.now(DUBAI)
    today = now_.date().isoformat()
    flag = "social_posted" if a.kind == "reel" else "image_posted"
    media_key = "video_url" if a.kind == "reel" else "image_url"
    now = now_
    img_time = cfg.get("schedule", {}).get("image_post_time", "12:00")
    posted = []
    todays = [p for p in bank["puzzles"] if p.get("publish_date") == today]
    for p in bank["puzzles"]:
        if a.only:
            if p["id"] != a.only:
                continue
        else:
            if p.get("status") not in ("Rendered", "Uploaded") or p.get(flag) or p.get("publish_date") != today:
                continue
            if a.kind == "reel":
                hh, mm = map(int, (p.get("publish_time") or "19:00").split(":"))
                if now < now.replace(hour=hh, minute=mm, second=0, microsecond=0):
                    continue                      # its slot hasn't come yet
            else:
                hh, mm = map(int, img_time.split(":"))
                evening = max(todays, key=lambda x: x.get("publish_time", "19:00"))
                if p is not evening or now < now.replace(hour=hh, minute=mm, second=0, microsecond=0):
                    continue                      # one image a day: the evening puzzle, at noon
        url = latest(p, media_key)
        if not url:
            print(f"{p['id']}: no {a.kind} file yet; build it first.")
            continue
        payload = {"kind": a.kind, "id": p["id"], "video_url": latest(p, "video_url"), "image_url": latest(p, "image_url"),
                   "caption": caption(p, cfg, a.kind), "youtube_url": f"https://youtu.be/{latest(p, 'youtube_id')}",
                   "level": p["level"], "only": "" if a.platform == "both" else a.platform}
        if a.dry_run:
            print(f"WOULD POST {a.kind} {p['id']} at {now:%Y-%m-%d %H:%M}: {url}\n  caption: {payload['caption'][:140]!r}")
            continue
        status, body = send(hook, payload)
        print(f"{p['id']} {a.kind}: Make answered {status} {body}")
        p[flag] = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M") + (" (test)" if a.only else "")
        posted.append(p["id"])
    if a.dry_run:
        return
    save_bank(bank)
    text = f"Posted {a.kind} to Make: {', '.join(posted) or 'nothing due today'}"
    print(text)
    (ROOT / "samples").mkdir(exist_ok=True)
    (ROOT / "samples" / "last_social.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
