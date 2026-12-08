# Numbers in Motion (Instagram): animated data races

A separate Instagram account (@numbersinmotion, pending: Varun to claim), kept apart from Curious Minds and
Flow & Formula: own bank, own tracker, own releases (`nm-001` ...), own workflow.

**Format:** 1080x1920 reels, 20-30 s: hook question, bar/line race with a year counter, takeaway, "Which should we race next?".
Source and year always on screen. No voice; trending music added in Instagram.

| Path | What it holds |
|---|---|
| `bank.json` | 30-post plan with the data source for each post. Source of truth. |
| `tracker/Numbers in Motion Tracker.xlsx` | Rebuilt from the bank after every run (Summary + Posts). |
| `fetch.py` | Downloads World Bank data for posts whose `chart` is a World Bank indicator → `data/<id>.csv`. |
| `data/` | One CSV per post: `year,name,value`. Other sources: add the CSV by hand, then set Ready to build. |
| `race.py` | Bar-chart-race renderer (hook, top 10, year counter, source line, "race next?" end card). |
| `build.py` | Renders Ready to build posts onto `nm-*` releases and marks them Rendered. |

**Statuses:** Needs data → Needs scene → Ready to build → Rendered → Posted (or Failed).
**Data rule:** every number comes from the source named in the bank; nothing is estimated except straight-line gaps
between two real years. Source shown on screen.
**Workflow:** `.github/workflows/numbersinmotion-build.yml` (on push to the bank/renderer/data, or Actions tab → Run workflow).
**Posting:** manual for now; later through the shared Make scenario with a brand filter.
