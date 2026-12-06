# Flow & Formula (Instagram): Excel, Word, PowerPoint, Outlook + Power Automate reels

A separate Instagram account from Curious Minds, built in this repo but kept apart from the puzzle pipeline:
own bank, own tracker, own releases (`ff-001`, `ff-002`, ...), own workflow. The Curious Minds jobs never touch it
(`archive_releases.py` skips `ff-*` releases).

**Handle:** @flowandformula (pending: Varun to claim). **Format:** 1080x1920 reels, 15-20 s, no voice; add a trending
track in Instagram when posting.

| Path | What it holds |
|---|---|
| `bank.json` | The post plan (Excel, Word, PowerPoint, Outlook, Power Automate): day, series, status, caption, hashtags (max 5), links. Source of truth. |
| `tracker/Flow and Formula Tracker.xlsx` | Rebuilt from the bank after every run (Summary + Posts). |
| `engine.py` | Shared look: Excel sheet, formula bar, step pill, keycaps, cursor, end card. |
| `reels.py` | One scene function per post (FF-001 Flash Fill, FF-002 XLOOKUP, FF-003 Remove Duplicates). |
| `build.py` | Renders every "Ready to build" post that has a scene, uploads it to its release, marks it Rendered. |
| `fonts/` | Inter (SIL Open Font License) and DejaVu Sans Mono (free licence). |

**Statuses:** Needs scene → Ready to build → Rendered → Posted (or Failed).
Adding a post: write its scene in `reels.py`, add it to `REELS`, set the post to "Ready to build"; pushing to main renders it.

**Workflow:** `.github/workflows/flowandformula-build.yml` (on push to these files, or Actions tab → Run workflow, with IDs to re-render).
**Posting:** manual for now. Automating it needs its own Make.com scenario with the new Instagram account connected.
