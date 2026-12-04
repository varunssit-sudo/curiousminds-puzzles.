"""Picks 5 hashtags per post (Instagram's limit): brand, level, topic, Dubai/UAE and reach.

Pools live in config/hashtags.json and rotate by date, so each day uses a fresh mix.
"""
import datetime as dt
import json
import re

from common import ROOT

POOLS = json.loads((ROOT / "config" / "hashtags.json").read_text())


def topic_of(p):
    text = f"{p.get('puzzle', '')} {p.get('answer', '')}".lower()
    if p.get("visual"):
        return "visual"
    if "$" in text or "dollar" in text or "cent" in text:
        return "money"
    if re.search(r"\d", text):
        return "math"
    if any(w in text for w in ("liar", "truth", "door", "switch", "brother", "sister", "guard")):
        return "logic"
    if any(w in text for w in ("what has", "what am i", "letter", "word")):
        return "word"
    return "default"


def pick(p, kind="reel", day=None):
    day = day or p.get("publish_date") or dt.date.today().isoformat()
    n = dt.date.fromisoformat(day).toordinal()
    lv = POOLS["level"][str(p["level"])]
    tp = POOLS["topic"].get(topic_of(p), POOLS["topic"]["default"])
    tags = [POOLS["brand"][0], lv[n % len(lv)], tp[n % len(tp)],
            POOLS["local"][n % len(POOLS["local"])], POOLS["reach"][kind][n % len(POOLS["reach"][kind])]]
    out = []
    for t in tags:                      # no duplicates; backfill from the level pool
        if t in out:
            t = next(x for x in lv + tp + POOLS["topic"]["default"] if x not in out)
        out.append(t)
    return out[:5]
