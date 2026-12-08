# Curious Minds Puzzles: build pipeline

Everything for the Curious Minds Puzzles channel runs here on GitHub Actions. Nothing runs on a personal machine.

> **Curious Minds Puzzles Uploader uses YouTube API Services.** It uploads videos only to its owner's YouTube channel.
> **[Privacy policy](PRIVACY.md)** · **[Terms of service](TERMS.md)** · [YouTube Terms of Service](https://www.youtube.com/t/terms) · [Google Privacy Policy](http://www.google.com/policies/privacy)

**Channel:** [YouTube @CuriousMindsPuzzle](https://www.youtube.com/@CuriousMindsPuzzle) · Facebook Page "Curious Minds Puzzles" · X @CMindsPuzzle (pending) · Instagram / TikTok (pending)
**Channel email:** curiousmindpuzzle@gmail.com

## How it works

```
puzzles/bank.json ─► check ─► voice ─► render ─► review ─► YouTube upload ─► Make.com webhook
 (status "Ready      answer    Azure     3 level    Gemini     (Private, then      posts to Instagram
  to build")         verified  TTS       templates  score ≥ 8  Public on schedule) and Facebook
```

1. **Puzzle bank:** every puzzle is a row in `puzzles/bank.json` with its level, text, answer and status.
2. **Check:** each answer is re-solved independently (Gemini) before anything is built. A mismatch stops that puzzle.
3. **Voice:** voiceover lines are generated once and reused where they repeat (hook, close).
4. **Render:** the shared engine renders each puzzle in its level template: a 9:16 Short and a 16:9 version.
5. **Review:** Gemini watches the render and scores it. Below 8 means it isn't uploaded.
6. **Upload:** passing videos go to YouTube, scheduled to go public at the slot's posting time.
7. **Cross-post:** the same run publishes the video and per-platform captions as a GitHub release, then calls the Make.com webhook. A Make scenario posts it to Instagram (Reel) and the Facebook Page (Reel) at the scheduled time. Make only passes the video's web link, so the free Make plan is enough. TikTok, X and LinkedIn come later; they need Make Core because Make has to handle the file itself.

A Sunday job joins the week's puzzles into one long-form compilation.

## Schedule

`.github/workflows/build.yml` runs **daily at 02:00 UTC (06:00 Dubai)** and can be started by hand from the Actions tab (**Run workflow**). Each run processes every puzzle marked `Ready to build`.

## Secrets (Settings → Secrets and variables → Actions)

| Secret | Used for | Where it comes from |
|---|---|---|
| `AZURE_SPEECH_KEY` | Voiceover | Azure Speech resource (existing key can be reused) |
| `AZURE_SPEECH_REGION` | Voiceover | Region of that resource, e.g. `uaenorth` |
| `GEMINI_API_KEY` | Answer check + video review | Google AI Studio |
| `YT_CLIENT_ID` | YouTube upload | Google Cloud project owned by curiousmindpuzzle@gmail.com, OAuth client (Desktop) |
| `YT_CLIENT_SECRET` | YouTube upload | Same OAuth client |
| `YT_REFRESH_TOKEN` | YouTube upload | Generated once for the Curious Minds channel |
| `MAKE_WEBHOOK_URL` | Posting to Instagram and Facebook | The Custom webhook URL of the Curious Minds Make.com scenario |

They are created with the placeholder value `REPLACE_ME`. The setup check (`pipeline/check_setup.py`) reports any secret still set to the placeholder, so a run never fails silently.

**Posting to the other platforms** goes through one Make.com scenario, so no platform API keys are stored here. Each platform is connected once inside Make with the Curious Minds accounts.

**Note on YouTube:** this API project is not locked to Private (tested 8 Dec 2026), so no API audit is needed. Reels are uploaded Private with a scheduled publish time (`publishAt`) and YouTube makes them Public at their slot automatically. Uploads have their own quota of 100 a day (1 unit each).

## Layout

| Path | What it holds |
|---|---|
| `config/channel.json` | Names, handles, level colours, timings, voice settings |
| `puzzles/bank.json` | The puzzle tracker |
| `pipeline/` | Build steps |
| `assets/brand/` | Profile image, banner, Facebook cover |
| `.github/workflows/` | Scheduled jobs |

## Puzzle rules

- Original puzzles only, never copied word for word.
- One puzzle per video, exactly one correct answer, checked twice.
- Level 3 uses invented companies and numbers. Never client data.
- No ages mentioned anywhere: the channel is "for curious minds".

## Credits

- Emoji art: [Twemoji](https://github.com/jdecked/twemoji) by Twitter/X and contributors, CC-BY 4.0.
- Fonts: Poppins, Lilita One and Fredoka (SIL Open Font License).
