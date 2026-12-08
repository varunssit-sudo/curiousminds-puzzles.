"""Rebuild 'tracker/Flow and Formula Tracker.xlsx' from bank.json (the bank is the source of truth)."""
import json, os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation

HERE = os.path.dirname(os.path.abspath(__file__))
bank = json.load(open(os.path.join(HERE, "bank.json")))
GREEN, DARK = "107C41", "0F172A"
STATUS_FILL = {"Needs scene": "E5E7EB", "Ready to build": "FEF3C7", "Rendered": "DBEAFE", "Posted": "DCFCE7", "Failed": "FEE2E2"}
TOPIC_FILL = {"Excel": "DCFCE7", "Word": "DBEAFE", "PowerPoint": "FFEDD5", "Outlook": "E0F2FE", "Power Automate": "EDE9FE",
              "Microsoft 365 apps": "EDE9FE"}

def script_text(sc):
    labels = [("hook", "Hook"), ("problem", "Problem"), ("demo", "Demo"), ("tip", "Pro tip"), ("close", "Close"),
              ("comment", "Comment prompt"), ("screen", "Screen")]
    return "\n".join(f"{l}: {sc[k]}" for k, l in labels if sc.get(k))
thin = Side(style="thin", color="D1D5DB")
B = Border(left=thin, right=thin, top=thin, bottom=thin)

wb = Workbook()
s = wb.active; s.title = "Summary"
acc = bank["account"]
s["A1"] = "Flow & Formula: Instagram tracker"; s["A1"].font = Font(bold=True, size=16, color=GREEN)
rows = [("Account", acc["name"]), ("Handle", acc["handle"]), ("Handle status", acc["handle_status"]),
        ("Platform", acc["platform"]), ("Topics", acc.get("topics", "")), ("Posting plan", acc["posting_plan"]),
        ("Tagline", acc.get("tagline", "")), ("Video style", acc.get("video_style", "")), ("Scripts doc", acc.get("scripts_doc", "")),
        ("", ""), ("Status", "Posts")]
for i, (a, b) in enumerate(rows, 3):
    s.cell(i, 1, a).font = Font(bold=True); s.cell(i, 2, b)
r0 = 3 + len(rows)
for i, st in enumerate(bank["statuses"]):
    c = s.cell(r0 + i, 1, st); c.fill = PatternFill("solid", fgColor=STATUS_FILL[st])
    s.cell(r0 + i, 2, f'=COUNTIF(Posts!F:F,"{st}")')
s.cell(r0 + len(bank["statuses"]), 1, "Total").font = Font(bold=True)
s.cell(r0 + len(bank["statuses"]), 2, f"=COUNTA(Posts!B2:B1000)").font = Font(bold=True)
s.column_dimensions["A"].width = 18; s.column_dimensions["B"].width = 70

p = wb.create_sheet("Posts")
head = ["Day", "ID", "Title", "Series", "Pillar", "Status", "Publish date", "Caption", "Hashtags", "Video link", "Instagram link", "Notes",
        "Launch", "Hook", "Script"]
widths = [6, 9, 44, 20, 18, 15, 13, 60, 40, 30, 30, 30, 8, 36, 70]
for c, (h, w) in enumerate(zip(head, widths), 1):
    cell = p.cell(1, c, h); cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor=GREEN)
    cell.alignment = Alignment(vertical="center"); cell.border = B
    p.column_dimensions[cell.column_letter].width = w
for r, x in enumerate(bank["posts"], 2):
    vals = [x["day"], x["id"], x["title"], x["series"], x.get("pillar", x["topic"]), x["status"], x["publish_date"],
            x["caption"], " ".join(x["hashtags"]), x["video_url"], x["instagram_url"], x["notes"],
            "Yes" if x.get("launch") else "", x.get("hook", ""), script_text(x.get("script") or {})]
    for c, v in enumerate(vals, 1):
        cell = p.cell(r, c, v); cell.border = B
        cell.alignment = Alignment(wrap_text=c in (3, 8, 9, 12, 14, 15), vertical="top")
    p.cell(r, 6).fill = PatternFill("solid", fgColor=STATUS_FILL.get(x["status"], "FFFFFF"))
    p.cell(r, 5).fill = PatternFill("solid", fgColor=TOPIC_FILL.get(x.get("pillar", x["topic"]), "FFFFFF"))
    if x["video_url"]:
        p.cell(r, 10).hyperlink = x["video_url"]; p.cell(r, 10).value = "Video"; p.cell(r, 10).font = Font(color="2563EB", underline="single")
dv = DataValidation(type="list", formula1='"' + ",".join(bank["statuses"]) + '"', allow_blank=False)
p.add_data_validation(dv); dv.add(f"F2:F{len(bank['posts']) + 1}")
p.freeze_panes = "C2"; p.auto_filter.ref = f"A1:O{len(bank['posts']) + 1}"

pl = wb.create_sheet("Plan")
r = 1
def block(title, cols, rows_):
    global r
    pl.cell(r, 1, title).font = Font(bold=True, size=13, color=GREEN); r += 1
    for c, h in enumerate(cols, 1):
        cell = pl.cell(r, c, h); cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor=GREEN)
    r += 1
    for row in rows_:
        for c, v in enumerate(row, 1):
            pl.cell(r, c, v).alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
block("Content pillars", ["Pillar", "Covers", "Posts"],
      [(x["name"], x["covers"], f'=COUNTIF(Posts!E:E,"{x["name"]}")') for x in acc.get("pillars", [])])
block("Series", ["Series", "Covers", "Posts"],
      [(x["name"], x["covers"], f'=COUNTIF(Posts!D:D,"{x["name"]}")') for x in acc.get("series", [])])
block("Weekly schedule (08:30 Dubai)", ["Day", "Series"], [(x["day"], x["series"]) for x in acc.get("weekly_schedule", [])])
block("Video structure", ["Time", "Content"], [(x["time"], x["content"]) for x in acc.get("video_structure", [])])
block("Bios", ["Where", "Text"], [("Instagram", acc.get("bio_instagram", "")), ("Facebook intro", acc.get("bio_facebook", "")),
                                  ("About (Facebook / LinkedIn)", acc.get("about", ""))])
pl.column_dimensions["A"].width = 26; pl.column_dimensions["B"].width = 90; pl.column_dimensions["C"].width = 8
os.makedirs(os.path.join(HERE, "tracker"), exist_ok=True)
wb.save(os.path.join(HERE, "tracker", "Flow and Formula Tracker.xlsx"))
print("tracker saved")
