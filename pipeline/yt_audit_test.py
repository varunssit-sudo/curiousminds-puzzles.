"""One-off check: does this API project still lock uploads to Private (unaudited project)?

Uploads a 5-second test clip as Private, switches it to Unlisted (never Public, so no subscriber
sees it), reads back what YouTube reports, then deletes the clip. Writes the result to
samples/yt_audit_test.txt and the run summary. Never prints credentials.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from youtube_upload import access_token, upload  # noqa: E402

API = "https://www.googleapis.com/youtube/v3"
lines = []


def log(s):
    print(s)
    lines.append(s)


def call(method, url, token, body=None):
    req = urllib.request.Request(url, method=method, headers={"Authorization": f"Bearer {token}",
                                                              "Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read()[:600].decode("utf-8", "replace")}


def status_of(vid, token):
    code, d = call("GET", f"{API}/videos?part=status&id={vid}", token)
    items = d.get("items") or []
    return items[0]["status"] if items else {"http": code, **d}


def main():
    token = access_token()
    with urllib.request.urlopen(f"https://oauth2.googleapis.com/tokeninfo?access_token={token}", timeout=30) as r:
        log(f"Token scopes: {json.load(r).get('scope')}")
    vid = None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            mp4 = os.path.join(tmp, "test.mp4")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=720x1280:d=5",
                            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "5", "-shortest",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", mp4], check=True)
            vid = upload(mp4, "API audit test - will be deleted", "Automatic test, deleted within minutes.",
                         "private")
        log(f"Uploaded test clip: {vid}")
        time.sleep(20)
        log(f"Status after upload: {json.dumps(status_of(vid, token))}")
        code, d = call("PUT", f"{API}/videos?part=status", token,
                       {"id": vid, "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False}})
        log(f"Switch to Unlisted: HTTP {code} -> {json.dumps(d.get('status') or d)[:600]}")
        time.sleep(20)
        st = status_of(vid, token)
        log(f"Status after switch: {json.dumps(st)}")
        verdict = ("NOT LOCKED: the API project can publish (switch away from Private worked)"
                   if st.get("privacyStatus") == "unlisted" else
                   "LOCKED: YouTube kept the upload Private, the audit is still needed")
        log(f"VERDICT: {verdict}")
    finally:
        if vid:
            code, d = call("DELETE", f"{API}/videos?id={vid}", token)
            log(f"Deleted test clip: HTTP {code} {d.get('error', '')}")
        with open("samples/yt_audit_test.txt", "w") as fh:
            fh.write("\n".join(lines) + "\n")
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
                fh.write("## YouTube API audit test\n\n```\n" + "\n".join(lines) + "\n```\n")


if __name__ == "__main__":
    main()
