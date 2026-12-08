"""Keeps GitHub Releases tidy: only reels and posters still waiting to go out stay as their own release.

A puzzle's release (tag = puzzle id, holding <id>.mp4 + <id>.jpg) is KEPT while the puzzle is
  - Rendered (waiting for YouTube), or
  - Uploaded but not finished posting (Instagram/Facebook Reel or its poster not sent yet, or its publish
    day not over, since the noon poster and the Reel both read the file on that day).

Everything else is moved into an archive release and the puzzle's own release is deleted:
  - posted puzzles          -> "archive-YYYY-MM" (by publish month), e.g. archive-2026-12
  - test / preview renders,
    and old renders of puzzles that failed or are queued for a rebuild -> "archive-tests"

Files are copied and checked (same size) BEFORE the original release is deleted, and the puzzle's
video_url / image_url in puzzles/bank.json are pointed at the archive copy, so the tracker links keep working.

Usage:
  python pipeline/archive_releases.py            # do it
  python pipeline/archive_releases.py --dry-run  # only show what would move
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import load_bank, media_gh, media_repo, save_bank  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")
REPO = media_repo()                               # the public media repo once MEDIA_TOKEN is set
DL = f"https://github.com/{REPO}/releases/download"


def gh(*args, check=True):
    return media_gh(*args, check=check)


def releases():
    out = gh("api", f"repos/{REPO}/releases?per_page=100", "--paginate", "--jq",
             '.[] | {tag: .tag_name, assets: [.assets[] | {name, size}]}')
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def finished(p, today):
    """All channels have used the files: on YouTube, Reel sent to Instagram/Facebook, publish day over."""
    posted = p.get("social_posted") and "(test)" not in str(p.get("social_posted"))
    poster = p.get("image_posted") or p.get("image_error_tries", 0) >= 5   # every reel's poster goes out too
    return p.get("status") == "Uploaded" and posted and poster and (p.get("publish_date") or "9999") < today


def ensure_archive(tag, existing, dry):
    if tag in existing or dry:
        return
    month = tag.replace("archive-", "")
    title = ("Archive · test and rejected renders" if tag == "archive-tests"
             else f"Archive · {dt.date.fromisoformat(month + '-01'):%B %Y} · posted reels and posters")
    gh("release", "create", tag, "-R", REPO, "--title", title, "--latest=false",
       "--notes", "Reels (.mp4) and quiz posters (.jpg) moved here after posting, so the main Releases "
                  "list only shows what is still waiting to go out. Created by pipeline/archive_releases.py.")
    existing[tag] = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    today = dt.datetime.now(DUBAI).date().isoformat()
    bank = load_bank()
    by_id = {p["id"]: p for p in bank["puzzles"]}
    rels = releases()
    existing = {r["tag"]: r["assets"] for r in rels if r["tag"].startswith("archive-")}
    moved, kept = [], []
    for r in rels:
        tag = r["tag"]
        if tag.startswith(("archive-", "ff-", "nm-")):   # ff-*/nm-*: Flow & Formula and Numbers in Motion reels, not puzzles
            continue
        p = by_id.get(tag)
        if p and (p.get("status") == "Rendered" or (p.get("status") == "Uploaded" and not finished(p, today))):
            kept.append(tag)
            continue
        if p and finished(p, today):
            target, why = f"archive-{p['publish_date'][:7]}", "posted"
        else:
            target, why = "archive-tests", ("preview/test" if not p else f"old render, now {p.get('status')}")
        moved.append(f"{tag} -> {target} ({why})")
        if a.dry_run:
            continue
        ensure_archive(target, existing, a.dry_run)
        urls = {}
        with tempfile.TemporaryDirectory() as tmp:
            gh("release", "download", tag, "-R", REPO, "-D", tmp)
            for asset in r["assets"]:
                src = Path(tmp) / asset["name"]
                name = asset["name"] if tag == asset["name"].rsplit(".", 1)[0] else \
                    f"{tag}.{asset['name'].rsplit('.', 1)[-1]}"           # previews keep their own name
                dst = Path(tmp) / "up" / name
                dst.parent.mkdir(exist_ok=True)
                src.rename(dst)
                gh("release", "upload", target, str(dst), "-R", REPO, "--clobber")
                urls[asset["name"].rsplit(".", 1)[-1]] = f"{DL}/{target}/{name}"
        check = {x["name"]: x["size"] for x in releases_for(target)}
        for asset in r["assets"]:
            name = urls[asset["name"].rsplit(".", 1)[-1]].rsplit("/", 1)[-1]
            if check.get(name) != asset["size"]:
                raise RuntimeError(f"{tag}: {name} not found in {target} with the right size; original kept")
        gh("release", "delete", tag, "-R", REPO, "-y", "--cleanup-tag")
        if p:
            key_v, key_i = ("video_url", "image_url") if why == "posted" else ("old_render_url", "old_image_url")
            if why != "posted":                   # a rejected render must not be picked up as the puzzle's video
                p.pop("video_url", None)
                p.pop("image_url", None)
            if "mp4" in urls:
                p[key_v] = urls["mp4"]
            if "jpg" in urls:
                p[key_i] = urls["jpg"]
            p["archived"] = f"{target} ({today})"
            save_bank(bank)
    text = (f"Releases kept (waiting to go out): {len(kept)}\n" + "Archived:\n  " + "\n  ".join(moved)
            if moved else f"Releases kept (waiting to go out): {len(kept)}. Nothing to archive.")
    print(("DRY RUN\n" if a.dry_run else "") + text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("```\n" + text + "\n```\n")


def releases_for(tag):
    out = gh("api", f"repos/{REPO}/releases/tags/{tag}", "--jq", ".assets[] | {name, size}")
    return [json.loads(line) for line in out.splitlines() if line.strip()]


if __name__ == "__main__":
    main()
