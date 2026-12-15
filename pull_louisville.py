"""Pull Louisville Metro (Jefferson County, KY) construction permits from the city's open data into data/louisville.json.

Run: python3 pull_louisville.py [days]     (default 180 days back), then python3 build.py

Source (Louisville Metro ArcGIS on services1.arcgis.com, public, no key needed):
  active_construction_permits  every active construction permit Louisville Metro has issued, updated daily, with the
      project cost, permit type, square footage, zoning, the contractor, the Metro Council district and location.
      Completed permits drop off the list. Electrical, HVAC and fire protection permits at the same address are
      listed as trade contractors. Names no owner. A permit without a district is placed by its location
      (data/shapes.json "lou", from pull_shapes.py).

Kept: new, addition, alteration and foundation permits (commercial and residential) with $250,000+ project cost.
Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
LAYER = "https://services1.arcgis.com/79kfd2K6fskCAkyg/arcgis/rest/services/active_construction_permits/FeatureServer/0"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 250000  # lower than most cities ($500K): few large permits here
KINDS = {"Commercial New": ["new", "New commercial building", 25], "Residential New": ["new", "New house", 15],
         "Commercial Foundation": ["new", "Foundation for a new building", 20], "Commercial Addition": ["reno", "Commercial addition", 12],
         "Residential Addition": ["reno", "Home addition", 12], "Commercial Alteration": ["amend", "Commercial alteration", 10],
         "Residential Alteration": ["amend", "Home alteration", 10]}
SUBS = {"Electrical Commercial": "Electrical", "Electrical Residential": "Electrical", "HVAC Commercial": "Mechanical (HVAC)",
        "HVAC Residential": "Mechanical (HVAC)", "Fire Suppression System": "Fire sprinkler", "Fire Detection": "Fire alarm"}
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "PLLC", "II", "III", "IV", "USA", "KY", "IN", "DBA", "JV", "N", "S", "E", "W", "HVAC",
         "NTS", "CRM", "MCM", "GBBN"}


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
            print(f"Louisville request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(where, fields="*"):
    rows, offset = [], 0
    while True:
        page = call(dict(where=where, outFields=fields, returnGeometry="false", resultOffset=offset, resultRecordCount=2000))
        rows += [f["attributes"] for f in page["features"]]
        if not page.get("exceededTransferLimit") or not page["features"]:
            return rows
        offset += len(page["features"])


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w.lower() if re.fullmatch(r"\d+(ST|ND|RD|TH)", w) else w if any(c.isdigit() for c in w)
                    else w.upper() if w.strip(".,").upper() in UPPER or ("&" in w and len(w) <= 5) else cap(w) for w in v.split()) if v.isupper() else v


def day(v):
    return datetime.datetime.fromtimestamp(v / 1000, datetime.UTC).date().isoformat() if isinstance(v, (int, float)) and v > 1e11 else ""


def quote(values):
    return ",".join("'" + v.replace("'", "''") + "'" for v in values)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    rows = query(f"ISSUE_DATE >= DATE '{since}' AND PROJECT_COSTS >= {MIN_COST} AND PERMIT_TYPE IN ({quote(KINDS)})")
    addrs = sorted({clean(r.get("ADDRESS")) for r in rows if clean(r.get("ADDRESS"))})
    trades = {}
    for i in range(0, len(addrs), 80):
        for t in query(f"PERMIT_TYPE IN ({quote(SUBS)}) AND ADDRESS IN ({quote(addrs[i:i + 80])})", "ADDRESS,PERMIT_TYPE,CONTRACTOR"):
            co = title(t.get("CONTRACTOR"))
            if co:
                trades.setdefault(clean(t.get("ADDRESS")), {}).setdefault(SUBS[t["PERMIT_TYPE"]], co)
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("lou", {})
    out, missing = [], 0
    for r in rows:
        dist = clean(r.get("DISTRICT"))
        dist = f"District {int(dist)}" if dist.isdigit() and 1 <= int(dist) <= 26 else \
            district_of(r["LONGITUDE"], r["LATITUDE"], shapes) if r.get("LATITUDE") and shapes else ""
        if not dist:
            missing += 1
            continue
        gc, addr = title(r.get("CONTRACTOR")), clean(r.get("ADDRESS"))
        typ = clean(r.get("PERMIT_TYPE"))
        res = typ.startswith("Residential")
        city = title(r.get("CITY"))
        out.append({
            "id": clean(r.get("PERMIT_NUMBER")), "addr": title(addr), "dist": dist,
            "lat": round(r.get("LATITUDE") or 0, 5), "lng": round(r.get("LONGITUDE") or 0, 5),
            "city": city if city and city != "Louisville" else "",
            "date": day(r.get("ISSUE_DATE")), "applied": "", "issued": day(r.get("ISSUE_DATE")),
            "stage": 0, "status": clean(r.get("PERMIT_STATUS")) or "Issued",
            "res": res, "kind": KINDS[typ], "use": ("Residential" if res else "Commercial") + (f", zoned {clean(r.get('ZONING'))}" if clean(r.get("ZONING")) else ""),
            "name": "", "desc": "", "cost": round(r.get("PROJECT_COSTS") or 0), "sqft": int(r.get("SQFT") or 0),
            "units": 1 if typ == "Residential New" else 0, "stories": 0, "scope": [],
            "contacts": [["Contractor", gc, "", "Contractor on the permit"]] if gc else [],
            "subs": [[t, co, ""] for t, co in trades.get(addr, {}).items() if co.upper() != gc.upper()],
            "pub": False,
            "links": [["Jefferson County PVA", f"{title(addr)}: owner, mailing address and property records", "https://jeffersonpva.ky.gov/"]],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/louisville.json")
    (R / "data/louisville.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                       separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/louisville.json: {len(out)} active permits issued since {since} ({missing} without a council district left out); "
          f"{sum(1 for x in out if x['contacts'])} with a contractor, {sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
