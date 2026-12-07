"""Tops up the puzzle bank: when 5 or fewer puzzles are left to build, adds 50 more, spread across levels.

Gemini writes them (free tier). They arrive as "Needs review": Gemini answer-checks them, then CLAUDE reviews
each one (correct? one clear answer? engaging? fits a Short?) and either sets it to "Ready to build" or removes it
(rules in CLAUDE.md, "Claude puzzle review"). Nothing from Gemini is built before that review.
New puzzles are scheduled one a day at 19:00 Dubai after the last scheduled date.
"""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import load_bank, save_bank  # noqa: E402

THRESHOLD, BATCH = 5, 50
SPLIT = {1: 18, 2: 20, 3: 12}
BRIEF = {
    1: "Level 1 'Quick Thinkers': classic one-line riddles and quick tricks, answer in 1-4 words.",
    2: "Level 2 'Brain Teasers': classic logic puzzles, math traps and lateral-thinking teasers.",
    3: "Level 3 'Business Case': short business, pricing, procurement or finance puzzles. Money in US dollars only.",
}


def norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())


def ask(level, n, avoid):
    import gemini
    prompt = (f"Write {n} puzzles for a family-friendly puzzle channel. {BRIEF[level]} Prefer well-known, "
              "old-school classics people love; each must have exactly one clear correct answer. Puzzle text under "
              "200 characters. No ages, no names of real people. Do not repeat any of these: "
              + "; ".join(avoid[-60:]) +
              '\nReply as JSON: {"puzzles": [{"puzzle": "...", "answer": "...", "reason": "one short sentence", '
              '"type": "Riddle|Logic|Math trap|Trick|Business|Finance|Procurement"}]}')
    raw = gemini._call([{"text": prompt}], max_tokens=8000, json_mode=True)
    return json.loads(raw).get("puzzles", [])


def main():
    bank = load_bank()
    left = sum(1 for p in bank["puzzles"] if p.get("status") in ("Ready to build", "Needs review"))
    if left > THRESHOLD:
        print(f"{left} puzzles left to build; no top-up needed.")
        return
    seen = {norm(p["puzzle"]) for p in bank["puzzles"]}
    avoid = [p["puzzle"][:60] for p in bank["puzzles"]]
    last = max((p.get("publish_date", "") for p in bank["puzzles"]), default="") or dt.date.today().isoformat()
    day = dt.date.fromisoformat(last)
    # next free number per level: highest id ever used (bank + removed), never a count (gaps caused duplicate ids)
    used = [p.get("id", "") for p in bank["puzzles"]] + [r.get("id", "") for r in bank.get("removed_in_review", []) if isinstance(r, dict)]
    counts = {lv: max([int(m.group(1)) for i in used for m in [re.match(rf"CM-L{lv}-(\d+)$", str(i))] if m], default=0)
              for lv in (1, 2, 3)}
    new = []
    for lv, n in SPLIT.items():
        try:
            items = ask(lv, n, avoid)
        except Exception as e:
            print(f"level {lv}: Gemini failed ({e})")
            continue
        for it in items:
            pz, ans = str(it.get("puzzle", "")).strip(), str(it.get("answer", "")).strip()
            if not pz or not ans or norm(pz) in seen or len(pz) > 240:
                continue
            seen.add(norm(pz))
            counts[lv] += 1
            new.append({"id": f"CM-L{lv}-{counts[lv]:03d}", "level": lv, "status": "Needs review", "puzzle": pz,
                        "answer": ans, "reason": str(it.get("reason", "")).strip(), "type": it.get("type", ""),
                        "source": "Auto top-up (Gemini)"})
    order = [1, 2, 1, 2, 3]                       # spread the levels across the days
    queues = {lv: [p for p in new if p["level"] == lv] for lv in (1, 2, 3)}
    k = 0
    while any(queues.values()):
        lv = order[k % 5] if queues[order[k % 5]] else max(queues, key=lambda x: len(queues[x]))
        p = queues[lv].pop(0)
        day += dt.timedelta(days=1)
        p.update({"publish_date": day.isoformat(), "publish_time": "19:00", "slot": f"{day.isoformat()} · 19:00"})
        bank["puzzles"].append(p)
        k += 1
    save_bank(bank)
    print(f"Added {len(new)} puzzles, scheduled to {day.isoformat()}.")


if __name__ == "__main__":
    main()
