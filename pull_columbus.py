"""Pull City of Columbus, Ohio building permits from the city's open data into data/columbus.json.

Run: python3 pull_columbus.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with Columbus's council districts ("cbus", from pull_shapes.py): each permit is placed by its location.

Source (City of Columbus ArcGIS on services1.arcgis.com, public, no key needed):
  Building_Permits  every building permit the city issues, updated daily, with the total value, type (1-3 family,
      multifamily, commercial), category, square footage, units, the applicant (company and person), the parcel,
      the location and a link to the permit on the city's permit portal. Electrical, mechanical, plumbing and fire
      protection permits at the same parcel name their applicants, listed as trade contractors. Published once issued.

Kept: structural permits (new structures, additions, alterations, foundations, damage repair) with $500,000+ value;
roof, siding and window permits left out. Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
LAYER = "https://services1.arcgis.com/9yy6msODkIBzkUXU/arcgis/rest/services/Building_Permits/FeatureServer/0"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = {"New Structure": ["new", "New building", 25], "Foundation": ["new", "Foundation for a new building", 20],
         "Addition": ["reno", "Addition", 12], "Alteration": ["amend", "Alteration", 10], "Damage": ["amend", "Damage repair", 8]}
SUBS = {"Electrical": "Electrical", "Mechanical": "Mechanical (HVAC)", "Plumbing": "Plumbing", "Fire Alarm": "Fire alarm",
        "Fire Suppression": "Fire sprinkler"}
TYPE = {"1,2,3 Family": "Houses (1 to 3 family)", "Multi Family": "Apartments", "Commercial": "Commercial"}
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "II", "III", "IV", "USA", "OH", "DBA", "JV", "N", "S", "E", "W", "HVAC", "OHM", "MKSK"}


def call(params):
    body = urllib.parse.urlencode(dict(params, f="json")).encode()
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(urllib.request.Request(LAYER + "/query", data=body), timeout=180) as r:
                out = json.load(r)
            if "error" in out:
                raise RuntimeError(out["error"])
            return out
        except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Columbus request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(where, fields="*", geometry=False):
    rows, offset = [], 0
    while True:
        page = call(dict(where=where, outFields=fields, returnGeometry=str(geometry).lower(), outSR=4326, orderByFields="OBJECTID",
                         resultOffset=offset, resultRecordCount=2000))
        rows += [dict(f["attributes"], _geo=f.get("geometry")) for f in page["features"]]
        if not page.get("exceededTransferLimit") or not page["features"]:
            return rows
        offset += len(page["features"])


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w.lower() if re.fullmatch(r"\d+(ST|ND|RD|TH)", w) else w if any(c.isdigit() for c in w)
                    else w.upper() if w.strip(".,").upper() in UPPER or ("&" in w and len(w) <= 5) else cap(w) for w in v.split()) \
        if v.isupper() or v.islower() else v


def day(v):
    return datetime.datetime.fromtimestamp(v / 1000, datetime.UTC).date().isoformat() if isinstance(v, (int, float)) and v > 1e11 else ""


def quote(values):
    return ",".join("'" + v.replace("'", "''") + "'" for v in values)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("cbus") or sys.exit(
        "data/shapes.json has no Columbus council districts: run python3 pull_shapes.py cbus")
    rows = query(f"ISSUED_DT >= DATE '{since}' AND G3_VALUE_TTL >= {MIN_COST} AND B1_PER_SUB_TYPE = 'Structural' "
                 f"AND B1_PER_CATEGORY IN ({quote(KINDS)})", geometry=True)
    rows = list({clean(r.get("B1_ALT_ID")): r for r in reversed(rows)}.values())[::-1]  # one record per permit
    parcels = sorted({clean(r.get("B1_PARCEL_NBR")) for r in rows if clean(r.get("B1_PARCEL_NBR"))})
    early = (today - datetime.timedelta(days=DAYS + 90)).isoformat()
    trades = {}
    for i in range(0, len(parcels), 100):
        for t in query(f"ISSUED_DT >= DATE '{early}' AND B1_PER_CATEGORY IN ({quote(SUBS)}) AND B1_PARCEL_NBR IN ({quote(parcels[i:i + 100])})",
                       "B1_PARCEL_NBR,B1_PER_CATEGORY,APPLICANT_BUS_NAME"):
            co = title(t.get("APPLICANT_BUS_NAME"))
            if co:
                trades.setdefault(clean(t.get("B1_PARCEL_NBR")), {}).setdefault(SUBS[t["B1_PER_CATEGORY"]], co)
    out, unplaced = [], 0
    for r in rows:
        geo = r.get("_geo") or {}
        lat, lng = geo.get("y") or 0, geo.get("x") or 0
        dist = district_of(lng, lat, shapes) if lat else ""
        if not dist:
            unplaced += 1
            continue
        co, person = title(r.get("APPLICANT_BUS_NAME")), title(r.get("APPLICANT_FULL_NAME"))
        contacts = []
        if co or person:
            contacts.append(["Applicant", co or person, "", (person + " filed the permit") if co and person else "Filed the permit"])
        parcel = clean(r.get("B1_PARCEL_NBR"))
        typ = clean(r.get("B1_PER_TYPE"))
        res = typ in ("1,2,3 Family", "Multi Family")
        status = clean(r.get("PERMIT_STATUS"))
        kind = KINDS[clean(r.get("B1_PER_CATEGORY"))]
        if kind[0] == "new" and typ == "1,2,3 Family":
            kind = ["new", "New house", 15]
        links = []
        if clean(r.get("ACA_URL")):
            links.append(["Columbus permit record", f"Permit {clean(r.get('B1_ALT_ID'))}: status, inspections and contacts", clean(r.get("ACA_URL"))])
        if parcel:
            links.append(["Franklin County Auditor", f"Parcel {parcel}: owner, mailing address and property records",
                          "https://property.franklincountyauditor.com/"])
        out.append({
            "id": clean(r.get("B1_ALT_ID")), "addr": title(r.get("SITE_ADDRESS")), "dist": dist, "lat": round(lat, 5), "lng": round(lng, 5),
            "city": "", "date": day(r.get("ISSUED_DT")), "applied": "", "issued": day(r.get("ISSUED_DT")),
            "stage": 1 if "Final" in status else 0, "status": status or "Permit Issued",
            "res": res, "kind": kind, "use": TYPE.get(typ, typ), "name": "", "desc": clean(r.get("VALUE_DESC")),
            "cost": round(r.get("G3_VALUE_TTL") or 0), "sqft": int(r.get("SQFT") or 0), "units": int(r.get("UNITS") or 0),
            "stories": 0, "scope": [], "contacts": contacts,
            "subs": [[t, c, ""] for t, c in trades.get(parcel, {}).items() if c.upper() != co.upper()],
            "pub": False, "links": links,
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/columbus.json")
    (R / "data/columbus.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                     separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/columbus.json: {len(out)} building permits issued since {since} ({unplaced} not placed in a council district left out); "
          f"{sum(1 for x in out if x['contacts'])} with an applicant, {sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
