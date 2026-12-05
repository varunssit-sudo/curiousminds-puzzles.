"""One-time move: copies every release (reels, posters, archives) from this repo to the public media repo,
checks each file arrived with the same size, then points every link in puzzles/bank.json at the new home.

Run by the "Move media to the public repo" workflow once the MEDIA_TOKEN secret is set. Safe to run again:
files already there are skipped. Originals are left in place (they are only removed by hand, if at all).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from common import load_bank, media_gh, media_repo, save_bank  # noqa: E402

SRC = os.environ.get("GITHUB_REPOSITORY", "varunssit-sudo/curiousminds-puzzles.")


def src_gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


def listing(gh, repo):
    out = gh("api", f"repos/{repo}/releases?per_page=100", "--paginate", "--jq",
             '.[] | {tag: .tag_name, name: .name, assets: [.assets[] | {name, size}]}')
    return {r["tag"]: r for r in (json.loads(x) for x in out.splitlines() if x.strip())}


def main():
    dst = media_repo()
    if not os.environ.get("MEDIA_TOKEN") or dst == SRC:
        sys.exit("MEDIA_TOKEN is not set: add it as an Actions secret first.")
    have = listing(media_gh, dst)
    moved = 0
    for tag, rel in listing(src_gh, SRC).items():
        there = {a["name"]: a["size"] for a in have.get(tag, {}).get("assets", [])}
        todo = [a for a in rel["assets"] if there.get(a["name"]) != a["size"]]
        if not todo:
            continue
        if tag not in have:
            media_gh("release", "create", tag, "-R", dst, "--title", rel["name"] or tag, "--latest=false",
                     "--notes", f"Moved from {SRC}.")
        with tempfile.TemporaryDirectory() as tmp:
            for a in todo:
                src_gh("release", "download", tag, "-R", SRC, "-p", a["name"], "-D", tmp, "--clobber")
                media_gh("release", "upload", tag, str(Path(tmp) / a["name"]), "-R", dst, "--clobber")
                moved += 1
        print(f"{tag}: {len(todo)} file(s) copied")
    # verify everything, then repoint links
    have = listing(media_gh, dst)
    for tag, rel in listing(src_gh, SRC).items():
        there = {a["name"]: a["size"] for a in have.get(tag, {}).get("assets", [])}
        missing = [a["name"] for a in rel["assets"] if there.get(a["name"]) != a["size"]]
        if missing:
            sys.exit(f"{tag}: {missing} did not arrive intact; links NOT changed. Run again.")
    old, new = f"https://github.com/{SRC}/releases/download/", f"https://github.com/{dst}/releases/download/"
    bank = load_bank()
    changed = 0
    for p in bank["puzzles"]:
        for k, v in list(p.items()):
            if isinstance(v, str) and v.startswith(old):
                p[k] = new + v[len(old):]
                changed += 1
    save_bank(bank)
    print(f"Copied {moved} file(s) to {dst}; repointed {changed} link(s) in the bank.")


if __name__ == "__main__":
    main()
