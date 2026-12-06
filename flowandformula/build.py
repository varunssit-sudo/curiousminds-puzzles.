"""Flow & Formula: render every post marked "Ready to build" that has a scene in reels.py,
put the MP4 on a GitHub release (tag = post id, e.g. ff-001), mark it Rendered and rebuild the tracker.
Separate from the Curious Minds puzzle pipeline: own bank, own tracker, own releases (ff-*)."""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reels import REELS, render

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = os.path.join(HERE, "bank.json")
REPO = os.environ.get("GITHUB_REPOSITORY", "varunssit-sudo/curiousminds-puzzles.")

def gh(*a):
    return subprocess.run(["gh", *a], check=True, capture_output=True, text=True).stdout

def main():
    only = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else None
    bank = json.load(open(BANK))
    out = tempfile.mkdtemp()
    for p in bank["posts"]:
        if only and p["id"] not in only:
            continue
        if not only and p["status"] != "Ready to build":
            continue
        if p["id"] not in REELS:
            p["status"], p["notes"] = "Needs scene", "No scene in reels.py yet"
            continue
        try:
            path = render(p["id"], out)
            tag = p["id"].lower()
            try:
                gh("release", "view", tag, "-R", REPO)
                gh("release", "upload", tag, path, "-R", REPO, "--clobber")
            except subprocess.CalledProcessError:
                gh("release", "create", tag, path, "-R", REPO, "--title", f"Flow & Formula {p['id']}: {p['title']}",
                   "--notes", "Flow & Formula reel (Instagram). Not a Curious Minds puzzle.", "--latest=false")
            p["video_url"] = f"https://github.com/{REPO}/releases/download/{tag}/{os.path.basename(path)}"
            p["status"], p["notes"] = "Rendered", ""
            print("rendered", p["id"], p["video_url"])
        except Exception as e:
            p["status"], p["notes"] = "Failed", str(e)[:200]
            print("FAILED", p["id"], e)
    json.dump(bank, open(BANK, "w"), indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
