"""Early answer check: Gemini solves each puzzle on its own BEFORE any voice or video is made.

Runs at the start of every build (after replenish.py, before build.py). For each puzzle that is waiting to be
built and has not been checked in its current wording, Gemini solves it independently and judges whether its
answer matches ours. The result is saved in puzzles/bank.json and shown in the tracker Excel
(columns "Gemini answer" and "Answer check"):

  OK        -> stays "Ready to build"; build.py skips its own check (no second Gemini call).
  Mismatch  -> status "Answer mismatch"; it is NOT voiced or rendered. Fix the puzzle/answer/why in the bank:
               the changed wording is checked again on the next run and goes back to "Ready to build" if OK.

Puzzles that failed the old in-build answer check are re-checked too and requeued when they now pass.

Puzzles are checked in batches of 10 (two Gemini calls per batch). The same calls pick each puzzle's teaser
title, pictures and answer emoji, which are saved in the bank so the build makes no extra Gemini calls.

Usage:
  python pipeline/validate_answers.py              # up to MAX_PER_RUN unchecked puzzles
  python pipeline/validate_answers.py --only CM-L2-014
  python pipeline/validate_answers.py --all        # re-check everything not yet rendered
"""
import argparse
import datetime as dt
import hashlib
import os
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import load_bank, save_bank  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")
MAX_PER_RUN = 40                      # 2 Gemini calls each; keeps the free tier comfortable
WAITING = ("Needs review", "Ready to build", "Needs visual template", "Answer mismatch")


def check_hash(p):
    """Changes whenever the puzzle, answer or explanation is edited, so edited puzzles are checked again."""
    key = "\n".join(str(p.get(k, "")) for k in ("puzzle", "answer", "reason", "rows"))
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def is_checked(p):
    return p.get("answer_check") == "OK" and p.get("answer_check_hash") == check_hash(p)


def old_answer_failure(p):
    return p.get("status") == "Failed" and str(p.get("note", "")).startswith("Answer check mismatch")


def needs_check(p, everything=False):
    if p.get("status") in WAITING or old_answer_failure(p):
        return everything or p.get("answer_check_hash") != check_hash(p)
    return False


def run_check(p):
    """Gemini check for one puzzle; records the result on p. Returns 'OK', 'Mismatch' or 'Error'."""
    import gemini
    from equations import check_text, is_equation
    text = check_text(p) if is_equation(p) else p["puzzle"]
    try:
        ok, model_answer = gemini.check_answer(text, p["answer"], p.get("reason", ""))
    except Exception as e:                       # Gemini down or out of quota: try again next run
        p["answer_check"] = "Error"
        p["gemini_answer"] = f"{type(e).__name__}: {e}"[:150]
        return "Error"
    p.update({"answer_check": "OK" if ok else "Mismatch", "gemini_answer": model_answer[:200],
              "answer_check_hash": check_hash(p),
              "answer_checked_at": dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")})
    return p["answer_check"]


BATCH = 10


def run_batch(batch):
    """Check up to 10 puzzles in two Gemini calls; also stores title, pictures and answer emoji
    (used by the build, so it makes no extra Gemini calls for them). Falls back to one-by-one."""
    import gemini
    from equations import check_text, is_equation
    items = [{"puzzle": check_text(p) if is_equation(p) else p["puzzle"], "answer": p["answer"],
              "reason": p.get("reason", "")} for p in batch]
    try:
        res = gemini.check_batch(items)
    except Exception as e:
        print(f"batch check failed ({type(e).__name__}); checking these one by one")
        return [run_check(p) for p in batch]
    now = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")
    out = []
    for p, r in zip(batch, res):
        p.update({"answer_check": "OK" if r["ok"] else "Mismatch", "gemini_answer": r["gemini_answer"],
                  "answer_check_hash": check_hash(p), "answer_checked_at": now})
        if not r["ok"]:                            # the batch solve makes careless slips (5 Dec: 10 false alarms);
            second = run_check(p)                  # confirm one by one before blocking a puzzle
            if second != "Mismatch":
                p["answer_check_note"] = f"batch said {r['gemini_answer'][:60]}; one-by-one check: {second}"
        if r["title"] and not p.get("title"):
            p["title"] = r["title"]
        if r["emojis"] and not p.get("visual_emojis") and not p.get("diagram") and p.get("type") != "picture_equation":
            p["visual_emojis"] = r["emojis"]
        if r.get("trap") and not p.get("trap") and r["trap"].lower() != p["answer"].lower():
            p["trap"] = r["trap"]                  # the common wrong answer: used for the first comment
        if r["answer_emoji"] and not p.get("answer_emoji"):
            p["answer_emoji"] = r["answer_emoji"]
        out.append(p["answer_check"])
    return out


def apply_status(p, result):
    if result == "Mismatch" and p["status"] in ("Ready to build", "Failed", "Needs review"):
        p["status"] = "Answer mismatch"
        p["note"] = f"Answer check mismatch; Gemini said: {p['gemini_answer'][:150]}"
    elif result == "OK" and (p["status"] == "Answer mismatch" or old_answer_failure(p)):
        p["status"] = "Ready to build"             # fixed or now passes: back in the queue
        p["note"] = ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    bank = load_bank()
    todo = [p for p in bank["puzzles"]
            if (a.only and p["id"] == a.only) or (not a.only and needs_check(p, a.all))]
    # soonest publish dates first, so the next days are always checked
    todo.sort(key=lambda p: p.get("publish_date") or "9999")
    if not a.only:
        todo = todo[:MAX_PER_RUN]
    counts, lines = {"OK": 0, "Mismatch": 0, "Error": 0}, []
    for start in range(0, len(todo), BATCH):       # 10 puzzles per pair of Gemini calls
        batch = todo[start:start + BATCH]
        for p, result in zip(batch, run_batch(batch)):
            apply_status(p, result)
            counts[result] += 1
            line = f"{p['id']}: {result} (ours: {p['answer'][:60]} | Gemini: {p.get('gemini_answer', '')[:80]})"
            print(line)
            if result != "OK":
                lines.append(line)
        save_bank(bank)                            # save after each batch so a timeout loses nothing
    summary = (f"Answer check: {len(todo)} checked: {counts['OK']} OK, {counts['Mismatch']} mismatch, "
               f"{counts['Error']} error")
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"### {summary}\n" + ("```\n" + "\n".join(lines) + "\n```\n" if lines else ""))


if __name__ == "__main__":
    main()
