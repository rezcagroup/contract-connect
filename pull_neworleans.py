"""Pull City of New Orleans building permits from the city's open data into data/neworleans.json.

Run: python3 pull_neworleans.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with New Orleans' council districts ("nola", from pull_shapes.py): most permits don't name a
district, so each is placed by its location.

Source (Socrata on data.nola.gov, public, no key needed):
  rcm3-fn58  BLDS Permits: every permit the City of New Orleans issues, updated daily, with the construction value,
      type, description, land use, the property owner, the applicant and the contractor, the parcel (PIN) and location.
      Published once issued, not while in review.

Kept: new construction and renovation permits with $250,000+ construction value. Electrical, mechanical, gas,
generator, elevator, roofing and hood permits at the same parcel are shown as trade contractors (their stated
value repeats the whole project's, so they aren't rows of their own). Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of, mapped_district

R = Path(__file__).parent
API = "https://data.nola.gov/resource/rcm3-fn58.json"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 250000  # lower than the other cities ($500K): New Orleans has few large permits
KINDS = {"New Construction": ["new", "New construction", 25], "Renovation (Structural)": ["reno", "Structural renovation", 12],
         "Renovation (Structural or Non-structural)": ["reno", "Renovation", 10], "Renovation (Non-Structural)": ["amend", "Interior renovation", 10]}
SUBS = {"Electrical Service / Circuit / Feeder": "Electrical", "Mechanical HVAC": "Mechanical (HVAC)", "Mechanical Fuel Gas": "Gas piping",
        "Permanent Generator": "Generator", "Moving Equipment": "Elevator", "Residential Re-Roofing": "Roofing", "Hoods": "Kitchen hood"}
STAGE = {"Permit Issued": 0, "Foundation Release": 1, "Meter Release": 1, "Finaled": 2, "Closed": 2, "Certificate of Occupancy": 2}
PUBLIC = re.compile(r"\b(CITY OF NEW ORLEANS|ORLEANS PARISH|STATE OF LOUISIANA|UNITED STATES|SCHOOL BOARD|HOUSING AUTHORITY|"
                    r"SEWERAGE (AND|&) WATER|PORT OF NEW ORLEANS|BOARD OF (SUPERVISORS|COMMISSIONERS)|REGIONAL TRANSIT|"
                    r"NOLA PUBLIC SCHOOLS|ERNEST N MORIAL|UNIVERSITY OF NEW ORLEANS|LOUISIANA STATE UNIVERSITY)\b", re.I)


def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(1, 7):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "contract-connect-pull"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"New Orleans request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(where):
    rows, offset = [], 0
    while True:
        page = get({"$where": where, "$order": "numstring", "$limit": 5000, "$offset": offset})
        rows += page
        if len(page) < 5000:
            return rows
        offset += 5000


UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "PLLC", "II", "III", "IV", "USA", "LA", "DBA", "JV", "HVAC", "MEP", "AIA", "RNGD", "NOLA"}


def name(v):
    """Names the city writes in ALL CAPS ("PERRIER ESQUERRE CONTRACTORS, LLC") in title case; others as written."""
    v = clean(v)
    if not v.isupper():
        return v
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w) for w in v.split())


def clean(v):
    return " ".join(str(v or "").split())


def num(v):
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def summary(text):
    """The first paragraph of the description, without the inspection notes the city adds below it."""
    text = clean(re.split(r"\r?\n\s*\r?\n", str(text or "").strip())[0])
    if sum(c.isupper() for c in text) > 0.6 * max(1, sum(c.isalpha() for c in text)):  # ALL CAPS -> sentence case
        text = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), text.lower())
    return text if len(text) <= 320 else text[:317].rsplit(" ", 1)[0] + "..."


def quote(values):
    return ",".join("'" + v.replace("'", "''") + "'" for v in values)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("nola") or sys.exit(
        "data/shapes.json has no New Orleans council districts: run python3 pull_shapes.py nola")
    rows = query(f"issuedate >= '{since}' AND constrval >= {MIN_COST} AND type IN ({quote(KINDS)})")
    # Trade permits at the same parcels, from 90 days before the window on (trades are often pulled before the building permit is issued).
    pins = sorted({clean(r.get("pin")) for r in rows if clean(r.get("pin"))})
    early = (today - datetime.timedelta(days=DAYS + 90)).isoformat()
    trades = {}
    for i in range(0, len(pins), 100):
        for t in query(f"filingdate >= '{early}' AND type IN ({quote(SUBS)}) AND pin IN ({quote(pins[i:i + 100])})"):
            co = name(t.get("contractors"))
            if co:
                trades.setdefault(clean(t.get("pin")), {}).setdefault(SUBS[t["type"]], co)
    out, unplaced = [], 0
    for r in rows:
        loc = r.get("location_1") or {}
        lat, lng = num(loc.get("latitude")), num(loc.get("longitude"))
        letter = clean(r.get("councildist")).strip(",").upper()
        dist = f"District {letter}" if letter in "ABCDE" and len(letter) == 1 else district_of(lng, lat, shapes) if lat else ""
        dist = mapped_district(lng, lat, shapes, dist) if dist else dist
        if not dist:
            unplaced += 1
            continue
        owner, app, gc = name(r.get("owner")), name(r.get("applicant")), name(r.get("contractors"))
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Property owner of record"])
        if gc:
            contacts.append(["Contractor", gc, "", "Contractor on the permit"])
        if app and app.upper() not in (owner.upper(), gc.upper()):
            contacts.append(["Applicant", app, "", "Filed the permit"])
        use = clean(r.get("landuse"))
        res = bool(re.search(r"family|residential|duplex", use, re.I))
        desc = summary(r.get("description"))
        units = re.search(r"\b(\d{1,4})[\s-]*(?:residential |apartment |dwelling |senior )*(?:units?|apartments)\b", desc, re.I)
        stories = re.search(r"\b(\d{1,2}|one|two|three|four|five|six)[\s-]*stor(?:y|ies)\b", desc, re.I)
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        pin, numstr = clean(r.get("pin")), clean(r.get("numstring"))
        subs = [[trade, co, ""] for trade, co in trades.get(pin, {}).items() if co.upper() != gc.upper()]
        links = [["NOLA One Stop", f"Permit {numstr}: plans, inspections and fees",
                  "https://onestopapp.nola.gov/Redirect.aspx?SearchString=" + urllib.parse.quote(numstr)]]
        if pin:
            links.append(["Orleans Parish Assessor", f"Parcel {pin}: owner, mailing address and property records", "https://nolaassessor.com/"])
        status = clean(r.get("currentstatus"))
        out.append({
            "id": numstr, "addr": re.sub(r"(\d)(St|Nd|Rd|Th)\b", lambda m: m[1] + m[2].lower(), re.sub(r"\s+(-\w+|HM)$", "", clean(r.get("address")).split(", ")[0])), "dist": dist,
            "lat": round(lat, 5), "lng": round(lng, 5), "city": "",
            "date": clean(r.get("issuedate"))[:10], "applied": clean(r.get("filingdate"))[:10], "issued": clean(r.get("issuedate"))[:10],
            "stage": STAGE.get(status, 0), "status": status or "Permit Issued",
            "res": res, "kind": KINDS[r["type"]], "use": use, "name": "", "desc": desc,
            "cost": round(num(r.get("constrval"))), "sqft": max(0, int(num(r.get("bldgarea")))),  # the city enters -1 for "not stated"
            "units": int(units[1]) if units else (1 if use == "Single Family" else 0),
            "stories": (words.get(stories[1].lower()) or int(stories[1])) if stories else 0,
            "scope": [], "contacts": contacts, "subs": subs, "pub": bool(PUBLIC.search(owner)), "links": links,
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/neworleans.json")
    (R / "data/neworleans.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                       separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/neworleans.json: {len(out)} building permits issued since {since} ({unplaced} not placed in a district left out); "
          f"{sum(1 for x in out if any(c[0] == 'Contractor' for c in x['contacts']))} with a contractor, "
          f"{sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
