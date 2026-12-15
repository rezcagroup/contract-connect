"""Pull City and County of Denver building permits from Denver Open Data into data/denver.json.

Run: python3 pull_denver.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with Denver's council districts ("den", from pull_shapes.py): each permit is placed by its location.

Sources (ArcGIS feature services on services1.arcgis.com, public, no key needed):
  ODC_DEV_RESIDENTIALCONSTPERMIT_P and ODC_DEV_COMMERCIALCONSTPERMIT_P  every residential and commercial construction
      permit Denver issues, updated daily, with the valuation, class of work, units, the contractor, the neighborhood,
      the parcel (schedule number), final and certificate of occupancy dates, and location. Published once issued.
  ODC_PROP_PARCELS_A  each parcel's owner and the owner's mailing address, by schedule number.

Kept: new buildings, additions, alterations and tenant finishes, repairs, foundations and other structures with
$500,000+ valuation. Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
BASE = "https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/"
LAYERS = {True: BASE + "ODC_DEV_RESIDENTIALCONSTPERMIT_P/FeatureServer/316", False: BASE + "ODC_DEV_COMMERCIALCONSTPERMIT_P/FeatureServer/317"}
PARCELS = BASE + "ODC_PROP_PARCELS_A/FeatureServer/245"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = {"New Building": ["new", "New building", 25], "Phased Construction": ["new", "Phased new construction", 25],
         "Foundation Only/Excavation": ["new", "Foundation and excavation", 20], "Addition": ["reno", "Addition", 12],
         "Alteration/Tenant Finish": ["amend", "Alteration or tenant finish", 10], "Repair/Replace": ["amend", "Repair or replacement", 8],
         "New Non-Building Structure": ["amend", "New structure (not a building)", 8]}
PUBLIC = re.compile(r"\b(CITY AND COUNTY OF DENVER|CITY & COUNTY OF DENVER|SCHOOL DISTRICT|DENVER PUBLIC SCHOOLS|STATE OF COLORADO|"
                    r"UNITED STATES|REGIONAL TRANSPORTATION|HOUSING AUTHORITY|UNIVERSITY OF COLORADO|AURARIA|URBAN DRAINAGE|"
                    r"DENVER HEALTH AND HOSPITAL AUTHORITY|DENVER WATER|BOARD OF WATER COMMISSIONERS)\b", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "II", "III", "IV", "USA", "CO", "DBA", "JV", "N", "S", "E", "W", "NE", "NW", "SE", "SW",
         "HVAC", "LLLP", "PO", "DPR", "KJ", "GC"}


def call(url, data):
    body = urllib.parse.urlencode(dict(data, f="json")).encode()
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + "/query", data=body), timeout=180) as r:
                out = json.load(r)
            if "error" in out:
                raise RuntimeError(out["error"])
            return out
        except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Denver request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(url, where, fields="*", geometry=False):
    rows, offset = [], 0
    while True:
        page = call(url, dict(where=where, outFields=fields, returnGeometry=str(geometry).lower(), outSR=4326,
                              resultOffset=offset, resultRecordCount=2000))
        rows += [dict(f["attributes"], _geo=f.get("geometry")) for f in page["features"]]
        if not page.get("exceededTransferLimit"):
            return rows
        offset += len(page["features"])


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w.lower() if re.fullmatch(r"\d+(ST|ND|RD|TH)", w) else w if any(c.isdigit() for c in w)
                    else w.upper() if w.strip(".,").upper() in UPPER or ("&" in w and len(w) <= 5) else cap(w) for w in v.split()) if v.isupper() else v


def person(v):
    """Assessor names: "FULENWIDER,LLOYD CALVIN IV" -> "Lloyd Calvin Fulenwider IV"; companies stay as they are."""
    v = clean(v)
    if "," in v and not re.search(r"\b(LLC|INC|LP|LLLP|LTD|TRUST|CORP|COMPANY|CO|ASSOCIATION|PARTNERS|HOLDINGS|PROPERTIES)\b", v, re.I):
        last, _, first = v.partition(",")
        suffix = re.search(r"\s+(JR|SR|II|III|IV)$", first)
        first = first[:suffix.start()] if suffix else first
        v = f"{first.strip()} {last.strip()}" + (f" {suffix[1]}" if suffix else "")
    return title(v)


def day(v):
    return datetime.datetime.fromtimestamp(v / 1000, datetime.UTC).date().isoformat() if isinstance(v, (int, float)) and v > 1e11 else ""


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("den") or sys.exit(
        "data/shapes.json has no Denver council districts: run python3 pull_shapes.py den")
    kinds = ",".join("'" + k + "'" for k in KINDS)
    rows = []
    for res, url in LAYERS.items():
        rows += [dict(r, _res=res) for r in query(url, f"DATE_ISSUED >= DATE '{since}' AND VALUATION >= {MIN_COST} AND CLASS IN ({kinds})", geometry=True)]
    scheds = sorted({clean(r.get("SCHEDNUM")) for r in rows if clean(r.get("SCHEDNUM"))})
    owners = {}
    for i in range(0, len(scheds), 100):
        ids = ",".join("'" + s + "'" for s in scheds[i:i + 100])
        for p in query(PARCELS, f"SCHEDNUM IN ({ids})", "SCHEDNUM,OWNER_NAME,OWNER_ADDRESS_LINE1,OWNER_CITY,OWNER_STATE,OWNER_ZIP"):
            mail = ", ".join(x for x in (title(p.get("OWNER_ADDRESS_LINE1")), title(p.get("OWNER_CITY")),
                                         " ".join(x for x in (clean(p.get("OWNER_STATE")), clean(p.get("OWNER_ZIP"))[:5]) if x)) if x)
            owners[p["SCHEDNUM"]] = (clean(p.get("OWNER_NAME")), mail)
    out, unplaced = [], 0
    for r in rows:
        geo = r.get("_geo") or {}
        lat, lng = geo.get("y") or 0, geo.get("x") or 0
        dist = district_of(lng, lat, shapes) if lat else ""
        if not dist:
            unplaced += 1
            continue
        sched = clean(r.get("SCHEDNUM"))
        raw_owner, mail = owners.get(sched, ("", ""))
        owner, gc = person(raw_owner), title(r.get("CONTRACTOR_NAME"))
        if gc.upper() in ("HOME OWNER", "HOMEOWNER", "OWNER"):
            gc = ""
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Mailing address: " + mail if mail else "Owner of record"])
        if gc:
            contacts.append(["Contractor", gc, "", "Contractor on the permit"])
        issued = day(r.get("DATE_ISSUED"))
        done = day(r.get("DATE_CO_ISSUED")) or day(r.get("FINAL_DATE"))
        # The street address from its parts: ADDRESS can carry the unit or a note ("2359 S Madison St SFR", "1550 Wewatta St 2 Bldg").
        addr = " ".join(x for x in (clean(r.get(k)) for k in ("ADDRESS_NUMBER", "ADDRESS_STREETDIR", "ADDRESS_STREETNAME", "ADDRESS_STREETTYPE")) if x) \
            or clean(r.get("ADDRESS"))
        out.append({
            "id": clean(r.get("PERMIT_NUM")), "addr": title(addr.upper()), "dist": dist,
            "lat": round(lat, 5), "lng": round(lng, 5), "city": clean(r.get("NEIGHBORHOOD")),
            "date": issued, "applied": day(r.get("DATE_RECEIVED")), "issued": issued,
            "stage": 1 if done else 0, "status": "Finaled" if done else "Permit issued",
            "res": r["_res"], "kind": KINDS[clean(r.get("CLASS"))], "use": "Residential" if r["_res"] else "Commercial",
            "name": "", "desc": "", "cost": round(r.get("VALUATION") or 0), "sqft": 0,
            "units": int(float(clean(r.get("UNITS")) or 0)), "stories": 0, "scope": [],
            "contacts": contacts, "subs": [], "pub": bool(PUBLIC.search(raw_owner)),
            "links": [["Denver property records", f"Schedule {sched}: owner, mailing address, assessment and sales",
                       "https://www.denvergov.org/property"]] if sched else [],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/denver.json")
    (R / "data/denver.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                   separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/denver.json: {len(out)} permits issued since {since} ({unplaced} not placed in a council district left out); "
          f"{sum(1 for x in out if any(c[0] == 'Owner' for c in x['contacts']))} with an owner, "
          f"{sum(1 for x in out if any(c[0] == 'Contractor' for c in x['contacts']))} with a contractor")


if __name__ == "__main__":
    main()
