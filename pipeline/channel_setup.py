"""One-off channel setup through the YouTube API (safe to re-run).

- Sets channel keywords and default language/country.
- Marks the channel as not made for kids.
- Creates the three level playlists if they don't exist, and stores their ids
  in config/playlists.json for the upload step.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from youtube_upload import access_token  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
API = "https://www.googleapis.com/youtube/v3"
KEYWORDS = ('puzzles "brain teasers" riddles "logic puzzles" "math puzzles" "lateral thinking" '
            '"business puzzles" "procurement" "data puzzles" "curious minds" "can you solve this"')
PLAYLISTS = {
    "1": ("Level 1 · Quick Thinkers", "Quick riddles, number patterns and odd-one-out puzzles. Pause, think, comment."),
    "2": ("Level 2 · Brain Teasers", "Logic, lateral thinking and illusions for curious minds."),
    "3": ("Level 3 · Business Case", "Business, data, spend and procurement puzzles from the real world of work."),
}


def api(method, path, token, body=None):
    req = urllib.request.Request(f"{API}/{path}", method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": json.loads(e.read() or b"{}").get("error", {"code": e.code})}


def main():
    token = access_token()
    report = []

    ch = api("GET", "channels?part=id,snippet,brandingSettings,status&mine=true", token)
    if "error" in ch or not ch.get("items"):
        sys.exit(f"Could not read channel: {ch.get('error')}")
    channel = ch["items"][0]
    report.append(f"Channel: {channel['snippet']['title']} ({channel['id']})")

    branding = channel.get("brandingSettings", {})
    branding.setdefault("channel", {})
    branding["channel"].update({"keywords": KEYWORDS, "defaultLanguage": "en", "country": "AE"})
    res = api("PUT", "channels?part=brandingSettings", token, {"id": channel["id"], "brandingSettings": branding})
    report.append("Keywords: " + ("set" if "error" not in res else f"FAILED {res['error'].get('message', '')[:150]}"))

    res = api("PUT", "channels?part=status", token,
              {"id": channel["id"], "status": {"selfDeclaredMadeForKids": False}})
    report.append("Not made for kids: " + ("set" if "error" not in res else f"FAILED {res['error'].get('message', '')[:150]}"))

    existing = api("GET", "playlists?part=snippet&mine=true&maxResults=50", token)
    by_title = {p["snippet"]["title"]: p["id"] for p in existing.get("items", [])}
    ids = {}
    for level, (title, desc) in PLAYLISTS.items():
        if title in by_title:
            ids[level] = by_title[title]
            report.append(f"Playlist '{title}': already exists ({by_title[title]}, https://www.youtube.com/playlist?list={by_title[title]})")
            continue
        res = api("POST", "playlists?part=snippet,status", token,
                  {"snippet": {"title": title, "description": desc, "defaultLanguage": "en"},
                   "status": {"privacyStatus": "public"}})
        if "error" in res:
            report.append(f"Playlist '{title}': FAILED {res['error'].get('message', '')[:150]}")
        else:
            ids[level] = res["id"]
            report.append(f"Playlist '{title}': created ({res['id']}, https://www.youtube.com/playlist?list={res['id']})")
    (ROOT / "config" / "playlists.json").write_text(json.dumps(ids, indent=2) + "\n")

    text = "\n".join(report)
    print(text)
    (ROOT / "samples").mkdir(exist_ok=True)
    (ROOT / "samples" / "channel_setup.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
