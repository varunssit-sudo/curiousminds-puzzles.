"""Uploads today's rendered puzzles to YouTube, scheduled for their slot (Dubai time).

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
    a = ap.parse_args()
    cfg = config()
    bank = load_bank()
    day = a.date or dt.datetime.now(DUBAI).date().isoformat()
    done = []
    for p in bank["puzzles"]:
        if p.get("status") != "Rendered" or p.get("publish_date") != day or not p.get("video_url"):
            continue
        try:
            with tempfile.TemporaryDirectory() as tmp:
                mp4 = os.path.join(tmp, f"{p['id']}.mp4")
                urllib.request.urlretrieve(p["video_url"], mp4)
                at = publish_time(p, cfg)
                vid = upload(mp4, title_for(p, cfg), description_for(p, cfg), "private", at, tags_for(p))
            try:
                add_to_playlist(vid, p["level"])
            except Exception as e:
                print(f"  playlist skipped: {e}")
            p.update({"status": "Uploaded", "youtube_id": vid, "publish_at": at,
                      "youtube_uploaded": dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")})
            done.append(f"{p['id']} -> https://youtu.be/{vid} ({at or 'private'})")
        except Exception as e:
            if "exceeded the number of videos" in str(e):
                p["youtube_error"] = "YouTube daily upload limit; retried at the next run"
                done.append(f"{p['id']} waiting: YouTube daily upload limit")
                save_bank(bank)
                break                             # no point trying the rest today
            p["youtube_error"] = f"{type(e).__name__}: {e}"[:200]
            done.append(f"{p['id']} FAILED: {p['youtube_error']}")
        save_bank(bank)
    print("\n".join(done) or f"Nothing to upload for {day}.")


if __name__ == "__main__":
    main()
