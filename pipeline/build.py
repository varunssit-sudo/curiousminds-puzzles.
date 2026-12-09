"""Daily build: every puzzle with status "Ready to build" becomes a finished, uploaded Short.

Steps per puzzle:
  1. Answer check  - Gemini solves it independently (normally done earlier by validate_answers.py).
  2. Picture check - a SILENT draft is rendered and Gemini reviews its key frames + script BEFORE any voice
                     is bought; below min_score -> auto-fix and requeue, no ElevenLabs credits spent.
  3. Voice         - only then: per-puzzle lines voiced with ElevenLabs; shared lines from the voice library.
  4. Render + audio review - final render timed to the real voice; Gemini listens; below min_score -> auto-fix.
  5. Upload        - YouTube, scheduled for the puzzle's publish date at the posting time
                     (private if --test), added to its level playlist.
  6. Release       - the MP4 is attached to a GitHub release so Make.com can post it to
                     Instagram and Facebook (see post_social.py).

Usage:
  python pipeline/build.py                 # all "Ready to build"
  python pipeline/build.py --only CM-L2-002 --test   # one puzzle, private, status unchanged
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import traceback
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from common import OUT, ROOT, config, load_bank, playlists, save_bank  # noqa: E402
import gemini  # noqa: E402
from render import render  # noqa: E402
from post_image import render_post  # noqa: E402
from voice import duration, spoken_money, spoken_text, synth  # noqa: E402
from youtube_upload import access_token, upload  # noqa: E402

DUBAI = ZoneInfo("Asia/Dubai")


def pick(variants, idx):
    return variants[idx % len(variants)]


def hook_for(p, tpl=None):
    """(spoken line, on-screen line) with this puzzle's rotating percentage."""
    tpl = tpl or json.loads((ROOT / "config" / "script_template.json").read_text(encoding="utf-8"))
    hp = tpl["hook_percent"][str(p["level"])]
    same_level = [x["id"] for x in load_bank()["puzzles"] if x["level"] == p["level"]]
    idx = same_level.index(p["id"]) if p["id"] in same_level else 0
    n = hp["values"][idx % len(hp["values"])]
    return hp["line"].format(n=n), hp["screen"].format(n=n)


def reveal_text(p, tpl):
    """After a failed audio review the answer is spoken as its own sentence with a longer pause and no quote
    marks, so the voice can't swallow or run it into the explanation (e.g. "Nine!" being skipped)."""
    if not p.get("plain_reveal"):                 # "door." + "!" was voiced as "door.!": drop the answer's own end mark
        return tpl["per_puzzle"]["reveal"].format(**{**p, "answer": p["answer"].rstrip(" .!?")})
    strip = lambda t: re.sub(r"(?<!\w)'|'(?!\w)|[\"\u201c\u201d\u2018\u2019]", "",  # noqa: E731
                             t).replace("!", ".").strip()
    return f"The answer is: {strip(p['answer']).rstrip('.')}. <break time='800ms'/> {strip(p.get('reason', ''))}"


def script_for(p, n):
    tpl = json.loads((ROOT / "config" / "script_template.json").read_text(encoding="utf-8"))
    sh = tpl["shared"]
    lines = {
        "hook": (hook_for(p, tpl)[0], True),
        "puzzle": (spoken_text(tpl["per_puzzle"]["puzzle"].format(**p)), False),
        "prompt": (pick(sh["prompt"], n), True),
        "reveal_intro": (pick(sh["reveal_intro"], n), True),
        "reveal": (spoken_text(reveal_text(p, tpl)), False),
        "outro": (pick(sh["outro"], n), True),
    }
    return lines


def title_for(p, cfg):
    if p.get("type") == "picture_equation" and p.get("title"):
        level = cfg["levels"][str(p["level"])]["name"]
        return f"{p['title'].title()}: can you find the missing number? \U0001F9E9 {level} #shorts"
    q = p["puzzle"].split("?")[0].split(". ")[-1].strip()
    q = (q[:62] + "…") if len(q) > 63 else q
    level = cfg["levels"][str(p["level"])]["name"]
    return f"{q}? \U0001F9E9 {level} #shorts"


