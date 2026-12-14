"""Pull City of Minneapolis building permits from the city's open data into data/minneapolis.json.

Run: python3 pull_minneapolis.py [days]     (default 180 days back), then python3 build.py

Source (City of Minneapolis ArcGIS on services.arcgis.com, public, no key needed):
  CCS_Permits  every permit Community Planning and Economic Development issues, updated daily, with the value, work
      type, occupancy, new dwelling units, the applicant (usually the contractor) with address, the property owner,
      the ward, neighborhood and location, and the plan reviewer's notes, which often name the architect or engineer.
      Mechanical and plumbing permits at the same parcel name the trade contractors. Published once issued.

Kept: commercial and residential building permits (new, addition, remodel) with $500,000+ value; roof and wind
repair permits left out. Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
LAYER = "https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/CCS_Permits/FeatureServer/0"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = {"New": ["new", "New building", 25], "Addition": ["reno", "Addition", 12], "Remodel": ["amend", "Remodel", 10]}
USE = {"SFD": "House", "MFD": "Multifamily", "Comm": "Commercial", "TFD": "Townhouses", "2FD": "Duplex", "3FD": "Triplex", "3to4": "3 to 4 units", "TH": "Townhouses", "Mixed": "Mixed use"}
SUBS = {"Mechanical": "Mechanical (HVAC)", "Plumbing": "Plumbing"}
PUBLIC = re.compile(r"\b(CITY OF MINNEAPOLIS|MINNEAPOLIS PUBLIC|SPECIAL SCHOOL DIST|HENNEPIN COUNTY|STATE OF MINNESOTA|UNITED STATES|"
                    r"PUBLIC HOUSING AUTHORITY|MPLS PUBLIC HOUSING|PARK AND RECREATION|PARK & RECREATION|METROPOLITAN COUNCIL|"
                    r"MPLS PUBLIC|MINNEAPOLIS PUBLIC WORKS|REGENTS OF THE UNIV|UNIVERSITY OF MINNESOTA|MINNEAPOLIS COMMUNITY DEVELOPMENT)\b", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "PLLC", "II", "III", "IV", "USA", "MN", "DBA", "JV", "N", "S", "E", "W", "NE", "NW", "SE",
         "SW", "HVAC", "BKMC", "MSP", "RSP", "HGA", "BKV", "UMN"}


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
            print(f"Minneapolis request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(where, fields="*"):
    rows, offset = [], 0
    while True:
        page = call(dict(where=where, outFields=fields, returnGeometry="false", orderByFields="OBJECTID", resultOffset=offset, resultRecordCount=2000))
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


def notes(text):
    """The reviewer's notes: the work itself, and the architect or engineer of record ("architect: 59613 - Santema, Jolene Lorraine")."""
    text = clean(text)
    pros = []
    for role, name in re.findall(r"\b(architect|engineer)\s*:\s*\d*\s*-?\s*([A-Za-z'.\- ]+,\s*[A-Za-z'.\- ]+?)(?=\s{2,}|\s+\w+\s*:|$)", str(text or ""), re.I):
        last, _, first = name.partition(",")
        pros.append([role.capitalize(), title(f"{first.strip()} {last.strip()}".upper()), "", f"{role.capitalize()} of record named in the permit notes"])
    # The notes run on into "label: value" fields; the work is what comes before the first one.
    desc = re.split(r"\s+(?:const(?:ruction)? type|occupancy|certificate of occupancy(?: required)?|special inspections(?: required)?|"
                    r"sprinklered|occupant load|architect|engineer)\s*:|\s+20\d\d (?:MSBC|MCCEB|MRC|IBC|MSRC)\b", text, maxsplit=1, flags=re.I)[0].strip(" -,;")
    if sum(c.isupper() for c in desc) > 0.6 * max(1, sum(c.isalpha() for c in desc)):
        desc = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), desc.lower())
    desc = desc[:1].upper() + desc[1:]
    return (desc if len(desc) <= 320 else desc[:317].rsplit(" ", 1)[0] + "..."), pros


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("mpls", {})
    rows = query(f"issueDate >= DATE '{since}' AND permit_Value >= {MIN_COST} AND permitType IN ('Commercial','Res') "
                 f"AND workType IN ({quote(KINDS)})")
    rows = list({clean(r.get("permitNumber")): r for r in reversed(rows)}.values())[::-1]  # one record per permit
    apns = sorted({clean(r.get("APN")) for r in rows if clean(r.get("APN"))})
    early = (today - datetime.timedelta(days=DAYS + 90)).isoformat()
    trades = {}
    for i in range(0, len(apns), 100):
        for t in query(f"issueDate >= DATE '{early}' AND permitType IN ({quote(SUBS)}) AND APN IN ({quote(apns[i:i + 100])})",
                       "APN,permitType,applicantName"):
            co = title(t.get("applicantName"))
            if co:
                trades.setdefault(clean(t.get("APN")), {}).setdefault(SUBS[t["permitType"]], co)
    out, unplaced = [], 0
    for r in rows:
        ward = clean(r.get("Wards"))
        lat, lng = r.get("Latitude") or 0, r.get("Longitude") or 0
        dist = f"Ward {int(ward)}" if ward.isdigit() and 1 <= int(ward) <= 13 else district_of(lng, lat, shapes) if lat and shapes else ""
        if not dist:
            unplaced += 1
            continue
        owner, gc = title(r.get("fullName")), title(r.get("applicantName"))
        desc, pros = notes(r.get("comments"))
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Property owner on the permit"])
        if gc:
            where = ", ".join(x for x in (clean(r.get("applicantAddress1")), clean(r.get("applicantCity"))) if x)
            # The applicant is usually the contractor, sometimes the architect or engineer who filed for the owner.
            role = "Architect" if re.search(r"architect|design|engineer|studio|\bAIA\b", gc, re.I) else "Contractor"
            contacts.append([role, gc, "", "Applicant on the permit" + (f" · {where}" if where else "")])
        contacts += pros[:2]
        res = clean(r.get("permitType")) == "Res"
        kind = KINDS[clean(r.get("workType"))]
        if kind[0] == "new" and res:
            kind = ["new", "New house", 15]
        status = clean(r.get("status"))
        apn = clean(r.get("APN"))
        out.append({
            "id": clean(r.get("permitNumber")), "addr": title(r.get("Display")), "dist": dist, "lat": round(lat, 5), "lng": round(lng, 5),
            "city": title(r.get("Neighborhoods_Desc")), "date": day(r.get("issueDate")), "applied": "", "issued": day(r.get("issueDate")),
            "stage": 1 if status == "Closed" or day(r.get("completeDate")) else 0, "status": status or "Issued",
            "res": res, "kind": kind, "use": USE.get(clean(r.get("occupancyType")), clean(r.get("occupancyType"))) or ("Residential" if res else "Commercial"), "name": "", "desc": desc,
            "cost": round(r.get("permit_Value") or 0), "sqft": 0, "units": int(float(clean(r.get("dwellingUnitsNew")) or 0)), "stories": 0,
            "scope": [], "contacts": contacts,
            "subs": [[t, c, ""] for t, c in trades.get(apn, {}).items() if c.upper() != gc.upper()],
            "pub": bool(PUBLIC.search(owner)),
            "links": [["Hennepin County property search", f"Parcel {apn}: owner, mailing address and taxes",
                       "https://www16.co.hennepin.mn.us/pins/"]] if apn else [],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    (R / "data/minneapolis.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                        separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/minneapolis.json: {len(out)} building permits issued since {since} ({unplaced} not placed in a ward left out); "
          f"{sum(1 for x in out if any(c[0] == 'Owner' for c in x['contacts']))} with an owner, "
          f"{sum(1 for x in out if any(c[0] == 'Contractor' for c in x['contacts']))} with a contractor as applicant, "
          f"{sum(1 for x in out if any(c[0] in ('Architect', 'Engineer') for c in x['contacts']))} with an architect or engineer, "
          f"{sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
