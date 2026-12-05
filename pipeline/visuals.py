"""Puzzle illustrations: Twemoji pictures picked per puzzle, and number-sequence tiles.

Emoji art: Twemoji by Twitter/X and contributors, CC-BY 4.0 (https://github.com/jdecked/twemoji).
"""
import json
import re
import subprocess
import urllib.request

from PIL import Image

from common import ASSETS, OUT

EMOJI_DIR = ASSETS / "emoji"
TWEMOJI = "https://raw.githubusercontent.com/jdecked/twemoji/main/assets/svg/{}.svg"

KEYWORDS = [
    (r"notebook|book", "📒"), (r"\bpen\b|pencil", "🖊️"), (r"\$|dollar|cents?\b|price|cost|pay", "💵"),
    (r"clock|minute|hour|time", "⏰"), (r"supplier|vendor|order", "📦"), (r"spend|report|invoice", "📊"),
    (r"profit|revenue|sales", "📈"), (r"discount|%|percent", "🏷️"), (r"apple", "🍎"), (r"egg", "🥚"),
    (r"train", "🚆"), (r"car\b|drive", "🚗"), (r"door|guard", "🚪"), (r"switch|bulb|light", "💡"),
    (r"brother|sister|family|father|son", "👨‍👩‍👧"), (r"sheep", "🐑"), (r"snail|well", "🐌"),
    (r"coin", "🪙"), (r"match", "🔥"), (r"key", "🔑"), (r"towel|water", "💧"), (r"rope|burn", "🧵"),
    (r"day|week|calendar|month", "🗓️"), (r"lily|pond|lake", "🪷"), (r"machine|widget", "⚙️"),
]


def _code(ch):
    cps = [f"{ord(c):x}" for c in ch]
    full = "-".join(cps)
    short = "-".join(c for c in cps if c != "fe0f")
    return full, short


def emoji_png(ch, size):
    """Twemoji picture as an RGBA image (cached), or None if unavailable."""
    EMOJI_DIR.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    svg = None
    for code in dict.fromkeys(_code(ch)):
        path = EMOJI_DIR / f"{code}.svg"
        if path.exists():
            svg = path
            break
        try:
            with urllib.request.urlopen(TWEMOJI.format(code), timeout=20) as r:
                path.write_bytes(r.read())
            svg = path
            break
        except Exception:
            continue
    if svg is None:
        return None
    png = OUT / f"emoji_{svg.stem}_{size}.png"
    if not png.exists():
        r = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(png), str(svg)],
                           capture_output=True)
        if r.returncode != 0:
            return None
    return Image.open(png).convert("RGBA")


def no_spoilers(emojis, p):
    """Drop any puzzle picture that shows the answer: the answer emoji itself, or an emoji whose
    Unicode name shares a word with the answer (e.g. the bottle emoji for "A bottle")."""
    import unicodedata
    answer = re.sub(r"[^a-z ]", " ", str(p.get("answer", "")).lower())
    words = {w[:-1] if w.endswith("s") else w for w in answer.split() if len(w) > 3}
    out = []
    for e in emojis or []:
        if e == p.get("answer_emoji"):
            continue
        name = " ".join(unicodedata.name(c, "").lower() for c in e if unicodedata.name(c, ""))
        names = {w[:-1] if w.endswith("s") else w for w in re.findall(r"[a-z]+", name)}
        if words & names:
            continue
        out.append(e)
    return out


NUMBER_WORDS = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six",
                "7": "seven", "8": "eight", "9": "nine", "10": "ten", "11": "eleven", "12": "twelve",
                "20": "twenty", "100": "hundred"}
COMMON = {"what", "that", "this", "with", "from", "have", "your", "they", "them", "then", "than", "there", "where",
          "which", "will", "would", "puzzle", "riddle", "trap", "time", "test", "game", "math"}


def title_spoils(title, p):
    """True when the teaser title gives the answer away, e.g. "THE HIDDEN TWELVE" for "All 12",
    "PASSING THE SECOND" for "Second place", "HEADS OR TAILS" for "A coin" (synonym list below)."""
    ans = str(p.get("answer", "")).lower()
    for d, w in NUMBER_WORDS.items():
        ans = re.sub(rf"\b{d}\b", f" {w} ", ans)
    stem = lambda w: w[:-1] if w.endswith("s") and len(w) > 4 else w  # noqa: E731
    aw = {stem(w) for w in re.findall(r"[a-z]+", ans) if len(w) > 3 and w not in COMMON}
    tw = {stem(w) for w in re.findall(r"[a-z]+", str(title).lower()) if len(w) > 3 and w not in COMMON}
    hints = {"coin": {"head", "tail", "heads", "tails"}, "clock": {"hand", "hands", "tick"},
             "echo": {"echo"}, "footstep": {"step", "steps", "foot", "feet"}}
    for a in aw:
        if hints.get(a, set()) & {w for w in re.findall(r"[a-z]+", str(title).lower())}:
            return True
    return bool(aw & tw)


