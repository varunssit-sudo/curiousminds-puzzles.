# Flow & Formula (Instagram): Excel, Word, PowerPoint, Outlook + Power Automate reels

A separate Instagram account from Curious Minds, built in this repo but kept apart from the puzzle pipeline:
own bank, own tracker, own releases (`ff-001`, `ff-002`, ...), own workflow. The Curious Minds jobs never touch it
(`archive_releases.py` skips `ff-*` releases).

**Handle:** @flowandformula (claimed, professional, linked to the Facebook Page). **Format:** 1080x1920 reels, 25-45 s, large
captions + voiceover (Varun, 8 Dec 2026); structure, pillars, series and the 6-a-week schedule are in `bank.json` → `account`
and the tracker's Plan sheet.

**Plan (8 Dec 2026):** five pillars (Excel, PowerPoint, Word, Outlook, Microsoft 365 apps), six series (Excel in 60 Seconds,
Excel Pro Tricks, Microsoft 365 Hacks, Automate Your Work, AI at Work, Office Challenge), 6 reels a week Mon-Sat 08:30 Dubai.
The approved 15-video launch list is days 1-15 (`launch: true`, each with a `hook`; 10 have a full `script`).

| Path | What it holds |
|---|---|
| `production_spec.md` | Master video production spec (brand, colours, fonts, scenes, voice, quality rules). Every reel follows it. |
| `bank.json` | The post plan: day, series, pillar, hook, script, status, caption, hashtags (max 5), links. Source of truth. |
| `tracker/Flow and Formula Tracker.xlsx` | Rebuilt from the bank after every run (Summary + Posts). |
| `engine.py` | Shared look: Excel sheet, formula bar, step pill, keycaps, cursor, end card. |
| `reels.py` | One scene function per post (FF-001 Flash Fill, FF-002 XLOOKUP, FF-003 Remove Duplicates). |
| `build.py` | Renders every "Ready to build" post that has a scene, uploads it to its release, marks it Rendered. |
| `fonts/` | Inter (SIL Open Font License) and DejaVu Sans Mono (free licence). |

**Statuses:** Needs scene → Ready to build → Rendered → Posted (or Failed).
Adding a post: write its scene in `reels.py`, add it to `REELS`, set the post to "Ready to build"; pushing to main renders it.

**Workflow:** `.github/workflows/flowandformula-build.yml` (on push to these files, or Actions tab → Run workflow, with IDs to re-render).
**Posting:** manual for now. Automating it needs its own Make.com scenario with the new Instagram account connected.

> **Moved (9 Dec 2026):** Flow & Formula now runs from the private repo **faceless-studio** (`channels/flow-and-formula/`).
> Its workflows here are retired (`.github/workflows-retired/`); this folder is kept only as history.
