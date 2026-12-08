"""Flow & Formula: transcribe each flowandformula/work/*.mp3 with word timings (faster-whisper) into <name>.words.json,
so music changes and captions can be placed on the right words."""
import glob, json, os, subprocess
import numpy as np
from faster_whisper import WhisperModel

model = WhisperModel("small.en", device="cpu", compute_type="int8")
for mp3 in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "*.mp3"))):
    out = mp3[:-4] + ".words.json"
    if os.path.exists(out):
        continue
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", mp3, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    segs, _ = model.transcribe(np.frombuffer(pcm, np.float32), word_timestamps=True, vad_filter=False)
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for s in segs for w in s.words]
    json.dump({"text": " ".join(x["w"] for x in words), "words": words}, open(out, "w"), indent=1)
    print(os.path.basename(mp3), len(words), "words")
