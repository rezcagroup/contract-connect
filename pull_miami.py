"""Pull Miami-Dade County building permits from the county's open data into data/miami.json.

Run: python3 pull_miami.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with the county commission districts ("mia", from pull_shapes.py): permits carry no location,
so each one is placed by its parcel's point.

Sources (ArcGIS feature services on services.arcgis.com, public, no key needed):
  Building Permits Issued By Miami-Dade County  every permit the county's building department issues (unincorporated
      Miami-Dade and the work it permits for some cities), with the estimated value, use, square footage, units, floors,
      scope categories, the owner, the architect, and the contractor with license number and phone. Issued permits only.
  Property Point View (PaGISView)  the parcel's location and the owner's mailing address, by folio number.

Kept: building permits issued in the window with $500,000+ estimated value or 5+ units, except roof-only, fence,
demolition and event permits. Permits under one master permit (a building's windows, roof and so on, each repeating
the project's value) are one project: the value is counted once, and the contractors on the other permits are listed
as trade contractors. Rows use the shared Florida format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
PERMITS = "https://services.arcgis.com/8Pc9XBTAsYuxx9Ny/arcgis/rest/services/miamidade_permit_data/FeatureServer/0"
POINTS = "https://services.arcgis.com/8Pc9XBTAsYuxx9Ny/arcgis/rest/services/PaGISView_gdb/FeatureServer/0"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST, MIN_UNITS = 500000, 5
SKIP_TYPES = ("DEMOLISH", "RE-ROOF/REPAIR", "ENT REPLACEMENT", "SHORT TERM EVENT", "ROOF MAINTENANCE")
SKIP_PREFIX = ("FENCE",)
ROOF_ONLY = re.compile(r"^\s*(new\s+)?(re-?)?roof", re.I)
PUBLIC = re.compile(r"\b(MIAMI-DADE COUNTY|MIAMI DADE COUNTY|SCHOOL BOARD|STATE OF FLORIDA|BOARD OF TRUSTEES|UNITED STATES|"
                    r"CITY OF |TOWN OF |VILLAGE OF |HOUSING FINANCE AUTH|PUBLIC HOUSING|FDOT|FLORIDA DEPT)\b", re.I)
UPPER = {"LLC", "LP", "LLLP", "LLP", "INC", "LTD", "PA", "PC", "PE", "II", "III", "IV", "USA", "FL", "DBA", "JV", "HVAC",
         "NW", "NE", "SW", "SE", "N", "S", "E", "W", "TR", "CORP", "CO"}


def call(url, **params):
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
            print(f"Miami-Dade request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(layer, where, fields="*", geometry=False):
    rows, offset = [], 0
    while True:
        page = call(layer + "/query", where=where, outFields=fields, returnGeometry=str(geometry).lower(), outSR=4326,
                    resultOffset=offset, resultRecordCount=2000)
        rows += [dict(f["attributes"], _geo=f.get("geometry")) for f in page["features"]]
        if not page.get("exceededTransferLimit"):
            return rows
        offset += len(page["features"])


def num(v):
    try:
        return float(str(v or 0).replace(",", "").replace("$", "") or 0)
    except ValueError:
        return 0.0


def clean(v):
    return " ".join(str(v or "").replace("\\,", ",").split())


def phone(v):
    """"(954)917-7107", "954 917 7107" -> "(954) 917-7107", the format every city page uses; an extension is kept ("ext. 123").
    Anything that isn't a 10-digit US number is returned as written."""
    v = clean(v)
    m = re.fullmatch(r"\(?(\d{3})\)?[\s.-]*(\d{3})[\s.-]*(\d{4})\s*(?:x|ext\.?|extension)?\s*(\d+)?", v, re.I)
    return f"({m[1]}) {m[2]}-{m[3]}" + (f" ext. {m[4]}" if m[4] else "") if m else v


def title(v):
    v = clean(v)
    if v.upper() in ("", "NOT LISTED", "NONE", "N/A", "NA", "OWNER", "SAME"):
        return ""
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()) if v.isupper() else v


