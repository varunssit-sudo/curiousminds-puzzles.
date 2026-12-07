"""Run ONE step of the pipeline on demand, for chosen puzzles: the "Run one step" workflow calls this.

Steps (pick one):
  check     Gemini answer check (batches of 10; also picks title, pictures, answer emoji). Changes status
            only as the normal check does (Answer mismatch / back to Ready to build).
  build     the full normal build for these puzzles: picture check -> voice -> render -> audio check ->
            stored on a release -> status Rendered. Same rules and auto-fix as the daily build.
  preview   reel + poster rendered and reviewed, stored on a "<id>-preview" release; nothing else changes
            (no YouTube, status untouched). Uses voice credits like a real build.
  posters   the quiz poster only (no voice, no Gemini): replaces the poster on the puzzle's release, or
            goes to a "<id>-poster" release if the reel isn't built yet.
  review    Gemini picture + audio review of reels ALREADY built (downloads them; no voice, no render).
            Scores are saved in the bank and listed in the run summary; status untouched.
  upload    upload these rendered reels to YouTube now (scheduled for their slot if it's still ahead).
  archive   tidy the Releases list now (same as the 04:17 run).
  polish    give reels already built the clean loop ending (re-edits only the last 0.6 s; no new voice).
  poster-check  make sure every built reel has its poster; draws and stores any that are missing.
  tracker   rebuild the tracker Excel only.
  credits   ElevenLabs credits used / left this billing month and when they reset (no puzzles needed);
            the Monday/Tuesday night build window reads this before building extra reels.

Choose puzzles with --ids CM-L1-019,CM-L2-019, or --next N (the next N by publish date that the step
applies to), or --date YYYY-MM-DD (all puzzles on that day). Examples:
  python pipeline/run_step.py posters --next 5
  python pipeline/run_step.py review --date 2026-12-12
  python pipeline/run_step.py preview --ids CM-L2-032
"""
import argparse
import datetime as dt
import os
import subprocess
import sys
import tempfile
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import OUT, config, load_bank, save_bank  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")
WANTS = {"check": ("Needs review", "Ready to build", "Answer mismatch", "Failed"),
         "build": ("Ready to build",), "preview": ("Ready to build", "Rendered", "Uploaded", "Failed"),
         "posters": ("Ready to build", "Rendered", "Uploaded"), "review": ("Rendered", "Uploaded"),
         "upload": ("Rendered",), "polish": ("Rendered", "Uploaded"), "poster-check": ("Rendered", "Uploaded")}


def pick(bank, step, ids, nxt, date):
    ps = bank["puzzles"]
    if ids:
        want = [x.strip() for x in ids.split(",") if x.strip()]
        found = [p for p in ps if p["id"] in want]
        missing = set(want) - {p["id"] for p in found}
        if missing:
            print(f"not in the bank: {', '.join(sorted(missing))}")
        return found
    pool = [p for p in ps if p.get("status") in WANTS.get(step, ())]
    if date:
        return [p for p in pool if p.get("publish_date") == date]
    pool.sort(key=lambda p: (p.get("publish_date") or "9999", p.get("publish_time") or ""))
    return pool[: (nxt or 1)]


