"""Posts puzzles to Instagram and Facebook through the Make.com webhook.

Runs every 30 minutes at :07 and :37 (after the watchdog). Each run handles both kinds:
  reel   every Rendered/Uploaded puzzle whose slot has come and that hasn't been posted yet.
         A reel that failed (Make unreachable or answered with an error) is skipped, the others still
         go, and it is tried again at the next run. One that missed its day is retried from 09:00 the
         next day. After MAX_TRIES failures it stops and is listed in the "needs your action" issue.
  image  every reel's poster (Varun, 6 Dec 2026): all of a day's posters go from 12:00 that day, and any
         reel whose poster is missing (missed day, failed post) gets it from 09:00 the next day, retried
         like reels, so every posted reel also has its poster.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, config, load_bank, save_bank  # noqa: E402
from comments import comment_for  # noqa: E402
from hashtags import pick  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")
MAX_TRIES = 5
FIRST_SLOT = "09:00"                               # overdue reels are retried from this time the next day


def caption(p, cfg, kind="reel"):
    level = cfg["levels"][str(p["level"])]["name"]
    tags = " ".join(pick(p, kind))
    if kind == "image":
        when = ("The answer is in our Reel \U0001F3AC" if p.get("social_posted")
                else f"The answer drops in today's Reel at {p.get('publish_time', '19:00')} Dubai.")
        return (f"{p['puzzle']}\n\nCan you solve it? Comment your answer \U0001F447\n{when}\n\n"
                f"Level {p['level']} · {level} · Follow @curiousmindspuzzle for a new puzzle every day.\n\n{tags}")
    return (f"{p['puzzle']}\n\nComment your answer \U0001F447 Answer in the video.\n\n"
            f"Level {p['level']} · {level} · Follow @curiousmindspuzzle for a new puzzle every day.\n\n{tags}")


def latest(p, key):
    runs = p.get("test_runs") or []
    return p.get(key) or next((r.get(key) for r in reversed(runs) if r.get(key)), "")


def send(hook, payload):
    """Returns (ok, detail). Never raises: a failed post must not stop the others."""
    req = urllib.request.Request(hook, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode(errors="replace")[:200]
            return 200 <= r.status < 300, f"{r.status} {body}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code} {e.read()[:150]!r}"
    except Exception as e:                       # timeout, DNS, connection reset
        return False, f"{type(e).__name__}: {e}"[:200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="post just this puzzle now, whatever its date or status (test)")
    ap.add_argument("--kind", choices=["all", "reel", "image"], default="all")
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
    now = now_
    img_time = cfg.get("schedule", {}).get("image_post_time", "12:00")
    at = lambda t: now.replace(hour=int(t[:2]), minute=int(t[3:5]), second=0, microsecond=0)  # noqa: E731
    posted, failed = [], []
    kinds = ["reel", "image"] if a.kind == "all" else [a.kind]
    for kind in kinds:
        flag = "social_posted" if kind == "reel" else "image_posted"
        media_key = "video_url" if kind == "reel" else "image_url"
        err_key = "social_error" if kind == "reel" else "image_error"
        for p in bank["puzzles"]:
            if a.only:
                if p["id"] != a.only:
                    continue
            else:
                if p.get("status") not in ("Rendered", "Uploaded") or p.get(flag):
                    continue
                if p.get(f"{err_key}_tries", 0) >= MAX_TRIES:
                    continue                      # gave up: listed in the needs-your-action issue
                day = p.get("publish_date") or "9999"
                if kind == "reel":
                    if day > today:
                        continue
                    if day == today and now < at(p.get("publish_time") or "19:00"):
                        continue                  # its slot hasn't come yet
                    if day < today and now < at(FIRST_SLOT):
                        continue                  # missed its day: retried from the first slot
                else:                             # every reel's poster: today's from noon, missed ones next day
                    if day > today or (day == today and now < at(img_time)):
                        continue
                    if day < today and now < at(FIRST_SLOT):
                        continue
            url = latest(p, media_key)
            if not url:
                print(f"{p['id']}: no {kind} file yet; build it first.")
                continue
            payload = {"kind": kind, "id": p["id"], "video_url": latest(p, "video_url"),
                       "image_url": latest(p, "image_url"), "caption": caption(p, cfg, kind),
                       "youtube_url": (f"https://youtu.be/{latest(p, 'youtube_id')}" if latest(p, "youtube_id") else ""),
                       "level": p["level"], "only": "" if a.platform == "both" else a.platform,
                       "comment": comment_for(p) if kind == "reel" else ""}   # Make comments right after posting
            if a.dry_run:
                print(f"WOULD POST {kind} {p['id']} at {now:%Y-%m-%d %H:%M}: {url}\n  caption: {payload['caption'][:140]!r}")
                continue
            ok, detail = send(hook, payload)
            print(f"{p['id']} {kind}: {'sent' if ok else 'FAILED'} ({detail})")
            if ok:
                p[flag] = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M") + (" (test)" if a.only else "")
                p.pop(err_key, None)
                p.pop(f"{err_key}_tries", None)
                posted.append(f"{p['id']} {kind}")
            else:                                 # skip it; the next run tries again
                p[err_key] = detail
                p[f"{err_key}_tries"] = p.get(f"{err_key}_tries", 0) + 1
                failed.append(f"{p['id']} {kind} (try {p[f'{err_key}_tries']}/{MAX_TRIES}: {detail[:80]})")
            save_bank(bank)
    if a.dry_run:
        return
    save_bank(bank)
    try:
        import notify
        notify.update(bank, today)
    except Exception as e:
        print(f"notification skipped: {e}")
    save_bank(bank)
    text = (f"Posted to Make: {', '.join(posted) or 'nothing due'}"
            + (f"\nFailed, retried next run: {'; '.join(failed)}" if failed else ""))
    print(text)
    (ROOT / "samples").mkdir(exist_ok=True)
    (ROOT / "samples" / "last_social.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
