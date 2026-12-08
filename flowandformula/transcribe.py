"""Flow & Formula: transcribe each flowandformula/work/*.wav (16 kHz mono, made from the voiceover with ffmpeg) with word timings (faster-whisper) into <name>.words.json,
so music changes and captions can be placed on the right words."""
import glob, json, os, wave
import numpy as np
from faster_whisper import WhisperModel

model = WhisperModel("small.en", device="cpu", compute_type="int8")
for mp3 in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "*.wav"))):
    out = mp3[:-4] + ".words.json"  # input: 16 kHz mono 16-bit WAV
    if os.path.exists(out):
        continue
    with wave.open(mp3) as f:
        pcm = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
    segs, _ = model.transcribe(pcm, word_timestamps=True, vad_filter=False)
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for s in segs for w in s.words]
    json.dump({"text": " ".join(x["w"] for x in words), "words": words}, open(out, "w"), indent=1)
    print(os.path.basename(mp3), len(words), "words")
