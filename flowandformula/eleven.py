"""Flow & Formula: render voiceover sections with ElevenLabs (per-section, cached by content hash).
Reads flowandformula/eleven_jobs.json: {"voice_id", "models": [first that works], "jobs": [{"id", "text",
"previous_text"?, "next_text"?}]}. Writes flowandformula/audio/<id>.mp3 and audio/<id>.json (model, chars, hash).
A section whose text, voice and model haven't changed is skipped, so only edited sections are re-billed."""
import hashlib, json, os, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(HERE, "eleven_jobs.json")))
OUT = os.path.join(HERE, "audio")
os.makedirs(OUT, exist_ok=True)
KEY = os.environ["ELEVENLABS_API_KEY"]


def call(job, model):
    body = {"text": job["text"], "model_id": model}
    for k in ("previous_text", "next_text"):
        if job.get(k):
            body[k] = job[k]
    if cfg.get("voice_settings"):
        body["voice_settings"] = cfg["voice_settings"]
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{cfg['voice_id']}?output_format=mp3_44100_128",
        data=json.dumps(body).encode(), method="POST",
        headers={"xi-api-key": KEY, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read(), r.headers.get("character-cost") or r.headers.get("x-character-count")


for job in cfg["jobs"]:
    h = hashlib.sha1(json.dumps([job, cfg["voice_id"], cfg["models"]], sort_keys=True).encode()).hexdigest()[:12]
    meta_path = os.path.join(OUT, job["id"] + ".json")
    if os.path.exists(meta_path) and json.load(open(meta_path)).get("hash") == h:
        print("cached", job["id"]); continue
    for model in cfg["models"]:
        try:
            audio, cost = call(job, model)
            open(os.path.join(OUT, job["id"] + ".mp3"), "wb").write(audio)
            json.dump({"hash": h, "model": model, "chars": len(job["text"]), "cost": cost, "text": job["text"]},
                      open(meta_path, "w"), indent=1)
            print("ok", job["id"], model, cost); break
        except urllib.error.HTTPError as e:
            print("fail", job["id"], model, e.code, e.read()[:300].decode("utf-8", "ignore"))
