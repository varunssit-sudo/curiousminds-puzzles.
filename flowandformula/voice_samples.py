"""Flow & Formula: render a voiceover sample (voice_samples.json: name, voices, pause_ms, and sections of lines each with its own rate/pitch) in each listed
Azure voice. Writes flowandformula/voice_samples/<Voice>-<name>.mp3; voices Azure doesn't offer are skipped."""
import json, os, urllib.request, urllib.error
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(HERE, "voice_samples.json")))
OUT = os.path.join(HERE, "voice_samples")
region, key = os.environ["AZURE_SPEECH_REGION"], os.environ["AZURE_SPEECH_KEY"]
os.makedirs(OUT, exist_ok=True)
pause = f"<break time='{cfg.get('pause_ms', 300)}ms'/>"
sections = cfg.get("sections") or [{"rate": cfg.get("rate", "+0%"), "pitch": "+0%", "lines": cfg["lines"]}]
body = pause.join(f"<prosody rate='{sec.get('rate', '+0%')}' pitch='{sec.get('pitch', '+0%')}'>"
                  + pause.join(escape(l) for l in sec["lines"]) + "</prosody>" for sec in sections)
for v in cfg["voices"]:
    ssml = (f"<speak version='1.0' xml:lang='en-IN'><voice name='{v}'>{body}</voice></speak>")
    req = urllib.request.Request(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", data=ssml.encode(),
                                 method="POST", headers={"Ocp-Apim-Subscription-Key": key,
                                 "Content-Type": "application/ssml+xml",
                                 "X-Microsoft-OutputFormat": "audio-48khz-192kbitrate-mono-mp3",
                                 "User-Agent": "flowandformula"})
    short = v.replace("en-IN-", "").replace("Neural", "")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        if len(data) > 2000:
            open(os.path.join(OUT, f"{short}-{cfg['name']}.mp3"), "wb").write(data)
            print("ok", v)
        else:
            print("skip", v, "empty")
    except urllib.error.HTTPError as e:
        print("skip", v, e.code)
