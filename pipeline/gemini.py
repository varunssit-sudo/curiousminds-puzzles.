"""Gemini helpers: independent answer check and video review. Free tier, thinking off."""
import base64
import json
import os
import re
import urllib.error
import urllib.request

from common import config

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


FALLBACKS = ["gemini-flash-lite-latest", "gemini-3.5-flash-lite"]


def _call(parts, max_tokens=300, json_mode=False):
    import time
    models = [config()["review"]["model"]] + FALLBACKS
    last, data = "", None
    for attempt in range(8):
        model = models[min(attempt // 2, len(models) - 1)]
        gen = {"maxOutputTokens": max_tokens, "temperature": 0.2}
        if model == models[0]:
            gen["thinkingConfig"] = {"thinkingBudget": 0}
        if json_mode:
            gen["responseMimeType"] = "application/json"
        body = json.dumps({"contents": [{"parts": parts}], "generationConfig": gen}).encode()
        req = urllib.request.Request(f"{BASE}/{model}:generateContent", data=body,
                                     headers={"Content-Type": "application/json",
                                              "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.load(r)
            break
        except urllib.error.HTTPError as e:
            last = f"Gemini HTTP {e.code} ({model}): {e.read()[:150]!r}"
            if e.code in (401, 403):
                raise RuntimeError(last) from None
        except Exception as e:  # timeouts
            last = f"Gemini {type(e).__name__} ({model})"
        time.sleep(8 + 8 * attempt)
    if data is None:
        raise RuntimeError(last)
    cand = (data.get("candidates") or [{}])[0]
    return " ".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []) if not p.get("thought")).strip()


def check_answer(puzzle, answer, reason=""):
    """Solve independently, then judge equivalence. Returns (ok, model_answer).
    The channel's explanation (reason) is given to the judge, so a short answer such as "Use heat"
    still matches a solver that wrote out the full method."""
    solved = _call([{"text": "Solve this puzzle. Reason briefly, then give the final answer on the last line "
                             f"starting with 'ANSWER:'.\n\n{puzzle}"}], max_tokens=600)
    m = re.search(r"ANSWER:\s*(.+)", solved)
    mine = m.group(1).strip() if m else solved[-200:]
    expl = f"\nExplanation of answer A: {reason}" if reason else ""
    verdict = _call([{"text": "Do these two answers to the same puzzle reach the same solution? Treat a short answer "
                              "and a fuller method or explanation of the same idea as the same. "
                              "Reply with only YES or NO.\n"
                              f"Puzzle: {puzzle}\nAnswer A: {answer}{expl}\nAnswer B: {mine}"}], max_tokens=5)
    return verdict.upper().startswith("YES"), mine


def check_batch(items):
    """Answer check + visuals for up to 10 puzzles in TWO Gemini calls (instead of 4 calls a puzzle).
    items: [{"puzzle": text Gemini solves, "answer": ours, "reason": ours}].
    Call 1 solves every puzzle on its own (our answers are NOT shown) and picks a teaser title, 2-3 picture
    emojis and an answer emoji. Call 2 judges each of Gemini's answers against ours.
    Returns [{"ok", "gemini_answer", "title", "emojis", "answer_emoji"}] in the same order."""
    listing = "\n".join(f"{i + 1}. {it['puzzle']}" for i, it in enumerate(items))
    raw = _call([{"text": (
        "Solve each puzzle below on its own. Reason briefly in your head, then give the final answer only. "
        "Also give, for a vertical video: a catchy 2-4 word title that teases the puzzle WITHOUT giving the answer "
        "(like 'KEYS BUT NO LOCKS'); 2 or 3 common emoji that picture the objects in the puzzle, never one that "
        "gives the answer away; one common emoji that pictures the answer; and the most common WRONG answer people "
        "give at first (the trap), or an empty string if there is no typical wrong answer. "
        'Reply as JSON: {"results": [{"n": 1, "answer": "...", "title": "...", "emojis": ["..", ".."], '
        '"answer_emoji": "..", "trap": "..."}, ...]} with one entry per puzzle, in order.\n\n' + listing)}],
        max_tokens=250 * len(items) + 200, json_mode=True)
    solved = {int(r.get("n", i + 1)): r for i, r in enumerate(json.loads(raw).get("results", []))}
    pairs = "\n".join(
        f"{i + 1}. Puzzle: {it['puzzle']}\n   Answer A: {it['answer']}"
        + (f" (explanation: {it['reason']})" if it.get("reason") else "")
        + f"\n   Answer B: {solved.get(i + 1, {}).get('answer', '')}" for i, it in enumerate(items))
    raw = _call([{"text": (
        "For each numbered puzzle, do Answer A and Answer B reach the same solution? Treat a short answer and a "
        "fuller method or explanation of the same idea as the same. An empty Answer B is NO. "
        'Reply as JSON: {"same": [true, false, ...]} with one value per puzzle, in order.\n\n' + pairs)}],
        max_tokens=20 * len(items) + 50, json_mode=True)
    same = json.loads(raw).get("same", [])
    out = []
    for i in range(len(items)):
        r = solved.get(i + 1, {})
        em = [e for e in r.get("emojis", []) if isinstance(e, str) and 0 < len(e) <= 8][:3]
        ae = r.get("answer_emoji")
        out.append({"ok": bool(same[i]) if i < len(same) else False,
                    "gemini_answer": str(r.get("answer", ""))[:200],
                    "title": str(r.get("title", "")).strip()[:40] or None,
                    "emojis": [("📒" if e == "📓" else e) for e in em],
                    "answer_emoji": ae if isinstance(ae, str) and 0 < len(ae) <= 8 else None,
                    "trap": str(r.get("trap") or "").strip()[:40] or None})
    return out


def review(frames, script, level_name):
    """Score the rendered video from key frames + script. Returns (score, notes)."""
    parts = [{"text": (
        "You are reviewing a vertical YouTube Short for a puzzle channel called Curious Minds Puzzles "
        f"(series: {level_name}). Below are key frames (hook, puzzle, timer, reveal, outro) and the voice script. "
        "Score 1-10 for: puzzle text fully readable and not cut off, correct and clear answer, clean layout, "
        "nothing confusing or misleading, suitable for a general audience. "
        'Reply as JSON: {"score": number, "issues": [short strings]}.\n\nScript:\n' + script)}]
    for f in frames:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f).decode()}})
    raw = _call(parts, max_tokens=400, json_mode=True)
    try:
        data = json.loads(raw)
        return float(data.get("score", 0)), data.get("issues", [])
    except Exception:
        m = re.search(r"(\d+(?:\.\d+)?)", raw)
        return (float(m.group(1)) if m else 0.0), [raw[:200]]


