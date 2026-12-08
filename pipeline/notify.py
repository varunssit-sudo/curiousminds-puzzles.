"""Tells Varun what needs his hand (YouTube, Instagram, Facebook), as a GitHub issue assigned to him (GitHub emails him).

After every YouTube upload run:
  1. Checks on YouTube which uploaded reels are still Private. Reels are uploaded with publishAt = their
     slot and YouTube makes them Public by itself (the API project is not locked to Private, tested
     8 Dec 2026), so only reels still Private more than 1 hour after their slot are listed, plus uploads
     with no slot (the weekly compilation, which Varun makes public himself).
     Reels that are now public are stamped "made_public" in the bank and drop off the list.
  2. Lists reels YouTube refused (daily upload limit or another error). They stay Rendered and are
     retried automatically at the next upload run; the issue gives the file link in case he wants
     to upload one by hand.
  3. Lists Instagram/Facebook posts that failed: still being retried, or given up after 5 tries.
One open issue, "Curious Minds: needs your action", is kept up to date (created, edited, closed when nothing
is left), so he gets one email when it opens and can tick items off in the Issues tab.
"""
import datetime as dt
import json
import os
import subprocess
import urllib.request
from zoneinfo import ZoneInfo

DUBAI = ZoneInfo("Asia/Dubai")
TITLE = "Curious Minds: needs your action"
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
    uploaded = [p for p in bank["puzzles"] + bank.get("compilations", []) if p.get("status") == "Uploaded"
                and p.get("youtube_id") and not p.get("made_public")]
    try:
        live = privacy_of([p["youtube_id"] for p in uploaded])
    except Exception as e:
        print(f"privacy check skipped: {e}")
        live = {}
    now = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")
    for p in uploaded:
        if live.get(p["youtube_id"]) == "public":
            p["made_public"] = now
    # the first comment goes up as soon as a video is public (YouTube refuses comments on Private videos)
    from comments import comment_for, youtube_comment
    for p in bank["puzzles"] + bank.get("compilations", []):
        if (p.get("made_public") or live.get(p.get("youtube_id")) == "public") and p.get("youtube_id") \
                and not p.get("yt_comment") and p.get("yt_comment_tries", 0) < 3:
            try:
                p["yt_comment"] = youtube_comment(p["youtube_id"], comment_for(p, compilation=p["id"].startswith("COMP-")))
                p.pop("yt_comment_error", None)
            except Exception as e:
                p["yt_comment_tries"] = p.get("yt_comment_tries", 0) + 1
                p["yt_comment_error"] = str(e)[:200]
                print(f"{p['id']}: YouTube comment failed: {p['yt_comment_error']}")
    # a scheduled reel goes Public on its own at publishAt; list it only if it is still Private 1 h later
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    private = sorted((p for p in uploaded if not p.get("made_public")
                      and (not p.get("publish_at") or p["publish_at"] <= cutoff)), key=slot)
    refused = sorted((p for p in bank["puzzles"] if p.get("status") == "Rendered" and p.get("youtube_error")
                      and (p.get("publish_date") or "9999") <= today), key=slot)

    review = [p for p in bank["puzzles"] if p.get("status") == "Needs review"]
    social = sorted((p for p in bank["puzzles"] if p.get("social_error") or p.get("image_error")), key=slot)
    lines = []
    if private:
        lines += ["### Still Private on YouTube: check and make public in Studio", ""]
        lines += [f"- [ ] **{slot(p)}** {p['id']}: [open in Studio](https://studio.youtube.com/video/"
                  f"{p['youtube_id']}/edit) · [watch](https://youtu.be/{p['youtube_id']})" for p in private]
        lines += ["", "Reels go Public on their own at their slot; these missed it (or have no slot, like the weekly "
                      "compilation). This list updates after every upload run and drops videos that are already public.", ""]
    if refused:
        lines += ["### YouTube refused these uploads", "",
                  "They stay queued and are retried automatically at the next upload run. "
                  "Nothing to do unless you want to upload one by hand.", ""]
        lines += [f"- **{slot(p)}** {p['id']}: {p['youtube_error'][:140]} · [video file]({p.get('video_url', '')})"
                  for p in refused]
    if review:
        lines += ["", "### New puzzles waiting for Claude's review", "",
                  f"{len(review)} puzzles from the Gemini top-up are not built until Claude has reviewed them. "
                  "Say \"review the new puzzles\" in a Claude chat (or let the scheduled review do it).", ""]
    if social:
        lines += ["", "### Instagram / Facebook posts that failed", "",
                  "Skipped and tried again at the next posting run (every 30 minutes) (a reel that missed its day is retried from 09:00 "
                  "the next day). After 5 failed tries it stops and needs a look, e.g. at the Make scenario.", ""]
        for p in social:
            for key, what in (("social_error", "Reel"), ("image_error", "Poster")):
                if p.get(key):
                    tries = p.get(f"{key}_tries", 0)
                    state = "GAVE UP, needs a look" if tries >= 5 else f"retrying ({tries}/5)"
                    lines.append(f"- **{slot(p)}** {p['id']} {what}: {state} · {p[key][:120]}")
    body = "\n".join(lines + ["", f"_Updated {now} Dubai by the posting pipeline._"])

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
            f"body=Updated: {len(private)} to make public, {len(refused)} refused by YouTube, "
            f"{len(social)} social posts failing, {len(review)} puzzles waiting for review.")
    elif found:
        _gh("api", "-X", "PATCH", f"repos/{repo}/issues/{found[0]}", "-f", f"body={body}\n\nAll done.",
            "-f", "state=closed")
    return lines
