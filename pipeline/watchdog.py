"""Watchdog: makes the daily timetable self-healing.

GitHub's scheduler often delays or drops timed runs. This runs inside the half-hourly posting workflow (so
any one of 48 chances a day is enough) and starts whatever is overdue:
  build    no build run started in the last 13 hours                  -> start "Build puzzles"
  upload   reels due today or earlier still Rendered, and no upload
           run started in the last 2 hours                            -> start "Upload today's videos to YouTube"
  archive  no archive run started in the last 25 hours                -> start "Archive posted reels"
Runs started by GITHUB_TOKEN through workflow_dispatch are allowed by GitHub, and every workflow is safe to
repeat (each only does work that isn't done yet).
"""
import datetime as dt
import json
import os
import subprocess
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import load_bank  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")
REPO = os.environ.get("GITHUB_REPOSITORY", "varunssit-sudo/curiousminds-puzzles.")
RULES = {"build.yml": 13, "publish-youtube.yml": 2, "archive-releases.yml": 25}   # hours


def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


def hours_since_last(workflow):
    """Hours since the newest run of this workflow started (queued and running count as just started)."""
    runs = json.loads(gh("api", f"repos/{REPO}/actions/workflows/{workflow}/runs?per_page=1",
                         "--jq", ".workflow_runs"))
    if not runs:
        return 1e9
    started = dt.datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00"))
    return (dt.datetime.now(dt.timezone.utc) - started).total_seconds() / 3600


def main():
    today = dt.datetime.now(DUBAI).date().isoformat()
    waiting = [p["id"] for p in load_bank()["puzzles"]
               if p.get("status") == "Rendered" and (p.get("publish_date") or "9999") <= today]
    for wf, limit in RULES.items():
        if wf == "publish-youtube.yml" and not waiting:
            continue
        age = hours_since_last(wf)
        if age >= limit:
            gh("workflow", "run", wf, "--ref", "main", "-R", REPO)
            print(f"started {wf}: last run {age:.1f} h ago (limit {limit} h)"
                  + (f"; waiting: {', '.join(waiting)}" if wf == "publish-youtube.yml" else ""))
        else:
            print(f"{wf}: ok, last run {age:.1f} h ago")


if __name__ == "__main__":
    main()
