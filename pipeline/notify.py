"""Tells Varun what needs his hand on YouTube, as a GitHub issue assigned to him (GitHub emails him).

After every YouTube upload run:
  1. Checks on YouTube which uploaded reels are still Private (until the API audit is approved, every
     API upload stays Private and has to be made public by hand in YouTube Studio).
     Reels that are now public are stamped "made_public" in the bank and drop off the list.
  2. Lists reels YouTube refused (daily upload limit or another error). They stay Rendered and are
     retried automatically at the next upload run; the issue gives the file link in case he wants
     to upload one by hand.
One open issue, "YouTube: reels to make public", is kept up to date (created, edited, closed when nothing
is left), so he gets one email when it opens and can tick items off in the Issues tab.
"""
import datetime as dt
import json
import os
import subprocess
import urllib.request
from zoneinfo import ZoneInfo

DUBAI = ZoneInfo("Asia/Dubai")
TITLE = "YouTube: reels to make public"
OWNER = "varunssit-sudo"


def _gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout


def privacy_of(ids):
    """{video_id: privacyStatus} straight from YouTube (missing = deleted)."""
    from youtube_upload import access_token
    out, token = {}, access_token()
    for i in range(0, len(ids), 50):
        url = ("https://www.googleapis.com/youtube/v3/videos?part=status&id=" + ",".join(ids[i:i + 50]))
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            for item in json.load(r).get("items", []):
                out[item["id"]] = item["status"]["privacyStatus"]
    return out


def slot(p):
    return f"{p.get('publish_date', '')} {p.get('publish_time', '')}".strip()


def update(bank, today):
    """Refresh made_public stamps and the GitHub issue. Returns the lines it reported."""
    uploaded = [p for p in bank["puzzles"] if p.get("status") == "Uploaded" and p.get("youtube_id")
                and not p.get("made_public")]
    try:
        live = privacy_of([p["youtube_id"] for p in uploaded])
    except Exception as e:
        print(f"privacy check skipped: {e}")
        live = {}
    now = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")
    for p in uploaded:
        if live.get(p["youtube_id"]) == "public":
            p["made_public"] = now
    private = sorted((p for p in uploaded if not p.get("made_public")), key=slot)
    refused = sorted((p for p in bank["puzzles"] if p.get("status") == "Rendered" and p.get("youtube_error")
                      and (p.get("publish_date") or "9999") <= today), key=slot)

    lines = []
    if private:
        lines += ["### Make these public in YouTube Studio (they are uploaded as Private)", ""]
        lines += [f"- [ ] **{slot(p)}** {p['id']}: [open in Studio](https://studio.youtube.com/video/"
                  f"{p['youtube_id']}/edit) · [watch](https://youtu.be/{p['youtube_id']})" for p in private]
        lines += ["", "Set each to Public at its slot time (or schedule it there). This list updates after "
                      "every upload run and drops reels that are already public.", ""]
    if refused:
        lines += ["### YouTube refused these uploads", "",
                  "They stay queued and are retried automatically at the next upload run (05:00 / 11:00). "
                  "Nothing to do unless you want to upload one by hand.", ""]
        lines += [f"- **{slot(p)}** {p['id']}: {p['youtube_error'][:140]} · [video file]({p.get('video_url', '')})"
                  for p in refused]
    body = "\n".join(lines + ["", f"_Updated {now} Dubai by the upload workflow._"])

    if not os.environ.get("GITHUB_ACTIONS"):
        print(body)
        return lines
    found = json.loads(_gh("api", f"repos/{os.environ['GITHUB_REPOSITORY']}/issues?state=open&per_page=100",
                           "--jq", f'[.[] | select(.title == "{TITLE}") | .number]'))
    repo = os.environ["GITHUB_REPOSITORY"]
    if lines and not found:
        _gh("api", f"repos/{repo}/issues", "-f", f"title={TITLE}", "-f", f"body={body}",
            "-f", f"assignees[]={OWNER}")
    elif lines:
        _gh("api", "-X", "PATCH", f"repos/{repo}/issues/{found[0]}", "-f", f"body={body}")
        _gh("api", f"repos/{repo}/issues/{found[0]}/comments", "-f",
            f"body=Updated: {len(private)} to make public, {len(refused)} refused by YouTube.")
    elif found:
        _gh("api", "-X", "PATCH", f"repos/{repo}/issues/{found[0]}", "-f", f"body={body}\n\nAll done.",
            "-f", "state=closed")
    return lines