def pick_emojis(p, use_gemini=True):
    """1-3 emoji that picture the puzzle. Bank override: "visual_emojis": ["📓", "🖊️"]."""
    if p.get("visual_emojis"):
        return p["visual_emojis"][:3]
    if p.get("type") == "picture_equation" and p.get("rows"):
        from equations import emojis_in
        return emojis_in(p)[:3]
    if use_gemini:
        try:
            import gemini
            raw = gemini._call([{"text": (
                "Pick 2 or 3 emoji that best illustrate the objects in this puzzle, for a picture above the text. "
                "Use only common, widely supported emoji. Never pick an emoji that gives away the answer. "
                'Reply as JSON: {"emojis": ["..", ".."]}\n\nPuzzle: ' + p["puzzle"])}], max_tokens=60, json_mode=True)
            em = [e for e in json.loads(raw).get("emojis", []) if isinstance(e, str) and 0 < len(e) <= 8]
            if em:
                return [("📒" if e == "📓" else e) for e in em][:3]
        except Exception:
            pass
    text = p["puzzle"].lower()
    found = []
    for pat, em in KEYWORDS:
        if re.search(pat, text) and em not in found:
            found.append(em)
    return (found or ["🧩", "🤔"])[:3]


SEQ = re.compile(r"((?:-?\$?\d[\d,.]*\s*,\s*){2,}(?:-?\$?\d[\d,.]*|\?)(?:\s*,\s*\?)?)")


def sequence(text):
    """Returns the items of a number sequence like '2, 6, 12, 20, 30, ?' (or None)."""
    m = SEQ.search(text)
    if not m:
        return None
    items = [x.strip() for x in m.group(1).split(",") if x.strip()]
    if len(items) < 3 or "?" not in items[-1] and "?" not in text[m.end():m.end() + 3]:
        return None
    if items[-1] != "?":
        items.append("?")
    return items[:7]


INLINE_SKIP = {"💵", "⏰", "📅", "🗓️", "📊", "📈", "🏷️", "👨‍👩‍👧"}   # too generic to sit next to a word


def inline_emoji(word):
    """Emoji to show right before an object word in the puzzle text (e.g. 📒 notebook), or None."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if len(w) < 3:
        return None
    for pat, em in KEYWORDS:
        if em in INLINE_SKIP:
            continue
        if re.fullmatch(r"(?:%s)s?" % pat.replace("\\b", ""), w):
            return em
    return None


def strip_sequence(text):
    """The puzzle text without the number sequence (the tiles show it)."""
    m = SEQ.search(text)
    if not m:
        return text
    out = (text[:m.start()] + text[m.end():]).strip()
    out = re.sub(r"\s*,?\s*\?\s*$", "?", out) if out else out
    return out or "What comes next?"


def visual_plan(p, use_gemini=True):
    """emojis for the puzzle, one emoji for the answer, and a 2-4 word title for the hook.
    Bank overrides: visual_emojis, answer_emoji, title."""
    plan = {"emojis": no_spoilers(pick_emojis(p, use_gemini), p) or ["🤔", "❓"],
            "answer_emoji": p.get("answer_emoji"), "title": p.get("title")}
    if use_gemini and not (plan["answer_emoji"] and plan["title"]):
        try:
            import gemini
            raw = gemini._call([{"text": (
                "For this puzzle video give: a catchy 2-4 word title that teases the puzzle without giving away "
                "the answer (like 'KEYS BUT NO LOCKS'), and one common emoji that pictures the ANSWER. "
                'Reply as JSON: {"title": "...", "answer_emoji": ".."}\n\n'
                f"Puzzle: {p['puzzle']}\nAnswer: {p['answer']}")}], max_tokens=80, json_mode=True)
            data = json.loads(raw)
            plan["title"] = plan["title"] or str(data.get("title", "")).strip()[:40] or None
            ae = data.get("answer_emoji")
            plan["answer_emoji"] = plan["answer_emoji"] or (ae if isinstance(ae, str) and 0 < len(ae) <= 8 else None)
        except Exception:
            pass
    # a keycap digit only for single-digit answers: "5" on the card for an answer of 500 misleads
    keycaps = set("0123456789#*")
    ae = plan.get("answer_emoji") or ""
    if ae and ae[0] in keycaps:
        nums = re.findall(r"\d[\d,.]*", p["answer"])
        if not (len(nums) == 1 and nums[0].isdigit() and len(nums[0]) == 1 and len(ae.replace("\ufe0f", "").replace("\u20e3", "")) == 1):
            plan["answer_emoji"] = "🎯"
    # Twemoji's 📅 prints a date ("JUL 17") that viewers read as a clue; the plain spiral calendar has none
    plan["emojis"] = ["🗓️" if e == "📅" else e for e in plan["emojis"]]
    if plan.get("answer_emoji") == "📅":
        plan["answer_emoji"] = "🗓️"
    if plan.get("answer_emoji"):                  # the answer picture never appears among the puzzle pictures
        plan["emojis"] = [e for e in plan["emojis"] if e != plan["answer_emoji"]] or ["🤔", "❓"]
    if plan.get("title") and title_spoils(plan["title"], p):
        plan["title"] = None                       # falls back to the neutral teaser
    if not plan["answer_emoji"]:
        a = p["answer"].lower()
        plan["answer_emoji"] = "💵" if "$" in a or "cent" in a else ("🔢" if re.search(r"\d", a) else "💡")
    return plan
