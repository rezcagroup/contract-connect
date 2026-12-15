"""Pull City of Las Vegas building permits from the city's open data into data/lasvegas.json.

Run: python3 pull_lasvegas.py [days]     (default 180 days back), then python3 build.py

Sources (ArcGIS feature services on services1.arcgis.com, public, no key needed):
  OpenData_Building_Permits_  every building permit the City of Las Vegas issues (not unincorporated Clark County,
      which includes the Strip), with the declared valuation, work type, the applicant (usually the contractor's
      company) with address, the parcel owner with mailing address, and the Nevada contractor license numbers
      (NSCB) on the permit. Issued permits only.
  CLV_PARCELS_POLY  each parcel's council ward and outline, by parcel number: the permits carry no location.

Kept: new buildings, multifamily, tenant improvements and over-the-counter building permits with $500,000+
declared valuation. Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

R = Path(__file__).parent
PERMITS = "https://services1.arcgis.com/F1v0ufATbBQScMtY/arcgis/rest/services/OpenData_Building_Permits_/FeatureServer/0"
PARCELS = "https://services1.arcgis.com/F1v0ufATbBQScMtY/arcgis/rest/services/CLV_PARCELS_POLY/FeatureServer/7"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = {"Building": ["new", "New building", 25], "MultiFam": ["new", "New multifamily", 25], "TI": ["amend", "Tenant improvement", 10],
         "OTC": ["amend", "Over-the-counter permit", 10]}
PUBLIC = re.compile(r"\b(CITY OF LAS VEGAS|CLARK COUNTY|STATE OF NEVADA|UNITED STATES|LAS VEGAS VALLEY WATER|REGIONAL TRANSPORTATION|"
                    r"HOUSING AUTHORITY|SCHOOL DISTRICT|UNIVERSITY OF NEVADA|NEVADA SYSTEM OF HIGHER|BOARD OF REGENTS)\b", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PA", "PC", "PE", "PLLC", "II", "III", "IV", "USA", "NV", "DBA", "JV", "HVAC",
         "NW", "NE", "SW", "SE", "N", "S", "E", "W", "CORP", "CO", "C/O", "STE", "AZ", "CA", "UT", "TX", "NY"}


def call(url, **params):
    data = urllib.parse.urlencode(dict(params, f="json")).encode()
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + "/query", data=data), timeout=180) as r:
                out = json.load(r)
            if "error" in out:
                raise RuntimeError(out["error"])
            return out
        except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Las Vegas request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(url, where, fields="*", geometry=False):
    rows, offset = [], 0
    while True:
        page = call(url, where=where, outFields=fields, returnGeometry=str(geometry).lower(), outSR=4326, resultOffset=offset, resultRecordCount=2000)
        rows += [dict(f["attributes"], _geo=f.get("geometry")) for f in page["features"]]
        if not page.get("exceededTransferLimit"):
            return rows
        offset += len(page["features"])


def clean(v):
    return " ".join(str(v or "").replace("&apos;", "'").split())


def title(v):
    v = re.sub(r"\b(L) (L) (C)\b", "LLC", clean(v))  # "KL LB BUY 3 L L C" -> "KL LB BUY 3 LLC"
    if v.upper() in ("", "NONE", "N/A", "NA", "TBD"):
        return ""
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()) if v.isupper() else v


def day(v):
    return datetime.datetime.fromtimestamp(v / 1000, datetime.UTC).date().isoformat() if isinstance(v, (int, float)) and v > 1e11 else ""


def licenses(v):
    """NSCB field "LICENSE # | TYPE 0072237 | A21 0052505 | C-4" -> ["0072237 (A21)", "0052505 (C-4)"]."""
    pairs = re.findall(r"(\d{5,8})\s*\|\s*([A-Z0-9\-]+)", clean(v))
    return [f"{n} ({t})" for n, t in pairs]


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    kinds = ",".join("'" + k + "'" for k in KINDS)
    rows = query(PERMITS, f"ISSDTTM >= DATE '{since}' AND DECLVLTN >= {MIN_COST} AND WORKTYPE IN ({kinds})")
    parcels = sorted({str(r.get("PRCLID") or "") for r in rows if r.get("PRCLID")})
    lots = {}
    for i in range(0, len(parcels), 150):
        ids = ",".join("'" + p.zfill(11) + "'" for p in parcels[i:i + 150])
        for p in query(PARCELS, f"PRCLID IN ({ids})", "PRCLID,WARD", True):
            ring = ((p.get("_geo") or {}).get("rings") or [[]])[0]
            if ring:
                lots[p["PRCLID"].lstrip("0")] = (clean(p.get("WARD")), round(sum(x for x, _ in ring) / len(ring), 5), round(sum(y for _, y in ring) / len(ring), 5))
    out, missing, seen = [], 0, set()
    for r in rows:
        if clean(r.get("APNO")) in seen:  # the city's layer repeats some permits word for word
            continue
        seen.add(clean(r.get("APNO")))
        ward, lng, lat = lots.get(str(r.get("PRCLID") or "").lstrip("0"), ("", 0, 0))
        if not ward.isdigit() or not 1 <= int(ward) <= 6:
            missing += 1
            continue
        owner = title(r.get("NAME"))
        mail = ", ".join(x for x in (title(r.get("ADDR1")), title(r.get("CITY")), " ".join(x for x in (clean(r.get("STATE")), clean(r.get("ZIP"))[:5]) if x)) if x)
        applicant = title(r.get("APPLICANT"))
        lic = licenses(r.get("NSCB"))
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Mailing address: " + mail if mail else "Parcel owner"])
        if applicant and applicant.upper() != owner.upper():
            contacts.append(["Applicant", applicant, "", " · ".join(x for x in (title(clean(r.get("APL_ADDRESS"))), ("NV license " + ", ".join(lic[:3])) if lic else "") if x)])
        addr = title(" ".join(clean(r.get(k)) for k in ("STNO", "PREDIR", "STNAME", "SUFFIX", "POSTDIR") if clean(r.get(k)) and clean(r.get(k)) != "0"))
        scope = [title(x.split("|")[-1]) for x in re.findall(r"\d[A-Z]?_\d+ \| [^|]+?(?= \d[A-Z]?_\d+ \||$)", clean(r.get("MISC_FEES")))][:6]
        out.append({
            "id": clean(r.get("APNO")), "addr": addr, "dist": f"Ward {int(ward)}", "lat": lat, "lng": lng, "city": "",
            "date": day(r.get("ISSDTTM")), "applied": "", "issued": day(r.get("ISSDTTM")),
            "stage": 1 if clean(r.get("BLDGAPPLSTATUS")) == "Closed" else 0, "status": clean(r.get("BLDGAPPLSTATUS")) or "Issued",
            "res": clean(r.get("APTYPE")) == "Res", "kind": KINDS.get(clean(r.get("WORKTYPE")), ["amend", "Building permit", 10]),
            "use": "Residential" if clean(r.get("APTYPE")) == "Res" else "Commercial", "name": "", "desc": "",
            "cost": round(r.get("DECLVLTN") or 0), "sqft": 0, "units": 0, "stories": 0, "scope": scope,
            "contacts": contacts, "subs": [], "pub": bool(PUBLIC.search(owner)),
            "links": [["Clark County Assessor", f"Parcel {r.get('PRCLID')}: owner, mailing address and property records",
                       "https://maps.clarkcountynv.gov/assessor/AssessorParcelDetail/site.aspx"]],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/lasvegas.json")
    (R / "data/lasvegas.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                     separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/lasvegas.json: {len(out)} permits issued since {since} ({missing} not matched to a ward left out); "
          f"{sum(1 for x in out if any(c[0] == 'Owner' for c in x['contacts']))} with an owner, "
          f"{sum(1 for x in out if any(c[0] == 'Applicant' for c in x['contacts']))} with an applicant")


if __name__ == "__main__":
    main()
