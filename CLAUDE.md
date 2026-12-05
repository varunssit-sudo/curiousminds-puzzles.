# Curious Minds Puzzles: rules for every chat and agent

Faceless puzzle channel **Curious Minds Puzzles** on YouTube (@CuriousMindsPuzzle), Instagram (@curiousmindspuzzle) and the Facebook Page "Curious Minds Puzzles". Account email: curiousmindpuzzle@gmail.com (never Varun's personal accounts). Everything is built and published by GitHub Actions in this repo; nothing runs on Varun's computers.

## How it runs (all automatic)
1. **Puzzle bank** `puzzles/bank.json` is the source of truth. Status flow: Ready to build → Rendered (video + image stored on a GitHub release) → Uploaded (YouTube) → posted. Side states: Failed, Needs visual template, Answer mismatch.
2. **Render ahead** `build.yml` (06:00 and 18:00 Dubai, or push `samples/build.trigger`): `replenish.py` first adds 50 puzzles when 5 or fewer are left; then `validate_answers.py` has Gemini solve every unchecked puzzle on its own **before any voice or video** (up to 40 a run, soonest first; results in the tracker's "Gemini answer" and "Answer check" columns; a mismatch becomes status "Answer mismatch" and is not built; an edited puzzle is re-checked automatically and requeued when it passes); then `build.py` renders up to 10 puzzles due in the next 14 days, **soonest slot first** (first due, first built): ElevenLabs voice → render → Gemini **video review** and **audio review** (both must score 8+) → GitHub release. A review under 8 is **auto-fixed and requeued** (status back to Ready to build, `fix` + `fix_attempts` in the bank): audio fails are re-voiced with the answer as its own sentence (`plain_reveal`), video fails get Gemini-tightened wording (answer unchanged, original kept in `original_text`, answer re-checked). After 3 fixes (`review.max_fix_attempts`) it stays Failed for Varun.
3. **YouTube** `publish-youtube.yml` (05:00 and 11:00 Dubai, or push `samples/youtube.trigger` with a date): uploads rendered videos **first built, first uploaded**: everything due today or earlier, oldest slot first (overdue ones go up at once, today's are scheduled for their slots), into the level playlist. The MP4s live on GitHub releases, which never expire; the 14-day run download is only a convenience copy. Until Google approves the API audit, uploads stay Private and are made public by hand in YouTube Studio.
4. **Instagram + Facebook** `post-social.yml` (hourly): sends each Reel to the Make.com webhook when its slot arrives; one image post a day at 12:00 (the evening puzzle). Make scenario 8984350 (team 1090897) routes to Instagram (connection 13658495) and the Facebook Page (connection 13660729).
5. **Release archive** `archive-releases.yml` (04:30 Dubai): the Releases list holds only reels and posters still waiting to go out (Rendered, or Uploaded but not yet posted / day not over). Finished ones are copied to `archive-YYYY-MM` (by publish month), test/preview and rejected renders to `archive-tests`; the copy is size-checked before the puzzle's own release is deleted, and the bank's links are pointed at the archive. `pipeline/archive_releases.py --dry-run` shows the plan.
6. **Tracker** `tracker/Curious Minds Tracker.xlsx` is rebuilt after every run from the bank: schedule, audio script, video script, titles, captions, status per channel, and the Feedback log.

Tests: `--preview` renders without YouTube (`samples/build.trigger` first line `--only <ID> --preview`); `post_social.py --dry-run --at "YYYY-MM-DD HH:MM"` shows what would post. Never post a scheduled puzzle early as a test: it is then marked posted and skipped on its day.

## Schedule
- From 5 Dec 2026: days 1-21 three Reels a day (09:00 L1, 14:00 L2, 19:00 L3, Dubai); after that one a day at 19:00. Image post daily 12:00.
- Old-school classic puzzles and riddles first. Visual puzzles (matchsticks, triangles…) wait for a diagram template.

## Content rules (Varun's decisions; full list in config/feedback_log.json)
- Three levels: 1 Quick Thinkers (teal), 2 Brain Teasers (amber), 3 Business Case (violet). No ages anywhere: "for curious minds".
- Money in **US dollars only**. Under $1 is shown and spoken as cents ("50 cents"); all amounts and symbols are spoken as words (voice.spoken_text). Characters the fonts can't draw are swapped (common.screen_text).
- Hook: rotating percentage per level (L1 54-71%, L2 31-46%, L3 2-7%), 5 values each, repeats only after 5 videos of that level.
- Instagram allows at most **5 hashtags**: brand + level + topic + Dubai/UAE + reach, rotating daily (config/hashtags.json).
- Voice: ElevenLabs "Puzzle voice" (tVrM8QsFiHlHZf0ly1sA); Azure Andrew is the fallback.

## The template (reuse, don't re-invent)
All look-and-sound settings are in `config/template.json` (sounds and volumes, timings, music level) and `config/channel.json` (level colours, timers). Assets: `assets/templates` (background, logo, brain countdown, card), `assets/sfx` (sparkle, blip, tick, tock, chime, tada, pop, music bed; regenerate with `pipeline/make_assets.py`), `assets/fonts` (Lilita One, Fredoka, Poppins), `assets/emoji` (Twemoji, CC-BY 4.0, credited). Scenes: intro burst → hook (percentage + typed title, rays) → puzzle (pictures, inline icons, word-by-word text, no card) → "pause & comment" then brain countdown with tick-tock → reveal (card swoop, ANSWER badge, celebration) → outro (Did you get it? FOLLOW). Change the template once, prove it with a `--preview` build, then let the queue use it.

## Working rules for Claude
- **Usage:** keep Claude usage under 80% of both the daily (current session) and weekly limits. In night sessions (22:00-06:00 Dubai) use spare capacity up to that cap so it isn't wasted; re-check usage before every 5th video or batch. Rendering runs on GitHub and costs no Claude usage; ElevenLabs (34,000 credits a month, about 300 a video) and the Gemini free tier are the real limits.
- Never type passwords or keys; secrets live only in the repo's Actions secrets.
- Another Claude session may also be working in this repo: fetch and rebase before every push, never overwrite puzzles you didn't change, and keep both sides' work when merging `puzzles/bank.json`.
- Commit messages end with the Co-Authored-By and Claude-Session lines. Report results plainly: what was built, links, scores, and what Varun must do.
