"""Setup check: run first in every workflow.

Reports which secrets are missing or still set to the REPLACE_ME placeholder,
and validates the puzzle bank. Exits non-zero only for problems that would
break the build steps that are actually enabled.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "REPLACE_ME"

SECRETS = {
    "AZURE_SPEECH_KEY": "voice",
    "AZURE_SPEECH_REGION": "voice",
    "GEMINI_API_KEY": "check + review",
    "YT_CLIENT_ID": "upload",
    "YT_CLIENT_SECRET": "upload",
    "YT_REFRESH_TOKEN": "upload",
    "MAKE_WEBHOOK_URL": "cross-posting",
    "ELEVENLABS_API_KEY": "voice (ElevenLabs)",
}


def check_secrets():
    ready, pending = [], []
    for name, stage in SECRETS.items():
        value = os.environ.get(name, "")
        if not value or value.strip() == PLACEHOLDER:
            pending.append((name, stage))
        else:
            ready.append((name, stage))
    return ready, pending


def check_bank():
    errors = []
    bank = json.loads((ROOT / "puzzles" / "bank.json").read_text(encoding="utf-8"))
    statuses = set(bank["statuses"])
    seen = set()
    for p in bank["puzzles"]:
        pid = p.get("id", "?")
        for field in ("id", "level", "status", "puzzle", "answer", "reason"):
            if not p.get(field):
                errors.append(f"{pid}: missing {field}")
        if p.get("level") not in (1, 2, 3):
            errors.append(f"{pid}: level must be 1, 2 or 3")
        if p.get("status") not in statuses:
            errors.append(f"{pid}: unknown status {p.get('status')!r}")
        if pid in seen:
            errors.append(f"{pid}: duplicate id")
        seen.add(pid)
    return bank["puzzles"], errors


def main():
    ready, pending = check_secrets()
    puzzles, errors = check_bank()

    lines = ["## Curious Minds setup check", "", "| Secret | Used for | State |", "|---|---|---|"]
    for name, stage in ready:
        lines.append(f"| `{name}` | {stage} | set |")
    for name, stage in pending:
        lines.append(f"| `{name}` | {stage} | **needs a value** |")
    counts = {}
    for p in puzzles:
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    lines += ["", f"Puzzle bank: {len(puzzles)} puzzles — " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))]
    if errors:
        lines += ["", "**Puzzle bank errors:**"] + [f"- {e}" for e in errors]

    report = "\n".join(lines)
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(report + "\n")

    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
