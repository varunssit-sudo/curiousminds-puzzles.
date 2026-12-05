"""First comment for every reel, posted by the channel itself to start the conversation (YouTube rewards
comments, and a question under a reel gets people answering).

  - If the puzzle has a known "trap" (the most common wrong answer, picked by Gemini in the batched answer
    check), the comment names it: "Most people say 10 cents 🤔 What did you get?"
  - Otherwise one of a few rotating prompts, chosen by puzzle id so it is stable.
A puzzle can set its own "comment" in the bank to override both.

Instagram and Facebook: post_social.py sends the text to Make, whose scenario comments right after posting.
YouTube: comments can't go on Private videos, so notify.py posts it the moment a reel is seen Public.
"""
import hashlib
import json
import urllib.error
import urllib.request

ROTATING = [
    "Did you get it before the timer ran out? ✅ or ❌ 👇",
    "Be honest: what was your FIRST answer? 👇",
    "Too easy or tricky? Tell me your answer below 👇",
    "Tag a friend who would get this wrong 😄",
    "Which level should we do more of: Quick Thinkers, Brain Teasers or Business Case? 👇",
]


def comment_for(p, compilation=False):
    if p.get("comment"):
        return p["comment"]
    if compilation:
        return f"How many did you get out of {len(p.get('puzzles', []))}? Drop your score below 👇"
    if p.get("trap"):
        return f"Most people say {p['trap']} 🤔 What did you get? 👇"
    k = int(hashlib.sha1(p["id"].encode()).hexdigest(), 16) % len(ROTATING)
    return ROTATING[k]


def youtube_comment(video_id, text):
    """Top-level comment from the channel on its own video. Returns the comment id."""
    from youtube_upload import access_token
    body = json.dumps({"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}})
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/commentThreads?part=snippet",
                                 data=body.encode(), method="POST",
                                 headers={"Authorization": f"Bearer {access_token()}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["id"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {e.read()[:200]!r}") from None
