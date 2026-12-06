"""Rebuild 'tracker/Numbers in Motion Tracker.xlsx' from bank.json (the bank is the source of truth)."""
import json, os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation

HERE = os.path.dirname(os.path.abspath(__file__))
bank = json.load(open(os.path.join(HERE, "bank.json")))
GREEN, DARK = "107C41", "0F172A"
STATUS_FILL = {"Needs data": "F3E8FF", "Needs scene": "E5E7EB", "Ready to build": "FEF3C7", "Rendered": "DBEAFE", "Posted": "DCFCE7", "Failed": "FEE2E2"}
TOPIC_FILL = {"World": "DBEAFE", "UAE & Gulf": "FEF3C7", "Tech & Business": "DCFCE7", "Money & Energy": "FFEDD5", "Fun & Sport": "FCE7F3", "Comment pick": "E5E7EB"}
thin = Side(style="thin", color="D1D5DB")
B = Border(left=thin, right=thin, top=thin, bottom=thin)

wb = Workbook()
s = wb.active; s.title = "Summary"
acc = bank["account"]
s["A1"] = "Numbers in Motion: Instagram tracker"; s["A1"].font = Font(bold=True, size=16, color=GREEN)
rows = [("Account", acc["name"]), ("Handle", acc["handle"]), ("Handle status", acc["handle_status"]),
        ("Platform", acc["platform"]), ("Topics", acc.get("topics", "")), ("Data rule", acc.get("data_rule", "")), ("Posting plan", acc["posting_plan"]), ("", ""), ("Status", "Posts")]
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
head = ["Day", "ID", "Title", "Series", "Source", "Status", "Publish date", "Caption", "Hashtags", "Video link", "Instagram link", "Notes"]
widths = [6, 9, 48, 16, 30, 15, 13, 60, 40, 30, 30, 30]
for c, (h, w) in enumerate(zip(head, widths), 1):
    cell = p.cell(1, c, h); cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor=GREEN)
    cell.alignment = Alignment(vertical="center"); cell.border = B
    p.column_dimensions[cell.column_letter].width = w
for r, x in enumerate(bank["posts"], 2):
    vals = [x["day"], x["id"], x["title"], x["series"], x["source"], x["status"], x["publish_date"],
            x["caption"], " ".join(x["hashtags"]), x["video_url"], x["instagram_url"], x["notes"]]
    for c, v in enumerate(vals, 1):
        cell = p.cell(r, c, v); cell.border = B
        cell.alignment = Alignment(wrap_text=c in (3, 8, 9, 12), vertical="top")
    p.cell(r, 6).fill = PatternFill("solid", fgColor=STATUS_FILL.get(x["status"], "FFFFFF"))
    p.cell(r, 4).fill = PatternFill("solid", fgColor=TOPIC_FILL.get(x["series"], "FFFFFF"))
    if x["video_url"]:
        p.cell(r, 10).hyperlink = x["video_url"]; p.cell(r, 10).value = "Video"; p.cell(r, 10).font = Font(color="2563EB", underline="single")
dv = DataValidation(type="list", formula1='"' + ",".join(bank["statuses"]) + '"', allow_blank=False)
p.add_data_validation(dv); dv.add(f"F2:F{len(bank['posts']) + 1}")
p.freeze_panes = "C2"; p.auto_filter.ref = f"A1:L{len(bank['posts']) + 1}"
os.makedirs(os.path.join(HERE, "tracker"), exist_ok=True)
wb.save(os.path.join(HERE, "tracker", "Numbers in Motion Tracker.xlsx"))
print("tracker saved")
