"""Numbers in Motion: download real data for posts whose chart is a World Bank indicator.
Writes data/<id>.csv (year,name,value) straight from the World Bank API and moves the post from
"Needs data" to "Ready to build". Aggregates (World, regions, income groups) are excluded.
Posts from other sources get their CSV added by hand (same columns) and are set to Ready to build."""
import csv, json, os, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = os.path.join(HERE, "bank.json")
API = "https://api.worldbank.org/v2"
RENAME = {"Russian Federation": "Russia", "Egypt, Arab Rep.": "Egypt", "Iran, Islamic Rep.": "Iran", "Korea, Rep.": "South Korea",
          "Venezuela, RB": "Venezuela", "Turkiye": "Turkey", "Hong Kong SAR, China": "Hong Kong", "Macao SAR, China": "Macao",
          "Yemen, Rep.": "Yemen", "Viet Nam": "Vietnam", "Congo, Dem. Rep.": "DR Congo", "Congo, Rep.": "Congo",
          "Bahamas, The": "Bahamas", "Gambia, The": "Gambia", "Lao PDR": "Laos", "Kyrgyz Republic": "Kyrgyzstan",
          "Slovak Republic": "Slovakia", "Czechia": "Czechia", "Syrian Arab Republic": "Syria", "United Arab Emirates": "UAE"}

def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)

def real_countries():
    meta = get(f"{API}/country?format=json&per_page=400")[1]
    return {c["id"] for c in meta if c["region"]["id"] != "NA"}        # region "NA" = aggregate

def fetch(chart):
    ok = real_countries()
    who = ";".join(chart["countries"]) if chart.get("countries") else "all"
    url = f"{API}/country/{who}/indicator/{chart['indicator']}?format=json&per_page=20000&date={chart['start']}:{chart.get('end', 2030)}"
    page = get(url)
    rows = []
    for r in page[1] or []:
        if r["value"] is None or r["countryiso3code"] not in ok:
            continue
        rows.append((int(r["date"]), RENAME.get(r["country"]["value"], r["country"]["value"]), r["value"]))
    if not rows:
        raise RuntimeError("World Bank returned no data for " + chart["indicator"])
    last = max(y for y, _, _ in rows)
    if sum(1 for y, _, _ in rows if y == last) < min(5, len({n for _, n, _ in rows})):
        last -= 1                                   # newest year not complete yet: stop at the one before
    return [r for r in rows if r[0] <= last]

def main():
    bank = json.load(open(BANK))
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    for p in bank["posts"]:
        ch = p.get("chart") or {}
        if p["status"] != "Needs data" or ch.get("kind") != "worldbank":
            continue
        try:
            rows = fetch(ch)
            path = os.path.join("data", p["id"] + ".csv")
            with open(os.path.join(HERE, path), "w", newline="") as f:
                w = csv.writer(f); w.writerow(["year", "name", "value"]); w.writerows(sorted(rows))
            p["data_file"], p["status"], p["notes"] = path, "Ready to build", f"World Bank {ch['indicator']}, {min(r[0] for r in rows)}-{max(r[0] for r in rows)}"
            print("data", p["id"], p["notes"])
        except Exception as e:
            p["notes"] = "Data fetch failed: " + str(e)[:150]
            print("FAILED", p["id"], e)
    json.dump(bank, open(BANK, "w"), indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
