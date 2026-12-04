"""Lists the custom (non-premade) voices on the ElevenLabs account and remaining credits."""
import json
import os
import urllib.error
import urllib.request

KEY = os.environ.get("ELEVENLABS_API_KEY", "")


def get(url):
    req = urllib.request.Request(url, headers={"xi-api-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code} {e.read()[:150]!r}"}


lines = []
voices = get("https://api.elevenlabs.io/v1/voices")
if "error" in voices:
    lines.append(f"Voices: {voices['error']}")
else:
    custom = [v for v in voices.get("voices", []) if v.get("category") != "premade"]
    lines.append(f"Custom voices: {len(custom)}")
    for v in custom:
        lines.append(f"- {v['name']} | id={v['voice_id']} | category={v.get('category')}")
sub = get("https://api.elevenlabs.io/v1/user/subscription")
if "error" not in sub:
    lines.append(f"Plan: {sub.get('tier')} | credits used {sub.get('character_count')} of {sub.get('character_limit')}")
else:
    lines.append(f"Subscription: {sub['error']}")
text = "\n".join(lines)
print(text)
os.makedirs("samples", exist_ok=True)
open("samples/eleven_voices.txt", "w").write(text + "\n")
