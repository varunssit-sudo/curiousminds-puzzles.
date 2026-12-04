"""Upload a video to the Curious Minds Puzzles YouTube channel.

Uses YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN from the environment.
Never prints credentials.

Usage:
  python pipeline/youtube_upload.py VIDEO.mp4 --title "..." --description "..." \
      [--privacy private|unlisted|public] [--publish-at 2026-12-10T15:00:00Z] [--tags a,b]
Prints the new video id.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"


def access_token():
    data = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=data), timeout=30) as r:
            return json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        body = json.load(e)
        sys.exit(f"Token refresh failed: HTTP {e.code} {body.get('error')} {body.get('error_description', '')}")


def upload(path, title, description, privacy, publish_at=None, tags=None, category="27"):
    token = access_token()
    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}
    if publish_at:
        status.update({"privacyStatus": "private", "publishAt": publish_at})
    meta = {
        "snippet": {"title": title[:100], "description": description[:5000],
                    "tags": tags or [], "categoryId": category},
        "status": status,
    }
    size = os.path.getsize(path)
    init = urllib.request.Request(UPLOAD_URL, data=json.dumps(meta).encode(), method="POST", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(size),
    })
    try:
        with urllib.request.urlopen(init, timeout=60) as r:
            location = r.headers["Location"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Upload start failed: HTTP {e.code} {e.read()[:400]!r}")
    with open(path, "rb") as fh:
        put = urllib.request.Request(location, data=fh.read(), method="PUT", headers={
            "Authorization": f"Bearer {token}", "Content-Type": "video/mp4"})
    try:
        with urllib.request.urlopen(put, timeout=600) as r:
            return json.load(r)["id"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Upload failed: HTTP {e.code} {e.read()[:400]!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--title", required=True)
    ap.add_argument("--description", default="")
    ap.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    ap.add_argument("--publish-at")
    ap.add_argument("--tags", default="")
    a = ap.parse_args()
    vid = upload(a.video, a.title, a.description, a.privacy, a.publish_at,
                 [t.strip() for t in a.tags.split(",") if t.strip()])
    print(vid)


if __name__ == "__main__":
    main()
