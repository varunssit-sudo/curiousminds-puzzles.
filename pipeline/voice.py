"""Azure text-to-speech with a cache: each distinct line is synthesised once and reused.

Shared lines (hooks, prompt, outro) live in assets/voice and are committed, so they are
generated only once for the whole channel. Per-puzzle lines go to out/voice.
"""
import hashlib
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

from common import OUT, VOICE_CACHE, config


def _ssml(text, voice, rate):
    # text may contain <break time='..'/> tags; everything else is escaped
    parts = text.split("<break")
    body = escape(parts[0])
    for p in parts[1:]:
        tag, rest = p.split("/>", 1)
        body += f"<break{tag}/>" + escape(rest)
    return (f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'>"
            f"<voice name='{voice}'><prosody rate='{rate}'>{body}</prosody></voice></speak>")


def _provider():
    cfg = config()["voice"]
    if cfg.get("provider") == "elevenlabs" and os.environ.get("ELEVENLABS_API_KEY", "REPLACE_ME") != "REPLACE_ME":
        return "elevenlabs", cfg["elevenlabs_voice_id"]
    return "azure", cfg["azure_voice"]


def _eleven(text, voice_id, cfg):
    import re
    # ElevenLabs understands <break time="1.0s" />; convert our ms breaks
    text = re.sub(r"<break time='(\d+)ms'/>", lambda m: f'<break time="{int(m.group(1)) / 1000:.1f}s" />', text)
    body = json.dumps({"text": text, "model_id": cfg.get("elevenlabs_model", "eleven_multilingual_v2"),
                       "voice_settings": cfg.get("elevenlabs_settings", {"stability": 0.5, "similarity_boost": 0.8})})
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128",
        data=body.encode(), method="POST",
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json",
                 "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs TTS failed: HTTP {e.code} {e.read()[:200]!r}") from None


def synth(text, shared=False, rate="-3%"):
    """Return path to an mp3 of `text` spoken by the channel voice (cached)."""
    cfg = config()["voice"]
    provider, voice = _provider()
    key = hashlib.sha1(f"{provider}|{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    folder = VOICE_CACHE if shared else OUT / "voice"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{key}.mp3"
    if path.exists() and path.stat().st_size > 2000:
        return path
    if provider == "elevenlabs":
        path.write_bytes(_eleven(text, voice, cfg))
        _index(path, text, shared)
        return path
    region, keyv = os.environ["AZURE_SPEECH_REGION"], os.environ["AZURE_SPEECH_KEY"]
    req = urllib.request.Request(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        data=_ssml(text, voice, rate).encode("utf-8"), method="POST",
        headers={"Ocp-Apim-Subscription-Key": keyv, "Content-Type": "application/ssml+xml",
                 "X-Microsoft-OutputFormat": "audio-48khz-192kbitrate-mono-mp3",
                 "User-Agent": "curiousminds-puzzles"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            path.write_bytes(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Azure TTS failed: HTTP {e.code}") from None
    _index(path, text, shared)
    return path


def _index(path, text, shared):
    if shared:
        index = VOICE_CACHE / "index.json"
        data = json.loads(index.read_text()) if index.exists() else {}
        data[path.name] = text
        index.write_text(json.dumps(data, indent=2) + "\n")


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(n):
    """Integer to English words (up to billions): 1250 -> one thousand two hundred fifty."""
    n = int(n)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else "-" + ONES[n % 10])
    if n < 1000:
        return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + words(n % 100))
    for size, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= size:
            return words(n // size) + " " + name + ("" if n % size == 0 else " " + words(n % size))
    return str(n)


def spoken_money(text):
    """Make dollar amounts read naturally: $0.50 -> fifty cents, $10.50 -> ten dollars and fifty cents,
    $1,200,000 -> one million two hundred thousand dollars."""
    import re

    def rep(m):
        whole, cents = m.group(1).replace(",", ""), m.group(2)
        c = int(cents) if cents else 0
        if whole in ("", "0"):
            return f"{words(c)} cent{'s' if c != 1 else ''}" if c else "zero dollars"
        w = f"{words(whole)} dollar{'s' if int(whole) != 1 else ''}"
        return f"{w} and {words(c)} cent{'s' if c != 1 else ''}" if c else w

    scale = {"k": "thousand", "m": "million", "b": "billion", "bn": "billion"}

    def rep_scaled(m):                            # $1M -> one million dollars, $2.5K -> two point five thousand dollars
        num, unit = m.group(1).replace(",", ""), scale[m.group(2).lower()]
        if "." in num:
            a, b = num.split(".", 1)
            spoken = f"{words(a or '0')} point {' '.join(words(d) for d in b)}"
        else:
            spoken = words(num)
        return f"{spoken} {unit} dollars"

    text = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)\s*(bn|[kKmMbB])\b", rep_scaled, text)
    return re.sub(r"\$(\d[\d,]*|)(?:\.(\d{2}))?", rep, text)


SYMBOLS = [("→", " to "), ("->", " to "), ("×", " times "), ("÷", " divided by "), ("²", " squared"),
           ("³", " cubed"), (" = ", " equals "), ("=", " equals "), (" + ", " plus "), (" − ", " minus "),
           ("%", " percent"), ("&", " and "), ("≈", " about "), ("…", "..."), ("–", ", "), ("—", ", "),
           (" v ", " versus "), ("½", " a half"), ("¼", " a quarter"), ("°", " degrees")]


def spoken_text(text):
    """Everything the voice reads: money in words, symbols as words, no stray characters."""
    import re
    parts = re.split(r"(<[^>]+>)", spoken_money(text))   # keep <break .../> tags untouched
    for i, part in enumerate(parts):
        if part.startswith("<"):
            continue
        for a, b in SYMBOLS:
            part = part.replace(a, b)
        part = re.sub(r"(\d)\s*x\s*(\d)", r"\1 times \2", part)            # 3 x 4
        for short, full in (("mins?", "minutes"), ("hrs?", "hours"), ("secs?", "seconds"), ("km", "kilometres"),
                            ("kg", "kilos"), ("cm", "centimetres"), ("m", "metres"), ("L", "litres")):
            part = re.sub(rf"(\d)\s*{short}\b", rf"\1 {full}", part)    # "30 min" was voiced "30 men"
        part = re.sub(r"\b1 (minute|hour|second|kilometre|kilo|centimetre|metre|litre)s\b", r"1 \1", part)
        # clock times: "11:00" was voiced "11-deen", "3:15" -> "three fifteen"
        part = re.sub(r"\b(\d{1,2}):00\b", lambda m: f"{words(m.group(1))} o'clock", part)
        part = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: f"{words(m.group(1))} {words(m.group(2).lstrip('0') or '0')}"
                      if not m.group(2).startswith("0") else f"{words(m.group(1))} oh {words(m.group(2)[1])}", part)
        # signed steps: "+2, +3" was voiced "plus two slash three"
        part = re.sub(r"(?<![\w)])\+(\d+)", r"plus \1", part)
        part = re.sub(r"(?<![\w)])[−-](\d+)\b(?=\s*[,.;]|\s*$)", r"minus \1", part)
        # thousands with commas: "1,500" was voiced "way 500"
        part = re.sub(r"\b\d{1,3}(?:,\d{3})+\b", lambda m: words(m.group(0).replace(",", "")), part)
        parts[i] = part
    out = "".join(parts)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out.strip()