def description_for(p, cfg):
    level = cfg["levels"][str(p["level"])]["name"]
    body = p["puzzle"]
    if p.get("type") == "picture_equation" and p.get("rows"):
        import re
        body += "\n\n" + "\n".join(re.sub(r"(\S+?)x(\d+)", lambda m: m.group(1) * int(m.group(2)), r)
                                    for r in p["rows"])
    return (f"{body}\n\nPause and comment your answer before the reveal!\n\n"
            f"Level {p['level']} · {level} | Curious Minds Puzzles\n"
            "New puzzle every day. Follow for more.\n\n"
            "Instagram: https://www.instagram.com/curiousmindspuzzle/\n"
            "Facebook: https://www.facebook.com/curiousmindspuzzles\n\n"
            "#puzzle #brainteaser #riddle #curiousminds #shorts\n\n"
            "Emoji art: Twemoji, CC-BY 4.0")


def tags_for(p):
    base = ["puzzle", "brain teaser", "riddle", "curious minds", "logic puzzle", "can you solve this"]
    if p["level"] == 3:
        base += ["business puzzle", "procurement", "data puzzle"]
    return base


def publish_time(p, cfg):
    t = _publish_time(p, cfg)
    if t and dt.datetime.fromisoformat(t.replace("Z", "+00:00")) <= dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=20):
        return None                               # slot already passed: upload without a schedule
    return t


def _publish_time(p, cfg):
    if not p.get("publish_date"):
        return None
    hh, mm = map(int, (p.get("publish_time") or cfg["upload"]["post_time_dubai"]).split(":"))
    local = dt.datetime.fromisoformat(p["publish_date"]).replace(hour=hh, minute=mm, tzinfo=DUBAI)
    if local <= dt.datetime.now(DUBAI) + dt.timedelta(minutes=30):
        return None
    return local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def add_to_playlist(video_id, level):
    pl = playlists().get(str(level))
    if not pl:
        return
    token = access_token()
    body = json.dumps({"snippet": {"playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
                                 data=body.encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=60).read()


def release(p, *paths, tag=None):
    tag = tag or p["id"]
    from common import media_gh, media_repo
    repo = media_repo()
    media_gh("release", "delete", tag, "-R", repo, "-y", "--cleanup-tag", check=False)
    media_gh("release", "create", tag, *[str(x) for x in paths], "-R", repo, "--title", f"{tag}", "--notes",
             p["puzzle"][:500])
    return [f"https://github.com/{repo}/releases/download/{tag}/{x.name}" for x in paths]


def draft_line(key, text, shared):
    """A voice line for the silent draft: a saved shared recording if one exists (free), otherwise
    silence as long as the line will roughly take to say. Never calls a voice service."""
    import hashlib
    from voice import _provider
    from common import VOICE_CACHE
    provider, voice = _provider()
    if shared:
        cached = VOICE_CACHE / (hashlib.sha1(f"{provider}|{voice}|-3%|{text}".encode()).hexdigest()[:16] + ".mp3")
        if cached.exists() and cached.stat().st_size > 2000:
            return cached, duration(cached)
    plain = re.sub(r"<[^>]+>", " ", text)
    secs = max(1.0, len(plain) / 14.5 + 0.3 * plain.count(". ") + 0.4 * len(re.findall(r"<break", text)))
    path = OUT / "voice" / f"draft_{key}_{abs(hash(text)) % 10**8}.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t",
                    f"{secs:.2f}", str(path)], check=True)
    return path, duration(path)


def apply_fix(p, log):
    """Before rebuilding a puzzle that failed a review, change what caused it."""
    fix = p.get("fix") or {}
    if fix.get("kind") == "audio":
        p["plain_reveal"] = True                  # fresh voice + answer as its own sentence (see reveal_text)
        log(f"  fix #{p.get('fix_attempts', 1)}: audio, re-voicing with a plain reveal")
    elif fix.get("kind") == "video":
        new = gemini.tighten(p["puzzle"], p["answer"], p.get("reason", ""), fix.get("issues", []))
        p.setdefault("original_text", {"puzzle": p["puzzle"], "reason": p.get("reason", "")})
        p.update(new)                             # changed wording -> answer is checked again below
        log(f"  fix #{p.get('fix_attempts', 1)}: video, wording tightened: {new['puzzle'][:70]} | {new['reason'][:60]}")


def review_failed(p, kind, score, issues, cfg, extra=None):
    """A review under min_score: queue an automatic fix and rebuild, up to max_fix_attempts, then stop for Varun."""
    tries = p.get("fix_attempts", 0)
    label = "Audio review" if kind == "audio" else "Review"
    detail = f"{label} {score}: {'; '.join(issues)[:180]}"
    out = dict(extra or {})
    if tries < cfg["review"].get("max_fix_attempts", 3):
        out.update({"status": "Ready to build", "fix": {"kind": kind, "score": score, "issues": issues[:5]},
                    "fix_attempts": tries + 1, "note": f"{detail} -> auto-fix #{tries + 1} queued"})
    else:
        out.update({"status": "Failed", "note": f"{detail} (still under {cfg['review']['min_score']} after "
                                                f"{tries} fixes: needs a manual look)"})
    return out


