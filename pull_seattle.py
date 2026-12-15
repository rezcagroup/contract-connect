"""Pull Seattle building permits and land use applications from Seattle Open Data into data/seattle.json.

Run: python3 pull_seattle.py [days]     (default 180 days of building permits; land use goes back 365), then python3 build.py
Needs data/shapes.json with the Seattle council districts ("sea", from pull_shapes.py): permits don't name a district,
so each one is placed by its location.

Sources (Socrata API, no key needed; set SEATTLE_APP_TOKEN to avoid rate limits):
  76t5-zqzr  Building Permits (SDCI): every permit from the day the application is accepted, through review and
             corrections, to issue, with estimated cost, housing units added, description, permit class, a link to
             the record in the Seattle Services Portal and the location. A contractor company is named on a few.
  ht3q-kdvx  Land Use Permits: Master Use Permits for multifamily, commercial and other projects, filed before the
             building permit. Kept when no building permit on the list points to them.
  m8qx-ubtq  (data.wa.gov) L&I Contractor License Data: the phone number for a named contractor.
Seattle publishes no owner, applicant or architect names with this data.
"""
import datetime, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

R = Path(__file__).parent
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
LU_DAYS = 365
MIN_COST, MIN_UNITS = 500000, 5
# Land use cases that aren't a building job of their own: lot splits, unit lots and fee changes.
NOT_A_JOB = re.compile(r"subdivi|unit lots?|lot boundary|boundary (between|adjustment)|short plat|MHA payment|payment option|tree removal", re.I)
DONE = ("Withdrawn", "Canceled", "Cancelled", "Expired", "Closed", "Denied", "Void")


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
            print(f"Seattle Open Data request failed ({e}); retry {attempt}/{tries - 1} in {wait}s", file=sys.stderr)
            time.sleep(wait)


def get(host, dataset, **params):
    """Every row for a query, paging 20,000 at a time."""
    out, offset = [], 0
    while True:
        q = dict(params, **{"$limit": 20000, "$offset": offset, "$order": ":id"})
        req = urllib.request.Request(f"https://{host}/resource/{dataset}.json?" + urllib.parse.urlencode(q))
        if os.environ.get("SEATTLE_APP_TOKEN"):
            req.add_header("X-App-Token", os.environ["SEATTLE_APP_TOKEN"])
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


DIRECTIONS = {"N", "S", "E", "W", "NE", "NW", "SE", "SW"}


def title(v):
    """"13001 39TH AVE NE" -> "13001 39th Ave NE"; directions stay in capitals."""
    return " ".join(w if w.upper() in DIRECTIONS else w.lower() if any(c.isdigit() for c in w) else w.capitalize()
                    for w in clean(v).split())


def key(v):
    v = "".join(c for c in clean(v).upper() if c.isalnum() or c == " ")
    return " ".join(w for w in v.split() if w not in ("INC", "LLC", "CORP", "CO", "LTD", "THE", "CORPORATION", "COMPANY"))


