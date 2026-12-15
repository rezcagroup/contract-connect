"""Pull Nashville (Metro Nashville-Davidson County) building permit applications, issued permits and trade permits
from Nashville Open Data into data/nashville.json.

Run: python3 pull_nashville.py [days]     (default 180 days back), then python3 build.py

Sources (ArcGIS feature services on services2.arcgis.com, public, no key needed):
  Building Permit Applications  applications in review, not yet issued: the earliest public step.
  Building Permits Issued       the same records once issued.
      Both give the permit type and use, construction cost, purpose (description), parcel, council district,
      location and one contact name. No phone numbers.
  Trade Permits                 electrical, plumbing and gas/mechanical permits, each naming the trade contractor's
                                company; matched to a building permit by parcel.

Kept: new buildings, additions, rehabs, shells and tenant finish-outs with $500,000+ construction cost, entered or
issued in the window. One row per building permit.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import mapped_district

R = Path(__file__).parent
FS = "https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services/"
APPS = FS + "Building_Permit_Applications_Feature_Layer_view/FeatureServer/0"
ISSUED = FS + "Building_Permits_Issued_2/FeatureServer/0"
TRADES = FS + "Trade_Permits_View/FeatureServer/0"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = ("New", "Addition", "Rehab", "Shell", "Tenant Finish Out")
TRADE = {"Electrical": "Electrical", "Plumbing": "Plumbing", "Gas/Mechanical": "Mechanical (HVAC)"}
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "PE", "II", "III", "IV", "USA", "TN", "DBA", "JV", "HVAC", "AC"}


def call(url, **params):
    """One request, retrying with backoff (10s, 20s, 40s...) on network failures and service errors."""
    data = urllib.parse.urlencode(dict(params, f="json")).encode()
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=180) as r:
                out = json.load(r)
            if "error" in out:
                raise RuntimeError(out["error"])
            return out
        except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Nashville Open Data request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(layer, where, fields="*"):
    """Every row matching where, paging by the service's record limit."""
    rows, offset = [], 0
    while True:
        page = call(layer + "/query", where=where, outFields=fields, returnGeometry="false",
                    orderByFields="ObjectId" if layer != TRADES else "Object_Id", resultOffset=offset, resultRecordCount=1000)
        rows += [f["attributes"] for f in page["features"]]
        if not page.get("exceededTransferLimit") and len(page["features"]) < 1000:
            return rows
        offset += len(page["features"])


def num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    """Title-case names stored in all capitals or all lower case ("derek schmidt" -> "Derek Schmidt")."""
    v = clean(v)
    if v.upper().strip(".") in ("", "NONE", "N/A", "NA", "NULL", "TBD", "UNKNOWN", "OWNER", "SELF"):
        return ""
    if not (v.isupper() or v.islower()):
        return v
    return " ".join(w.upper() if w.strip(".,").upper() in UPPER else w.capitalize() for w in v.split())


def day(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.UTC).date().isoformat() if ms else ""


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def first_int(pattern, text):
    m = re.search(pattern, text, re.I)
    return int(m.group(1).replace(",", "")) if m else 0


def main():
    today = datetime.date.today()
    since = today - datetime.timedelta(days=DAYS)
    kinds = " OR ".join(f"Permit_Type_Description LIKE 'Building % - {k}'" for k in KINDS)
    base = f"Const_Cost >= {MIN_COST} AND ({kinds})"
    apps = query(APPS, f"{base} AND Date_Entered >= DATE '{since}'")
    issued = query(ISSUED, f"{base} AND (Date_Issued >= DATE '{since}' OR Date_Entered >= DATE '{since}')")
    permits = {}
    for p in apps + issued:  # an issued record replaces the application with the same number
        permits[clean(p["Permit__"])] = p

    # Trade contractors on the same parcel, from the earliest building permit date on.
    parcels = sorted({clean(p.get("Parcel")) for p in permits.values() if clean(p.get("Parcel"))})
    start = min((day(p.get("Date_Entered")) for p in permits.values() if p.get("Date_Entered")), default=since.isoformat())
    subs = {}
    for part in chunks(parcels, 150):
        ids = ",".join("'" + x + "'" for x in part)
        for t in query(TRADES, f"Parcel IN ({ids}) AND Date_Entered >= DATE '{start}'",
                       "Parcel,Trade,Contact,Date_Entered,Date_Issued,PermitNumber"):
            trade, co = TRADE.get(clean(t.get("Trade"))), title(t.get("Contact"))
            if trade and co:
                subs.setdefault(clean(t["Parcel"]), []).append([trade, co, day(t.get("Date_Entered"))])

    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("nash", {})
    moved = 0
    out = []
    for pid, p in permits.items():
        dist = clean(p.get("Council_Dist"))
        try:
            dist = f"District {int(float(dist))}"
        except ValueError:
            continue
        label, dist = dist, mapped_district(num(p.get("Lon")), num(p.get("Lat")), shapes, dist)
        moved += dist != label
        purpose = clean(p.get("Purpose"))
        typ = clean(p.get("Permit_Type_Description"))
        entered, iss = day(p.get("Date_Entered")), day(p.get("Date_Issued"))
        parcel = clean(p.get("Parcel"))
        out.append({
            "id": pid, "addr": title(p.get("Address")), "dist": dist, "zip": clean(p.get("ZIP"))[:5],
            "lat": round(num(p.get("Lat")), 5), "lng": round(num(p.get("Lon")), 5), "parcel": parcel,
            "date": iss or entered, "entered": entered, "issued": iss,
            "cls": "Residential" if "Residential" in typ else "Commercial", "work": typ.split(" - ")[-1],
            "use": clean(p.get("Permit_Subtype_Description")), "lot": title(p.get("Subdivision_Lot")),
            "desc": purpose[:1200], "cost": round(num(p.get("Const_Cost"))), "contact": title(p.get("Contact")),
            "sqft": first_int(r"([\d,]{3,9})\s*(?:sq\.?\s*f(?:ee)?t|s\.?f\.?\b|sqft|square f)", purpose),
            "units": first_int(r"\b(\d{1,4})\s*(?:-\s*)?(?:new\s+)?(?:dwelling\s+|residential\s+|apartment\s+|multi-?family\s+)?units?\b", purpose),
            "stories": first_int(r"\b(\d{1,2})[\s-]*stor(?:y|ies)\b", purpose),
            # Trade permits on the parcel filed on or after this building permit, first contractor per trade.
            "subs": list({s[0]: s for s in sorted(subs.get(parcel, []), key=lambda s: s[2], reverse=True) if s[2] >= entered}.values()),
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    print(f"{moved} permits placed in the district their map location falls in, not the one the city labels")
    if not out:
        sys.exit("No rows came back; keeping the existing data/nashville.json")
    (R / "data/nashville.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since.isoformat(), "minCost": MIN_COST, "rows": out},
                                                      separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/nashville.json: {len(out)} building permits since {since} ({sum(1 for x in out if not x['issued'])} still in review), "
          f"{sum(1 for x in out if x['contact'])} with a contact, {sum(1 for x in out if x['subs'])} with trade contractors, "
          f"{sum(1 for x in out if x['sqft'])} with floor area from the description")


if __name__ == "__main__":
    main()