def day(v):
    if isinstance(v, (int, float)) and v > 1e11:
        return datetime.datetime.fromtimestamp(v / 1000, datetime.UTC).date().isoformat()
    return clean(v)[:10]


def kind_of(t, cls):
    if t in ("NEW", "SHELL ONLY"):
        return ["new", "New building" if cls == "C" else "New house", 25 if cls == "C" else 20]
    if t.startswith("ADDITION"):
        return ["reno", "Addition", 15]
    if t == "PROF CERT INSPECTION":
        return ["reno", "Private-provider permit", 12]
    return ["amend", "Alteration" if "ALTER" in t else t.capitalize(), 10]


def trade_of(text):
    t = text.lower()
    return ("Windows & doors" if re.search(r"window|door|glass|storefront|shutter", t) else "Roofing" if "roof" in t
            else "Electrical" if "electric" in t else "Mechanical (HVAC)" if re.search(r"mechanic|a/c|hvac", t)
            else "Plumbing" if "plumb" in t else "Pool" if "pool" in t else "Other work")


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("mia") or sys.exit("data/shapes.json has no Miami-Dade districts: run python3 pull_shapes.py mia")
    rows = query(PERMITS, f"PermitIssuedDate >= DATE '{since}' AND PermitType = 'BLDG'")
    keep = []
    for r in rows:
        t = clean(r.get("ApplicationTypeDescription")).upper()
        desc = clean(r.get("DetailDescriptionComments"))
        if (num(r.get("EstimatedValue")) >= MIN_COST or (r.get("StructureUnits") or 0) >= MIN_UNITS) and t not in SKIP_TYPES and not t.startswith(SKIP_PREFIX) and not ROOF_ONLY.search(desc):
            keep.append(r)
    # Parcel points: location, owner of record and mailing address.
    folios = sorted({clean(r.get("FolioNumber")) for r in keep if clean(r.get("FolioNumber"))})
    pts = {}
    for i in range(0, len(folios), 150):
        ids = ",".join("'" + f + "'" for f in folios[i:i + 150])
        for p in query(POINTS, f"FOLIO IN ({ids})", "FOLIO,TRUE_OWNER1,TRUE_MAILING_ADDR1,TRUE_MAILING_CITY,TRUE_MAILING_STATE,TRUE_MAILING_ZIP_CODE,TRUE_SITE_CITY", True):
            pts[clean(p["FOLIO"])] = p

    groups = {}
    for r in keep:
        m = clean(r.get("MasterPermitNumber")).lstrip("0")
        groups.setdefault(m or "p" + clean(r.get("PermitNumber")), []).append(r)
    out, missing = [], 0
    for grp in groups.values():
        # The project's main permit: the one that reads least like a single trade (windows, roof...), then the largest.
        grp.sort(key=lambda r: (trade_of(clean(r.get("DetailDescriptionComments")) + " " + clean(r.get("CategoryDescription1"))) != "Other work",
                              -num(r.get("EstimatedValue"))))
        r, others = grp[0], grp[1:]
        folio = clean(r.get("FolioNumber"))
        p = pts.get(folio, {})
        g = p.get("_geo") or {}
        lat, lng = g.get("y") or 0, g.get("x") or 0
        dist = district_of(lng, lat, shapes) if lat else ""
        if not dist:
            missing += 1
            continue
        cls = clean(r.get("ResidentialCommercial"))
        owner = title(r.get("OwnerName")) or title(p.get("TRUE_OWNER1"))
        mail = ", ".join(x for x in (title(p.get("TRUE_MAILING_ADDR1")), title(p.get("TRUE_MAILING_CITY")),
                                     " ".join(x for x in (clean(p.get("TRUE_MAILING_STATE")), clean(p.get("TRUE_MAILING_ZIP_CODE"))[:5]) if x)) if x)
        arch = title(r.get("ArchitectName"))
        gc = title(r.get("ContractorName"))
        lic = clean(r.get("ContractorNumber"))
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Mailing address: " + mail if mail else "Owner of record"])
        if arch:
            contacts.append(["Architect", arch, "", "Architect of record on the permit"])
        # A project whose only permit here is for one trade (its windows, its roof): that contractor is a trade
        # contractor, not the GC, and the value on the permit is the whole project's.
        main_trade = trade_of(clean(r.get("DetailDescriptionComments")) + " " + clean(r.get("CategoryDescription1")))
        if gc:
            where = ", ".join(x for x in (title(r.get("ContractorCity")), clean(r.get("ContractorState"))) if x)
            contacts.append(["Contractor" if main_trade == "Other work" else main_trade + " contractor", gc, phone(r.get("ContractorPhone")), " · ".join(x for x in (f"FL license {lic}" if lic else "", where) if x)])
        scope = list(dict.fromkeys(clean(x.get(f"CategoryDescription{i}")).capitalize() for x in grp for i in range(1, 11) if clean(x.get(f"CategoryDescription{i}"))))
        subs = {}
        for x in others:
            co = title(x.get("ContractorName"))
            if co and co != gc:
                subs.setdefault(trade_of(clean(x.get("DetailDescriptionComments")) + " " + clean(x.get("CategoryDescription1"))), [co, phone(x.get("ContractorPhone"))])
        insp = day(r.get("LastApprovedInspDate"))
        co = day(r.get("CoCcDate"))
        stage = 2 if co else 1 if insp else 0
        t = clean(r.get("ApplicationTypeDescription")).upper()
        addr = title(r.get("PropertyAddress"))
        out.append({
            "id": clean(r.get("PermitNumber")), "addr": addr, "dist": dist, "lat": round(lat, 5), "lng": round(lng, 5),
            "city": title(p.get("TRUE_SITE_CITY")) or title(r.get("City")),
            "date": day(r.get("PermitIssuedDate")), "applied": day(r.get("ApplicationDate")), "issued": day(r.get("PermitIssuedDate")),
            "stage": stage, "status": "Certificate issued" if co else "Under inspection" if insp else "Permit issued",
            "res": cls == "R", "kind": kind_of(t, cls) if main_trade == "Other work" else ["amend", main_trade + (" permit on a larger project" if clean(r.get("MasterPermitNumber")).strip("0") else " job"), 8], "use": clean(r.get("ProposedUseDescription")).capitalize(),
            "name": "", "desc": " / ".join(dict.fromkeys(clean(x.get("DetailDescriptionComments")).capitalize() for x in grp if clean(x.get("DetailDescriptionComments"))))[:1200],
            "cost": round(num(r.get("EstimatedValue"))), "sqft": round(num(r.get("SquareFootage"))),
            "units": int(max(x.get("StructureUnits") or 0 for x in grp)), "stories": int(max(x.get("StructureFloors") or 0 for x in grp)), "scope": scope,
            "contacts": contacts, "subs": [[t, c[0], c[1]] for t, c in subs.items()], "pub": bool(PUBLIC.search(owner)),
            "permits": len(grp),
            "master": clean(r.get("MasterPermitNumber")).strip("0") and clean(r.get("MasterPermitNumber")),
            "links": [["Miami-Dade Property Appraiser", f"Folio {folio}: owner, mailing address, building and sales history",
                       f"https://www.miamidade.gov/Apps/PA/propertysearch/#/?folio={urllib.parse.quote(folio)}"]] if folio else [],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/miami.json")
    (R / "data/miami.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                  separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/miami.json: {len(out)} projects ({len(keep)} permits) issued since {since}, {missing} with no location left out; "
          f"{sum(1 for x in out if any(c[2] for c in x['contacts']))} with a contractor phone, "
          f"{sum(1 for x in out if any(c[0] == 'Architect' for c in x['contacts']))} with an architect")


if __name__ == "__main__":
    main()