def phone(v):
    d = "".join(c for c in str(v or "") if c.isdigit())[-10:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 and d[0] not in "01" else ""


def inside(x, y, ring):
    hit = False
    for i in range(len(ring) - 1):
        (x1, y1), (x2, y2) = ring[i], ring[i + 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def district_of(lng, lat, shapes):
    """The council district whose outline holds the point (outer ring in, holes out); the nearest if on an edge."""
    for name, polys in shapes.items():
        for rings in polys:
            if inside(lng, lat, rings[0]) and not any(inside(lng, lat, h) for h in rings[1:]):
                return name
    best = min(((min(math.hypot(lng - p[0], lat - p[1]) for p in rings[0]), name)
                for name, polys in shapes.items() for rings in polys), default=(1, ""))
    return best[1] if best[0] < 0.01 else ""  # within about 1 km of a district


def mapped_district(lng, lat, shapes, label):
    """The district whose map outline holds the point, where that differs from the city's own label (which can predate
    redistricting); otherwise the city's label. Keeps the district filter and the map in agreement."""
    if lat and lng:
        for name, polys in shapes.items():
            if any(inside(lng, lat, p[0]) and not any(inside(lng, lat, h) for h in p[1:]) for p in polys):
                return name
    return label


WORDS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}


def stories_in(desc):
    m = re.search(r"\b(\d{1,2}|" + "|".join(WORDS) + r")[\s-]*stor(?:y|ies)\b", desc, re.I)
    return (int(m.group(1)) if m.group(1).isdigit() else WORDS[m.group(1).lower()]) if m else 0


def sqft_in(desc):
    m = re.search(r"([\d,]{3,9})\s*(?:sq\.?\s*f(?:ee)?t|s\.?f\.?\b|sqft|square f)", desc, re.I)
    return int(m.group(1).replace(",", "")) if m and m.group(1).replace(",", "").isdigit() else 0


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    lu_since = (today - datetime.timedelta(days=LU_DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("sea") or sys.exit("data/shapes.json has no Seattle districts: run python3 pull_shapes.py sea")
    bps = get("data.seattle.gov", "76t5-zqzr", **{"$where": f"applieddate >= '{since}' AND permittypemapped = 'Building' AND "
                                                            f"(estprojectcost >= {MIN_COST} OR housingunitsadded >= {MIN_UNITS})"})
    lus = get("data.seattle.gov", "ht3q-kdvx", **{"$where": f"applieddate >= '{lu_since}' AND (estprojectcost >= {MIN_COST} OR housingunitsadded >= {MIN_UNITS})"})
    linked = {clean(b.get("relatedmup")) for b in bps if clean(b.get("relatedmup"))}

    # Phones for the few named contractors, from the state contractor license list.
    names = sorted({clean(b.get("contractorcompanyname")) for b in bps if clean(b.get("contractorcompanyname"))})
    lic = {}
    for i in range(0, len(names), 40):
        part = names[i:i + 40]
        ors = " OR ".join("upper(businessname) = '" + n.upper().replace("'", "''") + "'" for n in part)
        for l in get("data.wa.gov", "m8qx-ubtq", **{"$select": "businessname,phonenumber,contractorlicensestatus", "$where": ors}):
            if phone(l.get("phonenumber")) and (key(l["businessname"]) not in lic or l.get("contractorlicensestatus") == "ACTIVE"):
                lic[key(l["businessname"])] = phone(l["phonenumber"])

    out = []
    for src, r in [("bp", b) for b in bps] + [("lu", l) for l in lus if clean(l.get("permitnum")) not in linked]:
        lat, lng = num(r.get("latitude")), num(r.get("longitude"))
        status = clean(r.get("statuscurrent"))
        if not lat or (src == "lu" and status in DONE):
            continue
        dist = district_of(lng, lat, shapes)
        if not dist:
            continue
        desc = clean(r.get("description"))
        if src == "lu" and (NOT_A_JOB.search(desc) or clean(r.get("permitclass")) == "Single Family/Duplex" and num(r.get("housingunitsadded")) < MIN_UNITS):
            continue  # lot splits, fee changes and small single-family land use cases are not building jobs
        if clean(r.get("permittypedesc")) == "Temporary":
            continue
        gc = clean(r.get("contractorcompanyname"))
        link = r.get("link")
        out.append({
            "id": clean(r.get("permitnum")), "src": src, "addr": title(r.get("originaladdress1")), "dist": dist,
            "zip": clean(r.get("originalzip"))[:5], "lat": round(lat, 5), "lng": round(lng, 5),
            "date": day(r.get("applieddate")), "issued": day(r.get("issueddate")), "decision": day(r.get("decisiondate")),
            "done": day(r.get("completeddate")), "status": status, "cls": clean(r.get("permitclass")),
            "work": clean(r.get("permittypedesc")), "desc": desc[:1200], "cost": round(num(r.get("estprojectcost"))),
            "units": int(num(r.get("housingunitsadded"))), "stories": stories_in(desc), "sqft": sqft_in(desc), "removed": int(num(r.get("housingunitsremoved"))),
            "mup": clean(r.get("relatedmup")), "zoning": clean(r.get("zoning")), "cycles": int(num(r.get("numberreviewcycles"))),
            "link": clean(link.get("url") if isinstance(link, dict) else link),
            "gc": [gc, lic.get(key(gc), "")] if gc else 0,
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/seattle.json")
    (R / "data/seattle.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "luSince": lu_since, "minCost": MIN_COST, "rows": out},
                                                    separators=(",", ":"), ensure_ascii=False))
    bp = [x for x in out if x["src"] == "bp"]
    print(f"Wrote data/seattle.json: {len(bp)} building permits since {since} ({sum(1 for x in bp if not x['issued'])} not yet issued, "
          f"{sum(1 for x in bp if x['gc'])} with a contractor, {sum(1 for x in bp if x['gc'] and x['gc'][1])} with a phone), "
          f"{len(out) - len(bp)} land use applications since {lu_since} with no building permit yet")


if __name__ == "__main__":
    main()