def build_one(p, n, cfg, test=False, log=print, preview=False):
    level_cfg = cfg["levels"][str(p["level"])]
    if p.get("fix") and not (test or preview):
        apply_fix(p, log)
    from validate_answers import is_checked, run_check
    if is_checked(p):                             # already validated by validate_answers.py earlier in the run
        log(f"  answer check: OK, checked {p.get('answer_checked_at', '')} (Gemini: {p.get('gemini_answer', '')[:80]})")
    else:                                         # e.g. --only on a puzzle the early step hasn't reached
        result = run_check(p)
        log(f"  answer check: {result.upper()} (Gemini: {p.get('gemini_answer', '')[:80]})")
        if result != "OK":
            status = "Answer mismatch" if result == "Mismatch" else "Ready to build"
            return {"status": status, "note": f"Answer check {result.lower()}; Gemini said: {p.get('gemini_answer', '')[:150]}"}

    lines = script_for(p, n)
    script = "\n".join(t for t, _ in lines.values())
    OUT.mkdir(exist_ok=True)
    mp4 = OUT / f"{p['id']}.mp4"
    from visuals import visual_plan
    plan = visual_plan(p)
    plan["hook_text"] = hook_for(p)[1]
    from render import tpl as _tpl
    host = _tpl().get("host") if preview else None    # on-screen host: preview builds only, while it is a test
    host = host if host and host.get("preview") else None
    emojis = plan["emojis"]
    log(f"  visuals: {' '.join(emojis)} | answer {plan['answer_emoji']} | title {plan['title']}")

    # 1. PICTURE FIRST: a silent draft (shared lines from the saved voice library, puzzle lines as timed
    #    silence) is rendered and reviewed by Gemini before any ElevenLabs credits are spent.
    draft_voices = {}
    for k, (text, shared) in lines.items():
        draft_voices[k] = draft_line(k, text, shared)
    _, frames = render(p, level_cfg, p["level"], draft_voices, OUT / f"{p['id']}_draft.mp4", plan=plan, host=host)
    score, issues = gemini.review(frames, script, level_cfg["name"])
    log(f"  picture review (silent draft, before voicing): {score}/10 {issues}")
    if score < cfg["review"]["min_score"] and p.get("review_override"):
        log(f"  picture review under {cfg['review']['min_score']} but the answer is Claude-verified ({p['review_override'][:60]}); going ahead")
    elif score < cfg["review"]["min_score"]:
        return review_failed(p, "video", score, issues, cfg, {"review_score": score})

    # 2. VOICE: only now are the per-puzzle lines voiced with ElevenLabs (shared lines come from the library)
    voices = {}
    for k, (text, shared) in lines.items():
        path = synth(text, shared=shared)
        voices[k] = (path, duration(path))
    log("  voice: " + ", ".join(f"{k} {v[1]:.1f}s" for k, v in voices.items()))

    # 3. FINAL render timed to the real voice, then the audio review
    timeline = {}
    total, frames = render(p, level_cfg, p["level"], voices, mp4, plan=plan, timeline=timeline, host=host)
    log(f"  render: {total:.1f}s -> {mp4.name}")
    jpg = render_post(p, level_cfg, p["level"], OUT / f"{p['id']}.jpg", emojis=emojis)
    log(f"  image post: {jpg.name}")
    a_score, a_issues = gemini.review_audio(mp4, script)
    log(f"  audio review: {a_score}/10 {a_issues}")
    if a_score < cfg["review"]["min_score"] and not preview:
        return review_failed(p, "audio", a_score, a_issues, cfg, {"audio_review": a_score, "review_score": score})
    if a_score < cfg["review"]["min_score"]:      # preview is a design check: keep the video so it can be seen
        log(f"  audio review under {cfg['review']['min_score']}: preview kept anyway")

    if preview:                                   # design check: no YouTube upload, video goes to a preview release
        url, img = release(p, mp4, jpg, tag=f"{p['id']}-preview") if os.environ.get("GITHUB_ACTIONS") else ("", "")
        log(f"  preview: {url}")
        return {"status": p["status"], "preview_url": url, "image_url": img, "review_score": score, "audio_review": a_score,
                "duration_s": round(total, 1)}
    if test:                                      # test: upload now as private
        vid = upload(str(mp4), title_for(p, cfg), description_for(p, cfg), "private", None, tags_for(p))
        log(f"  upload: https://youtu.be/{vid} (private test)")
        url, img = release(p, mp4, jpg) if os.environ.get("GITHUB_ACTIONS") else ("", "")
        return {"status": p["status"], "youtube_id": vid, "video_url": url, "image_url": img,
                "review_score": score, "duration_s": round(total, 1)}
    # normal run: render ahead and park the files on GitHub; publish_youtube.py uploads on the day
    url, img = release(p, mp4, jpg) if os.environ.get("GITHUB_ACTIONS") else ("", "")
    log(f"  rendered and stored: {url}")
    return {"status": "Rendered", "fix": None, "note": "", "audio_review": a_score, "timeline": timeline,
            "loop_polished": True,
            "video_url": url, "image_url": img, "review_score": score,
            "duration_s": round(total, 1), "audio_script": "\n".join(t for t, _ in lines.values())}


