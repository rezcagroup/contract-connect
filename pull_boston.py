"""Pull City of Boston approved building permits from Analyze Boston into data/boston.json.

Run: python3 pull_boston.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with Boston's neighborhoods ("bos", from pull_shapes.py): each permit is placed by its location.

Sources (CKAN datastore on data.boston.gov, public, no key needed):
  approved-building-permits  every building permit Inspectional Services approves, with the declared valuation,
      work type, description, square footage, the applicant (often the contractor or the person who filed), the
      parcel and the location. Approved permits only. Electrical, plumbing and fire alarm permits at the same parcel
      are listed as trade contractors.
  property-assessment (FY2026)  the owner and mailing address for each parcel.

Kept: building permits with $500,000+ declared valuation, except roof, solar and low-voltage work.
Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
API = "https://data.boston.gov/api/3/action/"
ASSESS = "ee73430d-96c0-423e-ad21-c4cfb54c8961"  # FY2026 property assessment data
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = {"ERECT": ["new", "New building", 25], "ADDITION": ["reno", "Addition", 15], "INTREN": ["amend", "Interior renovation", 10],
         "INTEXT": ["reno", "Interior and exterior renovation", 12], "EXTREN": ["amend", "Exterior renovation", 10],
         "CHGOCC": ["reno", "Change of occupancy", 12], "FSTTRK": ["amend", "Fast-track permit", 10], "COB": ["amend", "Building permit", 10],
         "OTHER": ["amend", "Building permit", 10]}
TRADES = {"ELECTRICAL": "Electrical", "PLUMBING": "Plumbing", "FA": "Fire alarm", "GAS": "Plumbing"}
PUBLIC = re.compile(r"\b(CITY OF BOSTON|BOSTON HOUSING AUTH|BOSTON PUBLIC SCHOOLS|COMMONWEALTH OF MASS|MASSACHUSETTS BAY TRANS|MBTA|"
                    r"MASSPORT|MASSACHUSETTS PORT|UNITED STATES|BOSTON REDEVELOPMENT|BOSTON PLANNING|BPDA|UNIV OF MASS)\b", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PA", "PC", "PE", "II", "III", "IV", "USA", "MA", "DBA", "JV", "HVAC", "TR", "TRST",
         "NW", "NE", "SW", "SE", "N", "S", "E", "W", "CORP", "CO", "C/O", "STE", "NY", "NH", "RI", "CT", "FL"}


def get(action, **params):
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(API + action + "?" + urllib.parse.urlencode(params), timeout=300) as r:
                return json.load(r)["result"]
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Analyze Boston request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def num(v):
    try:
        return float(re.sub(r"[^\d.]", "", str(v or "")) or 0)
    except ValueError:
        return 0.0


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    if v.upper() in ("", "NONE", "N/A", "NA", "TBD"):
        return ""
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()) if v.isupper() else v


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    pkg = get("package_show", id="approved-building-permits")
    rid = [x for x in pkg["resources"] if x.get("datastore_active")][0]["id"]
    rows = get("datastore_search_sql", sql=f'''SELECT * FROM "{rid}" WHERE issued_date >= '{since}' ''')["records"]
    for r in rows:
        r["_value"] = num(r.get("declared_valuation"))
    builds = [r for r in rows if clean(r.get("worktype")) in KINDS and r["_value"] >= MIN_COST]
    pids = sorted({str(r.get("parcel_id") or "").zfill(10) for r in builds if r.get("parcel_id")})
    owners = {}
    for i in range(0, len(pids), 200):
        for a in get("datastore_search", resource_id=ASSESS, limit=1000, filters=json.dumps({"PID": pids[i:i + 200]}))["records"]:
            owners.setdefault(a["PID"], a)
    trades = {}
    for r in sorted(rows, key=lambda r: r.get("issued_date") or ""):
        t = TRADES.get(clean(r.get("worktype")))
        if t and clean(r.get("applicant")):
            trades.setdefault(str(r.get("parcel_id") or ""), {}).setdefault(t, [t, title(r.get("applicant")), ""])
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("bos") or sys.exit("data/shapes.json has no Boston neighborhoods: run python3 pull_shapes.py bos")

    out = []
    for r in builds:
        lat, lng = num(r.get("y_latitude")), -num(r.get("x_longitude"))
        hood = district_of(lng, lat, shapes) if lat else ""
        if not hood:
            continue
        pid = str(r.get("parcel_id") or "").zfill(10)
        a = owners.get(pid, {})
        owner = title(a.get("OWNER"))
        mail = ", ".join(x for x in (title(a.get("MAIL_STREET_ADDRESS")), title(a.get("MAIL_CITY")),
                                     " ".join(x for x in (clean(a.get("MAIL_STATE")), clean(a.get("MAIL_ZIP_CODE"))[:5]) if x)) if x)
        applicant = title(r.get("applicant"))
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Mailing address: " + mail if mail else "Owner of record"])
        if applicant and applicant.upper() != owner.upper():
            contacts.append(["Applicant", applicant, "", "Filed the permit (often the contractor)"])
        desc = clean(r.get("comments")) or clean(r.get("description"))
        out.append({
            "id": clean(r.get("permitnumber")), "addr": title(r.get("address")), "dist": hood, "lat": round(lat, 5), "lng": round(lng, 5),
            "city": "", "date": (r.get("issued_date") or "")[:10], "applied": "", "issued": (r.get("issued_date") or "")[:10],
            "stage": 1 if clean(r.get("status")).lower() == "closed" else 0, "status": clean(r.get("status")) or "Open",
            "res": bool(re.search(r"1-2FAM|1-4FAM|1Unit|2unit|3unit", clean(r.get("occupancytype")), re.I)),
            "kind": KINDS[clean(r.get("worktype"))], "use": clean(r.get("occupancytype")), "name": "",
            "desc": desc[:1200], "cost": round(r["_value"]), "sqft": round(num(r.get("sq_feet"))), "units": 0, "stories": 0,
            "scope": [clean(r.get("permittypedescr"))] if clean(r.get("permittypedescr")) else [],
            "contacts": contacts, "subs": list(trades.get(str(r.get("parcel_id") or ""), {}).values()),
            "pub": bool(PUBLIC.search(owner)),
            "links": [["Boston property assessment", f"Parcel {pid}: owner, mailing address, building and value",
                       f"https://www.cityofboston.gov/assessing/search/?pid={pid}"]],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/boston.json")
    (R / "data/boston.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                   separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/boston.json: {len(out)} permits approved since {since}; "
          f"{sum(1 for x in out if any(c[0] == 'Owner' for c in x['contacts']))} with an owner, "
          f"{sum(1 for x in out if any(c[0] == 'Applicant' for c in x['contacts']))} with an applicant, {sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
