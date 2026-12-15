"""Pull City of Cincinnati building permits from the city's open data into data/cincinnati.json.

Run: python3 pull_cincinnati.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with Cincinnati's neighborhoods ("cin", from pull_shapes.py): each permit is placed by its location
(the US Census geocoder places the few the city publishes without one).

Source (Socrata on data.cincinnati-oh.gov, public, no key needed):
  uhjb-xac9  Cincinnati Building Permits: every permit the city issues, updated daily, with the estimated project
      cost, work class, use group, square footage, units, the contractor's company, the parcel, the location and a
      link to the permit's page on the county's permit system (CAGIS). HVAC, plumbing, fire protection and elevator
      permits at the same parcel are listed as trade contractors. Published once issued.

Kept: building permits (new buildings, additions, alterations and repairs) with $500,000+ estimated cost.
Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
API = "https://data.cincinnati-oh.gov/resource/uhjb-xac9.json"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = {"New Building": ["new", "New building", 25], "Addition": ["reno", "Addition", 12], "Alteration": ["amend", "Alteration", 10],
         "Repair": ["amend", "Repair", 8]}
SUBS = {"HVAC": "Mechanical (HVAC)", "Plumbing Permits": "Plumbing", "Fire Protection Systems": "Fire protection", "Elevator Permit": "Elevator"}
# Building code use groups (proposeduse) to plain words.
USE = {"R-1": "Hotel", "R-2": "Apartments", "R-3": "Houses", "R-4": "Assisted living", "B": "Office", "M": "Retail", "A": "Assembly",
       "E": "School", "F": "Factory", "S": "Storage", "H": "High hazard", "I": "Institutional", "U": "Utility"}
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "II", "III", "IV", "USA", "OH", "KY", "HVAC", "MEP", "JV", "CO", "DBA", "N", "S", "E", "W",
         "AV", "ST"}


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
            print(f"Cincinnati request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(where, select="*"):
    rows, offset = [], 0
    while True:
        page = get({"$select": select, "$where": where, "$order": "permitnum", "$limit": 5000, "$offset": offset})
        rows += page
        if len(page) < 5000:
            return rows
        offset += 5000


def clean(v):
    return " ".join(str(v or "").strip().strip('"').split())


def title(v):
    v = clean(v)
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    out = " ".join(w.lower() if re.fullmatch(r"\d+(ST|ND|RD|TH)", w) else w if any(c.isdigit() for c in w)
                   else w.upper() if w.strip(".,").upper() in UPPER - {"AV", "ST", "N", "S", "E", "W"} else cap(w) for w in v.split()) if v.isupper() else v
    return re.sub(r" Av$", " Ave", out)


def use_of(code):
    code = clean(code).upper()
    if re.match(r"1-2-3 ?FM|[123] ?FM", code):  # one, two and three family dwellings
        return "Houses"
    for k in sorted(USE, key=len, reverse=True):
        if code.startswith(k):
            return USE[k]
    return ""


def num(v):
    try:
        return float(clean(v) or 0)
    except ValueError:
        return 0.0


def geocode(addr):
    """(lat, lng) of a Cincinnati street address from the US Census geocoder, for the few permits without a location."""
    url = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?" + urllib.parse.urlencode(
        {"address": f"{addr}, Cincinnati, OH", "benchmark": "Public_AR_Current", "format": "json"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "contract-connect-pull"}), timeout=60) as r:
            m = json.load(r)["result"]["addressMatches"]
        return (m[0]["coordinates"]["y"], m[0]["coordinates"]["x"]) if m else (0, 0)
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError):
        return (0, 0)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("cin") or sys.exit(
        "data/shapes.json has no Cincinnati neighborhoods: run python3 pull_shapes.py cin")
    by_upper = {k.upper(): k for k in shapes}
    rows = query(f"issueddate >= '{since}' AND estprojectcostdec::number >= {MIN_COST} AND permittypemapped = 'Building' "
                 f"AND description IN ({','.join(repr(k) for k in KINDS)})")
    pins = sorted({clean(r.get("pin")) for r in rows if clean(r.get("pin"))})
    early = (today - datetime.timedelta(days=DAYS + 90)).isoformat()
    trades = {}
    for i in range(0, len(pins), 100):
        ids = ",".join("'\"" + p + "\"'" for p in pins[i:i + 100])  # the city stores the parcel number in quotes
        for t in query(f"issueddate >= '{early}' AND permittypemapped IN ({','.join(repr(k) for k in SUBS)}) AND pin IN ({ids})",
                       "pin, permittypemapped, companyname"):
            co = title(t.get("companyname"))
            if co:
                trades.setdefault(clean(t.get("pin")), {}).setdefault(SUBS[t["permittypemapped"]], co)
    out, unplaced = [], 0
    for r in rows:
        lat, lng = num(r.get("latitude")), num(r.get("longitude"))
        if not lat:
            lat, lng = geocode(clean(r.get("originaladdress1")))
        hood = district_of(lng, lat, shapes) if lat else by_upper.get(clean(r.get("neighborhood")).upper(), "")
        if not hood:
            unplaced += 1
            continue
        gc, pin = title(r.get("companyname")), clean(r.get("pin"))
        use = use_of(r.get("proposeduse"))
        res = use in ("Apartments", "Houses", "Assisted living")
        status = clean(r.get("statuscurrentmapped"))
        links = [["Cincinnati permit record", f"Permit {clean(r.get('permitnum'))}: status, inspections and contacts",
                  clean(r.get("link")).replace("http://", "https://")]] if clean(r.get("link")) else []
        if pin:
            links.append(["Hamilton County Auditor", f"Parcel {pin}: owner, mailing address and property records",
                          "https://wedge.hcauditor.org/"])
        out.append({
            "id": clean(r.get("permitnum")), "addr": title(r.get("originaladdress1")), "dist": hood,
            "lat": round(lat, 5), "lng": round(lng, 5), "city": "",
            "date": clean(r.get("issueddate"))[:10], "applied": clean(r.get("applieddate"))[:10], "issued": clean(r.get("issueddate"))[:10],
            "stage": 1 if status == "Permit Finaled" else 0, "status": status or "Permit Issued",
            "res": res, "kind": KINDS[clean(r.get("description"))], "use": use or clean(r.get("proposeduse")), "name": "", "desc": "",
            "cost": round(num(r.get("estprojectcostdec"))), "sqft": int(num(r.get("totalsqft"))), "units": int(num(r.get("units"))),
            "stories": 0, "scope": [],
            "contacts": [["Contractor", gc, "", "Contractor on the permit"]] if gc else [],
            "subs": [[t, co, ""] for t, co in trades.get(pin, {}).items() if co.upper() != gc.upper()],
            "pub": False, "links": links,
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/cincinnati.json")
    (R / "data/cincinnati.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                       separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/cincinnati.json: {len(out)} building permits issued since {since} ({unplaced} not placed in a neighborhood left out); "
          f"{sum(1 for x in out if x['contacts'])} with a contractor, {sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
