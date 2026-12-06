# Numbers in Motion (Instagram): animated data races

A separate Instagram account (@numbersinmotion, pending: Varun to claim), kept apart from Curious Minds and
Flow & Formula: own bank, own tracker, own releases (`nm-*`, to come).

**Format:** 1080x1920 reels, 20-30 s: hook question, bar/line race with a year counter, takeaway, "Which should we race next?".
Source and year always on screen. No voice; trending music added in Instagram.

| Path | What it holds |
|---|---|
| `bank.json` | 30-post plan with the data source for each post. Source of truth. |
| `tracker/Numbers in Motion Tracker.xlsx` | Rebuilt from the bank (Summary + Posts). |

**Statuses:** Needs data → Needs scene → Ready to build → Rendered → Posted (or Failed).
**Data rule:** every number comes from the source named in the bank; data files will live in `numbersinmotion/data/`.
**Next:** chart-race renderer + build workflow (same pattern as `flowandformula/`), then posting through the shared
Make scenario with its own brand filter.