def build_allowance(cfg, bank):
    """How many reels this scheduled run may build, and how far ahead (config: schedule.build_plan).
    Phase 1 (until a date): a fixed number per run, any distance ahead (stock up the repository).
    Phase 2: a number per DAY; runs on the same day share it (so 1 a day = the first run of the day)."""
    sch = cfg.get("schedule", {})
    today = dt.datetime.now(DUBAI).date().isoformat()
    for phase in sch.get("build_plan", []):
        if phase.get("until") and today > phase["until"]:
            continue
        ahead = phase.get("ahead_days", sch.get("render_ahead_days", 14))
        if "per_run" in phase:
            return phase["per_run"], ahead
        built_today = sum(1 for p in bank["puzzles"] if str(p.get("last_built", "")).startswith(today)
                          and p.get("status") in ("Rendered", "Uploaded"))
        return max(0, phase.get("per_day", 1) - built_today), ahead
    return sch.get("max_renders_per_run", 10), sch.get("render_ahead_days", 14)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--preview", action="store_true", help="render only; no YouTube upload (implies --test)")
    a = ap.parse_args()
    cfg = config()
    bank = load_bank()
    report = []
    log = lambda s: (print(s), report.append(s))  # noqa: E731
    max_runs, ahead_days = build_allowance(cfg, bank)
    done = 0
    # first due, first built: the queue follows the publish schedule (date, then time), so the reels that go out
    # soonest are always rendered first and nothing later in the calendar jumps ahead of them
    order = sorted(enumerate(bank["puzzles"]),
                   key=lambda np: (np[1].get("publish_date") or "9999", np[1].get("publish_time") or "99:99"))
    for n, p in order:
        if not a.only and done >= max_runs:
            break
        if a.only and p["id"] != a.only:
            continue
        if not a.only and p["status"] != "Ready to build":
            continue
        ahead = ahead_days
        horizon = (dt.datetime.now(DUBAI).date() + dt.timedelta(days=ahead)).isoformat()
        if not a.only and p.get("publish_date", "9999") > horizon:
            continue                              # only build what is due soon (YouTube's daily upload limit)
        log(f"{p['id']} (level {p['level']})")
        done += 1
        try:
            result = build_one(p, n, cfg, test=a.test or a.preview, log=log, preview=a.preview)
        except Exception as e:
            traceback.print_exc()
            if "quota" in str(e).lower() or "credits" in str(e).lower():
                log(f"  STOPPED: the voice service is out of credits ({str(e)[:120]}); the rest wait for the next run")
                p["note"] = "Waiting: ElevenLabs credits used up"
                break
            result = {"status": "Failed", "note": f"{type(e).__name__}: {e}"[:200]}
            log(f"  FAILED: {result['note']}")
        if a.test or a.preview:
            p.setdefault("test_runs", []).append({k: v for k, v in result.items() if k != "status"})
        else:
            p.update(result)
            save_bank(bank)                       # save after each video so a timeout loses nothing
        p["last_built"] = dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")
    save_bank(bank)
    text = "\n".join(report) or "Nothing marked Ready to build."
    (ROOT / "samples").mkdir(exist_ok=True)
    (ROOT / "samples" / "last_build.txt").write_text(text + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write("```\n" + text + "\n```\n")


if __name__ == "__main__":
    main()