def review_audio(media_path, script):
    """Listen to the finished soundtrack and compare it with the script.
    Returns (score, issues). Mispronounced words, numbers, money or symbols are critical."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        mp3 = os.path.join(tmp, "a.mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(media_path), "-vn", "-ac", "1", "-ar", "22050",
                        "-b:a", "48k", mp3], check=True)
        data = base64.b64encode(open(mp3, "rb").read()).decode()
    parts = [{"text": (
        "Listen to this puzzle video's soundtrack (voice over music and sound effects). Compare what is SAID with "
        "the script below. Check every word, and especially numbers, money amounts (US dollars and cents), "
        "percentages and symbols: they must be spoken naturally and correctly (e.g. '$0.50' as 'fifty cents', "
        "'$100 to $120' not 'arrow'). Also check the voice is clear and not cut off, garbled or drowned by music. "
        "Your own transcript may write numbers as digits: '70 dollars' and 'seventy dollars' are the SAME, so never "
        "flag digits versus words, punctuation, quotation marks, capitals or small pauses. Only flag a real problem a "
        "listener would notice: a word or number pronounced wrongly, a word or line skipped or added, garbled or "
        "cut-off speech, or the voice drowned by music. If you are not sure, do not flag it. "
        "Score 1-10 (10 = every line clear and correct). A real mispronounced, skipped or garbled word caps the "
        "score at 6. "
        'Reply as JSON: {"score": number, "issues": [short strings quoting the exact wrong words]}.\n\n'
        "Script:\n" + re.sub(r"<[^>]+>", "", script))},
        {"inline_data": {"mime_type": "audio/mp3", "data": data}}]
    best = (0.0, [])
    for _ in range(2):                            # a low score is checked a second time before it counts
        raw = _call(parts, max_tokens=500, json_mode=True)
        try:
            d = json.loads(raw)
            res = (float(d.get("score", 0)), d.get("issues", []))
        except Exception:
            m = re.search(r"(\d+(?:\.\d+)?)", raw)
            res = ((float(m.group(1)) if m else 0.0), [raw[:200]])
        if res[0] > best[0]:
            best = res
        if best[0] >= 8:
            break
    return best


def tighten(puzzle, answer, reason, issues):
    """Rewrite a puzzle's wording after a failed video review. The answer is never changed.
    Returns {"puzzle": ..., "reason": ...}."""
    prompt = ("A vertical puzzle Short failed its quality review. Rewrite the puzzle text and the explanation so the "
              "issues below are fixed: plain, clear, easy to read on a phone, puzzle under 180 characters, "
              "explanation one short sentence under 110 characters. Keep the SAME puzzle and the SAME answer; do not "
              "add ages or real names; money in US dollars only.\n"
              f"Puzzle: {puzzle}\nAnswer: {answer}\nExplanation: {reason}\nReview issues: {'; '.join(issues)}\n"
              'Reply as JSON: {"puzzle": "...", "reason": "..."}')
    data = json.loads(_call([{"text": prompt}], max_tokens=400, json_mode=True))
    return {"puzzle": str(data.get("puzzle") or puzzle).strip(), "reason": str(data.get("reason") or reason).strip()}
