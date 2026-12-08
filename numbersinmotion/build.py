"""Numbers in Motion: render every "Ready to build" post that has a data file, put the MP4 on a GitHub
release (tag nm-001 ...), mark it Rendered. Separate from Curious Minds and Flow & Formula."""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from race import render

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = os.path.join(HERE, "bank.json")
REPO = os.environ.get("GITHUB_REPOSITORY", "varunssit-sudo/curiousminds-puzzles.")

def gh(*a):
    return subprocess.run(["gh", *a], check=True, capture_output=True, text=True).stdout

def main():
    only = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else None
    bank = json.load(open(BANK)); out = tempfile.mkdtemp()
    for p in bank["posts"]:
        if (only and p["id"] not in only) or (not only and p["status"] != "Ready to build"):
            continue
        if not p.get("data_file") or not os.path.exists(os.path.join(HERE, p["data_file"])):
            p["status"], p["notes"] = "Needs data", "No data file yet"
            continue
        try:
            path = render(p, os.path.join(HERE, p["data_file"]), out)
            tag = p["id"].lower()
            try:
                gh("release", "view", tag, "-R", REPO)
                gh("release", "upload", tag, path, "-R", REPO, "--clobber")
            except subprocess.CalledProcessError:
                gh("release", "create", tag, path, "-R", REPO, "--title", f"Numbers in Motion {p['id']}: {p['title']}",
                   "--notes", f"Numbers in Motion reel (Instagram). Source: {p['source']}. Not a Curious Minds puzzle.", "--latest=false")
            p["video_url"] = f"https://github.com/{REPO}/releases/download/{tag}/{os.path.basename(path)}"
            p["status"] = "Rendered"
            print("rendered", p["id"], p["video_url"])
        except Exception as e:
            p["status"], p["notes"] = "Failed", str(e)[:200]
            print("FAILED", p["id"], e)
    json.dump(bank, open(BANK, "w"), indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
