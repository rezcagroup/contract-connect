"""Pull Los Angeles building permit submissions from LA Open Data into data/la.json.

Run: python3 pull_la.py [days]     (default 180 days back), then python3 build.py

Source (Socrata API, no key needed; set LA_APP_TOKEN to avoid rate limits):
  gwh9-jnip  Building and Safety - Building Permits Submitted from 2020 to Present: every building permit from the
             day it is submitted to LADBS, through plan check, to issue, with valuation, floor area, dwelling units
             added, height, construction type, use, the council district and community plan area, and the parcel (APN).
             LADBS publishes no names (owner, applicant, architect or contractor) with it, and refreshes it weekly.

Kept: new buildings, additions and alterations with $500,000+ valuation or 5+ new homes submitted in the window.
Supplemental permits (rechecks and revisions filed against an earlier permit) are left out: they aren't new jobs.
"""
import datetime, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import mapped_district

R = Path(__file__).parent
HOST = "https://data.lacity.org/resource/"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST, MIN_UNITS = 500000, 5
TYPES = ("Bldg-New", "Bldg-Addition", "Bldg-Alter/Repair")
FOLLOW_UP = re.compile(r"\bsupplement(al)?\b|^\s*(revision|revise|to revise|re-?check)\b", re.I)
FIRE = re.compile(r"wild\s?fire|fire rebuild|\beo\s?[18]\b", re.I)


def fetch(req, tries=6):
    """Open a request, retrying with backoff (10s, 20s, 40s...) on 429/5xx errors and network failures."""
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ConnectionError) as e:
            code = getattr(e, "code", None)
            if not (code is None or code == 429 or code >= 500) or attempt == tries:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"LA Open Data request failed ({e}); retry {attempt}/{tries - 1} in {wait}s", file=sys.stderr)
            time.sleep(wait)


def get(dataset, **params):
    """Every row for a query, paging 20,000 at a time."""
    out, offset = [], 0
    while True:
        q = dict(params, **{"$limit": 20000, "$offset": offset, "$order": ":id"})
        req = urllib.request.Request(HOST + dataset + ".json?" + urllib.parse.urlencode(q))
        if os.environ.get("LA_APP_TOKEN"):
            req.add_header("X-App-Token", os.environ["LA_APP_TOKEN"])
        page = fetch(req)
        out += page
        if len(page) < 20000:
            return out
        offset += 20000


def num(v):
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def clean(v):
    return " ".join(str(v or "").split())


def day(v):
    return (v or "")[:10]


def title(v):
    v = clean(v)
    return " ".join(w if any(c.isdigit() for c in w) else w.capitalize() for w in v.split()) if v.isupper() else v


WORDS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}


def units_in(desc):
    m = re.search(r"\(?\b(\d{1,4})\)?\s*(?:new\s+)?(?:dwelling\s+|residential\s+|apartment\s+|affordable\s+)?units?\b", desc, re.I)
    return int(m.group(1)) if m else 0


def stories_in(desc):
    m = re.search(r"\b(\d{1,2}|" + "|".join(WORDS) + r")[\s-]*stor(?:y|ies)\b", desc, re.I)
    return (int(m.group(1)) if m.group(1).isdigit() else WORDS[m.group(1).lower()]) if m else 0


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    types = ",".join("'" + t + "'" for t in TYPES)
    rows = get("gwh9-jnip", **{"$where": f"submitted_date >= '{since}' AND permit_type in ({types}) AND "
                                         f"(valuation::number >= {MIN_COST} OR du_changed::number >= {MIN_UNITS})"})
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("la", {})
    out, seen = [], set()
    for r in sorted(rows, key=lambda r: r.get("status_date", ""), reverse=True):
        pid, desc = clean(r.get("permit_nbr")), clean(r.get("work_desc"))
        try:
            dist = f"District {int(num(r.get('cd')))}"
        except ValueError:
            continue
        if pid in seen or not 1 <= int(num(r.get("cd"))) <= 15 or FOLLOW_UP.search(desc):
            continue
        seen.add(pid)
        dist = mapped_district(num(r.get("lon")), num(r.get("lat")), shapes, dist)
        out.append({
            "id": pid, "addr": title(r.get("primary_address")), "dist": dist, "zip": clean(r.get("zip_code"))[:5],
            "plan": clean(r.get("cpa")), "council": title(r.get("cnc")), "apn": clean(r.get("apn")), "zone": clean(r.get("zone")),
            "lat": round(num(r.get("lat")), 5), "lng": round(num(r.get("lon")), 5),
            "date": day(r.get("submitted_date")), "issued": day(r.get("issue_date")), "cofo": day(r.get("cofo_date")),
            "status": clean(r.get("status_desc")), "statusDate": day(r.get("status_date")),
            "type": clean(r.get("permit_type")), "sub": clean(r.get("permit_sub_type")), "use": clean(r.get("use_desc")),
            "desc": desc[:1200], "cost": round(num(r.get("valuation"))), "sqft": max(0, round(num(r.get("square_footage")))),  # net change: negative when floor area is removed
            "units": max(0, int(num(r.get("du_changed")))) or units_in(desc), "stories": stories_in(desc), "height": round(num(r.get("height"))), "constr": clean(r.get("construction")),
            "review": clean(r.get("business_unit")), "fire": bool(FIRE.search(desc)),
            "ev": clean(r.get("ev")) == "Y", "solar": clean(r.get("solar")) == "Y",
        })
    # A plan-check-only record ("plan check fees collected under this permit. do not issue. pc only") shadows the
    # project's real permit; where that permit is on the list too, the fee record would show the job twice.
    pc_only = re.compile(r"do not issue|pc only|plan check (?:fees )?only|plan check fees collected", re.I)
    real = {x["addr"].upper() for x in out if not pc_only.search(x["desc"])}
    shadow = [x for x in out if pc_only.search(x["desc"]) and x["addr"].upper() in real]
    out = [x for x in out if x not in shadow]
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/la.json")
    (R / "data/la.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                               separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/la.json: {len(out)} permits submitted since {since} ({len(shadow)} plan-check-only records of a listed project left out), {sum(1 for x in out if not x['issued'])} not yet issued, "
          f"{sum(1 for x in out if x['fire'])} wildfire rebuilds, {sum(1 for x in out if x['sqft'])} with floor area")


if __name__ == "__main__":
    main()
