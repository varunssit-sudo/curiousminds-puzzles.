"""Flow & Formula: render the same sample line in each Azure Indian English voice, so Varun can pick one.
Writes flowandformula/voice_samples/<voice>.mp3; voices Azure doesn't offer in this region are skipped."""
import os, urllib.request, urllib.error
from xml.sax.saxutils import escape

TEXT = ("Still using VLOOKUP? Stop. Here's a better way. "
        "Type equals X LOOKUP. Pick the supplier ID you're searching for, select the ID column, then the name column. "
        "Press Enter. Done. Save this for your next report, and follow Flow and Formula for daily Excel tips.")
VOICES = ["en-IN-PrabhatNeural", "en-IN-NeerjaNeural", "en-IN-NeerjaExpressiveNeural", "en-IN-AaravNeural",
          "en-IN-KunalNeural", "en-IN-RehaanNeural", "en-IN-AartiNeural", "en-IN-AashiNeural"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_samples")
region, key = os.environ["AZURE_SPEECH_REGION"], os.environ["AZURE_SPEECH_KEY"]
os.makedirs(OUT, exist_ok=True)
for v in VOICES:
    ssml = (f"<speak version='1.0' xml:lang='en-IN'><voice name='{v}'><prosody rate='+5%'>{escape(TEXT)}</prosody>"
            "</voice></speak>")
    req = urllib.request.Request(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", data=ssml.encode(),
                                 method="POST", headers={"Ocp-Apim-Subscription-Key": key,
                                 "Content-Type": "application/ssml+xml",
                                 "X-Microsoft-OutputFormat": "audio-48khz-192kbitrate-mono-mp3",
                                 "User-Agent": "flowandformula"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        if len(data) > 2000:
            open(os.path.join(OUT, v.replace("en-IN-", "").replace("Neural", "") + ".mp3"), "wb").write(data)
            print("ok", v)
        else:
            print("skip", v, "empty")
    except urllib.error.HTTPError as e:
        print("skip", v, e.code)