def report(lines):
    text = "\n".join(lines) or "Nothing selected."
    print(text)
    (OUT.parent / "samples").mkdir(exist_ok=True)
    (OUT.parent / "samples" / "last_step.txt").write_text(text + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write("```\n" + text + "\n```\n")


def key_frames(mp4):
    """Five JPEG frames (hook, puzzle, timer, reveal, outro) from a finished reel."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(mp4)], capture_output=True, text=True, check=True).stdout)
    out = []
    for f in (0.06, 0.3, 0.55, 0.8, 0.93):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{dur * f:.2f}", "-i", str(mp4), "-frames:v", "1",
                            "-vf", "scale=540:960", "-f", "image2", "-c:v", "mjpeg", "-"], capture_output=True)
        if r.returncode == 0 and r.stdout:
            out.append(r.stdout)
    return out


def credits_lines(cfg):
    """ElevenLabs subscription usage, read with the repo's key (needs the key's user_read permission)."""
    import json
    key = os.environ.get("ELEVENLABS_API_KEY", "")
    if not key or key == "REPLACE_ME":
        return ["credits: no ELEVENLABS_API_KEY in this run"]
    req = urllib.request.Request("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            sub = json.load(r)
    except Exception as e:                         # e.g. the key lacks user_read
        return [f"credits: could not read ElevenLabs usage ({type(e).__name__}: {str(e)[:120]})"]
    used, limit = int(sub.get("character_count", 0)), int(sub.get("character_limit", 0))
    reset = sub.get("next_character_count_reset_unix")
    when = dt.datetime.fromtimestamp(reset, DUBAI).strftime("%Y-%m-%d %H:%M") if reset else "unknown"
    return [f"credits: used {used} of {limit}, left {max(limit - used, 0)}, resets {when} Dubai",
            f"credits_left={max(limit - used, 0)}", f"credits_reset={when}"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["check", "build", "preview", "posters", "review", "upload", "archive", "tracker",
                                     "polish", "poster-check", "credits"])
    ap.add_argument("--ids", default="")
    ap.add_argument("--next", type=int, default=0)
    ap.add_argument("--date", default="")
    a = ap.parse_args()
    cfg = config()
    bank = load_bank()
    lines = []
    now = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")

    if a.step == "credits":
        return report(credits_lines(cfg))
    if a.step in ("archive", "tracker"):
        script = "archive_releases.py" if a.step == "archive" else "tracker_xlsx.py"
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), script)], check=True)
        return
    chosen = pick(bank, a.step, a.ids, a.next, a.date)
    lines.append(f"step: {a.step} | puzzles: {', '.join(p['id'] for p in chosen) or 'none'}")
    if not chosen:
        return report(lines)

    if a.step == "check":
        from validate_answers import BATCH, apply_status, run_batch
        for s in range(0, len(chosen), BATCH):
            batch = chosen[s:s + BATCH]
            for p, res in zip(batch, run_batch(batch)):
                apply_status(p, res)
                lines.append(f"{p['id']}: {res} (ours: {p['answer'][:50]} | Gemini: {p.get('gemini_answer', '')[:60]})")
        save_bank(bank)

    elif a.step in ("build", "preview"):
        import build
        for p in chosen:
            n = bank["puzzles"].index(p)
            lines.append(f"{p['id']} (level {p['level']})")
            try:
                res = build.build_one(p, n, cfg, log=lines.append, preview=a.step == "preview")
            except Exception as e:
                res = {"status": "Failed" if a.step == "build" else p["status"], "note": f"{type(e).__name__}: {e}"[:200]}
                lines.append(f"  FAILED: {res['note']}")
            if a.step == "build":
                p.update(res)
                p["last_built"] = now
            else:
                p.setdefault("test_runs", []).append({k: v for k, v in res.items() if k != "status"})
            save_bank(bank)

    elif a.step == "posters":
        from post_image import render_post
        from build import release
        from common import media_gh, media_repo
        OUT.mkdir(exist_ok=True)
        for p in chosen:
            lv = cfg["levels"][str(p["level"])]
            jpg = render_post(p, lv, p["level"], OUT / f"{p['id']}.jpg", emojis=p.get("visual_emojis"))
            if not os.environ.get("GITHUB_ACTIONS"):
                lines.append(f"{p['id']}: poster drawn at {jpg} (not stored outside GitHub)")
                continue
            if p.get("status") in ("Rendered", "Uploaded") and p.get("image_url", "").endswith(f"/{p['id']}/{p['id']}.jpg"):
                media_gh("release", "upload", p["id"], str(jpg), "-R", media_repo(), "--clobber")
                lines.append(f"{p['id']}: poster replaced on its release")
            else:
                (url,) = release(p, jpg, tag=f"{p['id']}-poster")
                p.setdefault("test_runs", []).append({"poster_url": url, "at": now})
                lines.append(f"{p['id']}: poster stored at {url}")
        save_bank(bank)

    elif a.step == "review":
        import gemini
        for p in chosen:
            if not p.get("video_url"):
                lines.append(f"{p['id']}: no reel file to review")
                continue
            with tempfile.TemporaryDirectory() as tmp:
                mp4 = os.path.join(tmp, "r.mp4")
                urllib.request.urlretrieve(p["video_url"], mp4)
                script = p.get("audio_script", "")
                lv = cfg["levels"][str(p["level"])]["name"]
                score, issues = gemini.review(key_frames(mp4), script, lv)
                a_score, a_issues = gemini.review_audio(mp4, script) if script else (None, ["no script saved"])
            p.update({"rereview": {"at": now, "picture": score, "picture_issues": issues[:5],
                                   "audio": a_score, "audio_issues": (a_issues or [])[:5]}})
            flag = "" if score >= cfg["review"]["min_score"] and (a_score or 10) >= cfg["review"]["min_score"] else "  <- under 8"
            lines.append(f"{p['id']}: picture {score}/10, audio {a_score}/10{flag} {issues[:2]} {(a_issues or [])[:2]}")
        save_bank(bank)

    elif a.step == "polish":                      # clean loop ending on reels already built (no new voice)
        import polish_loop
        polish_loop.run([p for p in chosen if not p.get("loop_polished")], log=lines.append)
        save_bank(bank)

    elif a.step == "poster-check":                # every built reel has its poster; missing ones are drawn
        from post_image import render_post
        from build import release
        from common import media_gh, media_repo
        for p in chosen:
            url = p.get("image_url", "")
            ok = False
            if url:
                try:
                    req = urllib.request.Request(url, method="HEAD")
                    ok = urllib.request.urlopen(req, timeout=30).status == 200
                except Exception:
                    ok = False
            if ok:
                lines.append(f"{p['id']}: poster OK")
                continue
            lv = cfg["levels"][str(p["level"])]
            OUT.mkdir(exist_ok=True)
            jpg = render_post(p, lv, p["level"], OUT / f"{p['id']}.jpg", emojis=p.get("visual_emojis"))
            if os.environ.get("GITHUB_ACTIONS"):
                tag = (p.get("video_url") or "").split("/")[-2] or p["id"]
                media_gh("release", "upload", tag, str(jpg), "-R", media_repo(), "--clobber")
                p["image_url"] = f"https://github.com/{media_repo()}/releases/download/{tag}/{jpg.name}"
            lines.append(f"{p['id']}: poster was missing, drawn and stored")
        save_bank(bank)

    elif a.step == "upload":
        ids = ",".join(p["id"] for p in chosen)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "publish_youtube.py"), "--ids", ids],
                       check=False)
        return report(lines)
    report(lines)


if __name__ == "__main__":
    main()
