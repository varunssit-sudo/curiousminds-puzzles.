"""Uploads rendered puzzles to YouTube in build order: first built, first uploaded.

Every Rendered puzzle whose publish date is today or earlier is uploaded, oldest slot first, so a video
that missed its day (e.g. YouTube's daily limit) goes out at the next run instead of waiting forever.
Today's are scheduled for their slot (Dubai time) and YouTube makes them Public then; overdue ones go up
Public straight away.

Runs daily before the first slot. Videos were rendered ahead of time by build.py and parked
on GitHub releases, so this step only downloads and uploads: a few uploads a day, well inside
YouTube's daily upload limit.
"""
import argparse
import datetime as dt
import os
import sys
import tempfile
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import config, load_bank, save_bank  # noqa: E402
from build import add_to_playlist, description_for, publish_time, tags_for, title_for  # noqa: E402
from youtube_upload import upload  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="Dubai date to upload (default today)")
    ap.add_argument("--ids", help="upload just these rendered puzzles now, comma-separated (ad hoc)")
    a = ap.parse_args()
    cfg = config()
    bank = load_bank()
    day = a.date or dt.datetime.now(DUBAI).date().isoformat()
    done = []
    ids = {x.strip() for x in (a.ids or "").split(",") if x.strip()}
    queue = [p for p in bank["puzzles"] if p.get("status") == "Rendered" and p.get("video_url")
             and (p["id"] in ids if ids else
                  p.get("publish_date") and (p["publish_date"] == day if a.date else p["publish_date"] <= day))]
    queue.sort(key=lambda p: (p["publish_date"], p.get("publish_time") or "99:99", p.get("last_built") or ""))
    for p in queue:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                mp4 = os.path.join(tmp, f"{p['id']}.mp4")
                urllib.request.urlretrieve(p["video_url"], mp4)
                at = publish_time(p, cfg)
                # scheduled: Private until publishAt (YouTube makes it Public at the slot); slot passed: Public now
                vid = upload(mp4, title_for(p, cfg), description_for(p, cfg), "private" if at else "public", at,
                             tags_for(p))
            try:
                add_to_playlist(vid, p["level"])
            except Exception as e:
                print(f"  playlist skipped: {e}")
            p.pop("youtube_error", None)
            p.update({"status": "Uploaded", "youtube_id": vid, "publish_at": at,
                      "youtube_uploaded": dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")})
            done.append(f"{p['id']} -> https://youtu.be/{vid} ({at or 'public now'})")
        except Exception as e:
            if "exceeded the number of videos" in str(e) or "uploadLimitExceeded" in str(e):
                waiting = queue[queue.index(p):]  # this one and every one after it: retried next run
                for q in waiting:
                    q["youtube_error"] = "YouTube refused: daily upload limit reached; retried at the next run"
                done.append(f"{', '.join(q['id'] for q in waiting)} waiting: YouTube daily upload limit")
                save_bank(bank)
                break                             # no point trying the rest today
            p["youtube_error"] = f"{type(e).__name__}: {e}"[:200]
            done.append(f"{p['id']} FAILED: {p['youtube_error']}")
        save_bank(bank)
    print("\n".join(done) or f"Nothing to upload up to {day}.")
    # tell Varun what needs his hand: reels still Private after their slot, and uploads YouTube refused
    import notify
    try:
        notify.update(bank, dt.datetime.now(DUBAI).date().isoformat())
    except Exception as e:
        print(f"notification skipped: {e}")
    save_bank(bank)


if __name__ == "__main__":
    main()
