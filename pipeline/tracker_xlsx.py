"""Writes tracker/Curious Minds Tracker.xlsx from puzzles/bank.json: schedule, scripts and publishing status.

Rebuilt after every build, upload and posting run, so it is always current. The bank is the source of truth;
to change a puzzle or leave feedback, tell Claude (or edit puzzles/bank.json / config/feedback_log.json).
"""
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, config, load_bank  # noqa: E402

F = "Arial"
LEVEL_FILL = {1: "D9F2EF", 2: "FDF0D5", 3: "ECE3FA"}


def scripts(p, n, cfg):
    try:
        from build import description_for, hook_for, script_for, title_for
        lines = script_for(p, n)
        audio = "\n".join(f"{k}: {t}" for k, (t, _) in lines.items())
        hook_screen = hook_for(p)[1]
        yt_title, desc = title_for(p, cfg), description_for(p, cfg)
    except Exception as e:                     # keep the tracker working even if a helper fails
        audio, hook_screen, yt_title, desc = f"(script unavailable: {e})", "", "", ""
    timer = cfg["levels"][str(p["level"])]["timer_s"]
    video = (f"1. Intro (1.5 s): logo burst, CURIOUS MINDS letter drop, level chip\n"
             f"2. Hook: '{hook_screen}' + typed title\n"
             f"3. Puzzle: pictures pop in, text appears word by word with the voice\n"
             f"4. Pause & comment line, then {timer}s brain countdown (tick-tock)\n"
             f"5. Reveal: card swoops in, ANSWER badge, '{p['answer']}' + picture, celebration\n"
             f"6. Outro: Did you get it? + FOLLOW + new puzzle every day")
    return audio, video, yt_title, desc


def caption(p, cfg):
    try:
        from post_social import caption as cap
        return cap(p, cfg, "reel")
    except Exception:
        return ""


def main():
    cfg = config()
    bank = load_bank()
    wb = Workbook()
    ws = wb.active
    ws.title = "Tracker"
    thin = Side(style="thin", color="D0D0D0")
    ws["A1"] = "Curious Minds Puzzles: publishing tracker"
    ws["A1"].font = Font(name=F, bold=True, size=14)
    ws["A2"] = ("Rebuilt automatically after every run from puzzles/bank.json. Status flow: Ready to build → Rendered "
                "(video stored on GitHub) → Uploaded (YouTube) → Posted. Send feedback in chat; it is kept on the "
                "Feedback log sheet.")
    ws["A2"].font = Font(name=F, italic=True, size=10, color="555555")
    H = ["Slot", "Publish date", "Time (Dubai)", "ID", "Level", "Type", "Source", "Puzzle", "Answer", "Why",
         "Audio script (voice lines)", "Video script (scenes)", "YouTube title", "YouTube description",
         "Instagram / Facebook caption", "Render", "Review score", "Video file", "YouTube", "Instagram + Facebook Reel",
         "Image post", "Notes"]
    for i, h in enumerate(H, 1):
        c = ws.cell(4, i, h)
        c.font = Font(name=F, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F2A44")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    r = 5
    for n, p in enumerate(bank["puzzles"]):
        audio, video, yt_title, desc = scripts(p, n, cfg)
        yt = (f"https://youtu.be/{p['youtube_id']}" if p.get("youtube_id") and p.get("status") in ("Uploaded",) else
              ("Failed: " + p["youtube_error"] if p.get("youtube_error") else "Waiting"))
        row = [p.get("slot", ""), p.get("publish_date", ""), p.get("publish_time", ""), p["id"], p["level"],
               p.get("type", ""), p.get("source", ""), p["puzzle"], p["answer"], p.get("reason", ""), audio, video,
               yt_title, desc, caption(p, cfg), p.get("status", ""), p.get("review_score", ""),
               p.get("video_url", ""), yt, p.get("social_posted", "Waiting"), p.get("image_posted", "—"),
               p.get("note", "")]
        for i, v in enumerate(row, 1):
            c = ws.cell(r, i, v)
            c.font = Font(name=F, size=9)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = Border(bottom=thin)
        ws.cell(r, 5).fill = PatternFill("solid", fgColor=LEVEL_FILL.get(p["level"], "FFFFFF"))
        r += 1
    last = r - 1
    ws.conditional_formatting.add(f"P5:P{last}", FormulaRule(formula=['$P5="Failed"'], fill=PatternFill("solid", fgColor="F8D7DA")))
    ws.conditional_formatting.add(f"P5:P{last}", FormulaRule(formula=['$P5="Uploaded"'], fill=PatternFill("solid", fgColor="D8F5D0")))
    ws.conditional_formatting.add(f"P5:P{last}", FormulaRule(formula=['$P5="Rendered"'], fill=PatternFill("solid", fgColor="E3F0FF")))
    widths = [14, 12, 9, 12, 6, 10, 14, 44, 24, 34, 50, 46, 34, 40, 40, 12, 8, 30, 26, 20, 16, 24]
    for i, wd in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = wd
    ws.freeze_panes = "E5"
    ws.auto_filter.ref = f"A4:V{last}"

    s = wb.create_sheet("Summary")
    s["A1"] = "Status counts"
    s["A1"].font = Font(name=F, bold=True, size=13)
    for i, st in enumerate(["Ready to build", "Rendered", "Uploaded", "Failed", "Needs visual template"], 3):
        s.cell(i, 1, st).font = Font(name=F)
        s.cell(i, 2, f'=COUNTIF(Tracker!P5:P{last},A{i})').font = Font(name=F, bold=True)
    s.cell(9, 1, "Total puzzles").font = Font(name=F, bold=True)
    s.cell(9, 2, "=SUM(B3:B7)").font = Font(name=F, bold=True)
    s.column_dimensions["A"].width = 26

    fb = wb.create_sheet("Feedback log")
    for i, h in enumerate(["Date", "Area", "Decision / feedback"], 1):
        c = fb.cell(1, i, h)
        c.font = Font(name=F, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F2A44")
    log = json.loads((ROOT / "config" / "feedback_log.json").read_text(encoding="utf-8"))["items"]
    for k, row in enumerate(log, 2):
        for i, v in enumerate(row, 1):
            c = fb.cell(k, i, v)
            c.font = Font(name=F, size=10)
            c.alignment = Alignment(wrap_text=True, vertical="top")
    fb.column_dimensions["A"].width = 12
    fb.column_dimensions["B"].width = 12
    fb.column_dimensions["C"].width = 110

    out = ROOT / "tracker"
    out.mkdir(exist_ok=True)
    wb.save(out / "Curious Minds Tracker.xlsx")
    print("tracker written:", last - 4, "puzzles")


if __name__ == "__main__":
    main()
