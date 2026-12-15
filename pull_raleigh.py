"""Pull City of Raleigh building permits from Raleigh's open data into data/raleigh.json.

Run: python3 pull_raleigh.py     then python3 build.py
Needs data/shapes.json with Raleigh's planning areas ("ral", from pull_shapes.py): permits don't name one, so each is
placed by its location.

Source (ArcGIS feature service on services.arcgis.com, public, no key needed):
  Building Permits Issued Past 180 Days  every building permit Raleigh issued in the last 180 days (the service keeps
      that window itself), with the estimated cost, square footage, stories, housing units, project name, description,
      the parcel owner with mailing address, and the contractor with phone, email and state license number.
      Issued permits only.

Kept: building permits with $500,000+ estimated cost or 5+ new homes. Rows use the shared format read by
src/fl_script.js (the page Miami-Dade and Orlando use).
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
LAYER = "https://services.arcgis.com/v400IkDOw1ad7Yad/arcgis/rest/services/Building_Permits_Issued_Past_180_Days/FeatureServer/0"
MIN_COST, MIN_UNITS = 500000, 5
PUBLIC = re.compile(r"\b(CITY OF RALEIGH|WAKE COUNTY|STATE OF NORTH CAROLINA|NORTH CAROLINA STATE|NC STATE UNIV|UNIVERSITY OF NORTH CAROLINA|"
                    r"BOARD OF EDUCATION|WAKE COUNTY PUBLIC SCHOOL|HOUSING AUTHORITY|UNITED STATES|RALEIGH DURHAM AIRPORT)\b", re.I)
UPPER = {"LLC", "LP", "LLLP", "LLP", "INC", "LTD", "PA", "PC", "PE", "PLLC", "II", "III", "IV", "USA", "NC", "DBA", "JV", "HVAC",
         "NW", "NE", "SW", "SE", "N", "S", "E", "W", "TR", "CORP", "CO", "PO"}


def call(**params):
    data = urllib.parse.urlencode(dict(params, f="json")).encode()
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(urllib.request.Request(LAYER + "/query", data=data), timeout=180) as r:
                out = json.load(r)
            if "error" in out:
                raise RuntimeError(out["error"])
            return out
        except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Raleigh request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    if v.upper() in ("", "NONE", "N/A", "NA", "OWNER", "SAME", "TBD"):
        return ""
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()) if v.isupper() else v


def day(v):
    return datetime.datetime.fromtimestamp(v / 1000, datetime.UTC).date().isoformat() if isinstance(v, (int, float)) and v > 1e11 else ""


def phone(v):
    d = "".join(c for c in str(v or "") if c.isdigit())[-10:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 and d[0] not in "01" else ""


def kind_of(work, res):
    w = work.lower()
    if "townhouse" in w:
        return ["new", "New townhouses", 22]
    if w.startswith("new residential"):
        return ["new", "New house", 20]
    if w.startswith("new building"):
        return ["new", "New building", 25]
    if "shell" in w:
        return ["new", "New shell building", 22]
    if "addition" in w:
        return ["reno", "Addition", 15]
    if "interior completion" in w:
        return ["amend", "Interior completion", 12]
    if "change of use" in w:
        return ["amend", "Change of use", 10]
    return ["amend", "Alteration", 10]


def main():
    today = datetime.date.today()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("ral") or sys.exit("data/shapes.json has no Raleigh areas: run python3 pull_shapes.py ral")
    rows, offset = [], 0
    while True:
        page = call(where=f"permittypemapped = 'Building' AND (estprojectcost >= {MIN_COST} OR housingunitstotal - housingunitsexist >= {MIN_UNITS})",
                    outFields="*", returnGeometry="true", outSR=4326, resultOffset=offset, resultRecordCount=2000)
        rows += [dict(f["attributes"], _geo=f.get("geometry") or {}) for f in page["features"]]
        if not page.get("exceededTransferLimit"):
            break
        offset += len(page["features"])
    out = []
    for r in rows:
        g = r["_geo"]
        lat, lng = g.get("y") or 0, g.get("x") or 0
        area = district_of(lng, lat, shapes) if lat else ""
        if not area:
            continue
        status = clean(r.get("statuscurrent"))
        if re.search(r"void|withdrawn|cancel|expired|revoked", status, re.I) or r.get("voiddate"):
            continue
        res = clean(r.get("permitclassmapped")) == "Residential"
        owner = title(r.get("parcelownername"))
        mail = ", ".join(x for x in (title(r.get("parcelowneraddress1")), title(r.get("parcelowneraddress2"))) if x)
        mail = re.sub(r"\b([A-Z][a-z])\s+(\d{5})", lambda m: m.group(1).upper() + " " + m.group(2), mail)  # "Atlanta Ga 30326" -> "GA"
        gc = title(r.get("contractorcompanyname")) or title(r.get("contractordba"))
        email = clean(r.get("contractoremail")).lower()
        lic = clean(r.get("statelicnum")) or clean(r.get("contractorlicnum"))
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Mailing address: " + mail if mail else "Parcel owner"])
        if gc:
            contacts.append(["Contractor", gc, phone(r.get("contractorphone")),
                             " · ".join(x for x in (email, f"NC license {lic}" if lic else "", title(r.get("contractorcity"))) if x)])
        done = day(r.get("coissueddate")) or day(r.get("cocissueddate"))
        units = max(0, int(r.get("housingunitstotal") or 0) - int(r.get("housingunitsexist") or 0))
        pin = clean(r.get("pin"))
        desc = clean(r.get("proposedworkdescription")) or clean(r.get("description"))
        out.append({
            "id": clean(r.get("permitnum")), "addr": title(r.get("originaladdress1")), "dist": area,
            "lat": round(lat, 5), "lng": round(lng, 5), "city": "",
            "date": day(r.get("issueddate")), "applied": day(r.get("applieddate")), "issued": day(r.get("issueddate")),
            "stage": 1 if done else 0, "status": "Certificate of occupancy issued" if done else status or "Issued",
            "res": res, "kind": kind_of(clean(r.get("workclass")), res),
            "use": (clean(r.get("proposeduse")) or clean(r.get("landusenewuse")) or clean(r.get("censuslanduse"))).capitalize(),
            "name": title(re.sub(r"^\s*[A-Z]{2,5}\s*-\s*", "", clean(r.get("projectname")))), "desc": desc[:1200],
            "cost": round(r.get("estprojectcost") or 0), "sqft": int(r.get("totalsqft") or 0), "units": units,
            "stories": int(r.get("numberstories") or 0), "scope": [x for x in (clean(r.get("const_type")) and "Construction type " + clean(r.get("const_type")),
                                                                                clean(r.get("occupancyclass")) and "Occupancy " + clean(r.get("occupancyclass"))) if x],
            "contacts": contacts, "subs": [], "pub": bool(PUBLIC.search(owner)) or bool(r.get("govtownedprop")),
            "links": [["Wake County real estate", f"Search PIN {pin} for the owner, mailing address, building and sales history",
                       "https://services.wake.gov/realestate/"]] if pin else [],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    since = min((x["date"] for x in out), default=today.isoformat())
    if not out:
        sys.exit("No rows came back; keeping the existing data/raleigh.json")
    (R / "data/raleigh.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                    separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/raleigh.json: {len(out)} permits issued since {since}; "
          f"{sum(1 for x in out if any(c[2] for c in x['contacts']))} with a contractor phone, "
          f"{sum(1 for x in out if any('@' in c[3] for c in x['contacts']))} with an email, {sum(1 for x in out if x['contacts'] and x['contacts'][0][0] == 'Owner')} with an owner")


if __name__ == "__main__":
    main()
