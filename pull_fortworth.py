"""Pull City of Fort Worth building permit applications from the city's open data into data/fortworth.json.

Run: python3 pull_fortworth.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with Fort Worth's council districts ("ftw", from pull_shapes.py): each permit is placed by its location
(the US Census geocoder places those the city publishes without one).

Source (City of Fort Worth ArcGIS, public, no key needed):
  CIVIC/Permits MapServer layer 0  "CFW Development Permits": every permit application from the day it is filed,
      updated daily, through plan review to issue and final, with the job value, type, use, units, square footage,
      project name and description, the property owner, and a geocoded location. Names no contractor.

Kept: residential and commercial building permits (new, addition, remodel) with $500,000+ job value; void and
withdrawn applications left out. Permits with no address yet or no location are listed under "Not yet mapped".
A multi-building project filed under one project name is one row (a building filed twice, before and after it got
an address, counts once).
Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
LAYER = "https://mapit.fortworthtexas.gov/ags/rest/services/CIVIC/Permits/MapServer/0"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
UNMAPPED = "Not yet mapped"  # the area for permits with no address yet or no location
STAGE = {"Pending": 0, "Incomplete Submittal": 0, "Plan Review": 0, "Awaiting Client Reply": 0, "Approved": 1, "Issued": 2, "Finaled": 3}
PUBLIC = re.compile(r"\b(CITY OF FORT WORTH|FORT WORTH CITY|TARRANT COUNTY|STATE OF TEXAS|UNITED STATES|INDEPENDENT SCHOOL|ISD\b|"
                    r"HOUSING AUTHORITY|FORT WORTH HOUSING|TARRANT REGIONAL|TRINITY METRO|TARRANT COUNTY COLLEGE|"
                    r"UNIVERSITY OF NORTH TEXAS|TEXAS A ?& ?M)\b", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "II", "III", "IV", "USA", "TX", "DBA", "JV", "N", "S", "E", "W", "NE", "NW", "SE", "SW",
         "HVAC", "ISD", "QT", "CVS", "HEB", "DFW", "FW"}


def call(params):
    url = LAYER + "/query?" + urllib.parse.urlencode(dict(params, f="json"))
    for attempt in range(1, 7):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "contract-connect-pull"})
            with urllib.request.urlopen(req, timeout=180) as r:
                out = json.load(r)
            if "error" in out:
                raise RuntimeError(out["error"])
            return out
        except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Fort Worth request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(where):
    rows, offset = [], 0
    while True:
        page = call(dict(where=where, outFields="*", returnGeometry="false", orderByFields="Permit_No", resultOffset=offset, resultRecordCount=1000))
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


COMPANY = re.compile(r"\b(LLC|L\.?L\.?C|INC|LP|LLLP|LLP|LTD|CORP|CORPORATION|CO|COMPANY|TRUST|BANK|CHURCH|MINISTRIES|ASSOCIATION|ASSN|"
                     r"PARTNERS|PARTNERSHIP|HOLDINGS|PROPERTIES|INVESTMENTS|DEVELOPMENT|HOMES|BUILDERS|GROUP|FUND|FOUNDATION|ISD|DISTRICT|"
                     r"UNIVERSITY|COLLEGE|COUNTY|AUTHORITY|SERIES|VENTURES|CAPITAL|REALTY|ENTERPRISES)\b\.?", re.I)
SUFFIX = {"jr": " Jr", "sr": " Sr", "ii": " II", "iii": " III", "iv": " IV", "tr": ", trustee", "trustee": ", trustee", "trste": ", trustee",
          "etal": " et al", "et al": " et al", "etux": " et ux", "et ux": " et ux", "etvir": " et vir", "et vir": " et vir", "est": " estate", "estate": " estate"}


def person(v):
    """The appraisal district writes names last name first: "YU, HUEY-MIN" -> "Huey-Min Yu", "MOORE, RICHARD ALLEN TR" ->
    "Richard Allen Moore, trustee", "DANNON COMPANY INC, THE" -> "The Dannon Company INC", "FORT WORTH, CITY OF" ->
    "City of Fort Worth". Companies with a comma ("TLUS CHI AVONDALE OWNER, LP.") stay as they are."""
    v = title(v)
    m = re.fullmatch(r"(.+?),\s*(the|city of|county of|state of|town of)\.?", v, re.I)
    if m:
        v = f"{m[2].capitalize()} {m[1]}"
    elif v.count(",") == 1 and not COMPANY.search(v):
        last, first = (x.strip() for x in v.split(","))
        tail = ""
        while (suf := re.search(r"\s+(" + "|".join(sorted(SUFFIX, key=len, reverse=True)) + r")\.?$", first, re.I)):  # "IRVIN E TR ETAL"
            tail = SUFFIX[suf[1].lower()] + tail
            first = first[:suf.start()].strip()
        two = re.split(r"\s+(?:etux|et ux|etvir|et vir|&|and)\s+", first, maxsplit=1, flags=re.I)  # "MARIA ETUX JOSE" -> Maria and Jose
        first = " and ".join(two) if len(two) == 2 and two[1] else first
        v = f"{first} {last}{tail}" if first else last
    elif "," not in v and not COMPANY.search(v):
        # No comma, but a spouse marks it as "LAST FIRST ETUX FIRST": "MCCARTHY THOMAS B ETUX JULIE E" -> Thomas B and Julie E McCarthy
        m = re.fullmatch(r"(\S+)\s+(.+?)\s+(?:etux|et ux|etvir|et vir)\s+(.+)", v, re.I)
        if m:
            v = f"{m[2]} and {m[3]} {m[1]}"
    return re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), re.sub(r"\bCity Of\b", "City of", v))


def num(v):
    try:
        return float(re.sub(r"[,$\s]", "", str(v or "")) or 0)
    except ValueError:
        return 0.0


def day(v):
    return datetime.datetime.fromtimestamp(v / 1000, datetime.UTC).date().isoformat() if isinstance(v, (int, float)) and v > 1e11 else ""


def text(v):
    """Drop the city's internal routing tags ("X TEAM ///Club House/// ...") and fix ALL CAPS."""
    v = clean(re.sub(r"^[A-Z ]*TEAM\s*/+", "", clean(v)).replace("///", " · "))
    if v.upper() == "B1_WORK_DESC":
        return ""
    if sum(c.isupper() for c in v) > 0.6 * max(1, sum(c.isalpha() for c in v)):
        v = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), v.lower())
    return v if len(v) <= 320 else v[:317].rsplit(" ", 1)[0] + "..."


def geocode(addrs):
    """{key: (lat, lng)} for {key: street address in Fort Worth}, through the US Census batch geocoder."""
    out, items = {}, list(addrs.items())
    for i in range(0, len(items), 9000):
        csv = "".join(f'{k},"{a.replace(chr(34), "")}",Fort Worth,TX,\n' for k, a in items[i:i + 9000])
        b = "----contractconnect"
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"benchmark\"\r\n\r\nPublic_AR_Current\r\n"
                f"--{b}\r\nContent-Disposition: form-data; name=\"addressFile\"; filename=\"a.csv\"\r\nContent-Type: text/csv\r\n\r\n{csv}\r\n--{b}--\r\n").encode()
        req = urllib.request.Request("https://geocoding.geo.census.gov/geocoder/locations/addressbatch", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        text_ = ""
        for attempt in range(3):
            try:
                text_ = urllib.request.urlopen(req, timeout=600).read().decode()
                break
            except (urllib.error.URLError, TimeoutError) as e:
                print(f"Census geocoder failed on batch {i // 9000 + 1}, try {attempt + 1} of 3 ({e})", file=sys.stderr)
                time.sleep(20 * (attempt + 1))
        else:
            print("Census geocoder gave up on this batch; earlier map locations are kept where there are any", file=sys.stderr)
            continue
        for line in text_.splitlines():
            parts = [x.strip('"') for x in line.split('","')]
            if len(parts) >= 6 and parts[2] == "Match":
                lng, lat = parts[5].split(",")
                out[parts[0]] = (float(lat), float(lng))
    return out


def addr_of(r):
    a = clean(r.get("Address"))
    if "FOR REVIEW" in a.upper():
        z = clean(r.get("Zip_Code"))
        return "Address not yet assigned" + (f" (ZIP {z})" if z else "")
    return title(a)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("ftw") or sys.exit(
        "data/shapes.json has no Fort Worth council districts: run python3 pull_shapes.py ftw")
    rows = [r for r in query(f"File_Date >= DATE '{since}' AND Permit_Type IN ('Commercial Building Permit','Residential Building Permit') "
                             f"AND Permit_SubType IN ('New','Addition','Remodel')")
            if num(r.get("JobValue")) >= MIN_COST and clean(r.get("Current_Status")) in STAGE]
    rows = list({clean(r.get("Permit_No")): r for r in reversed(rows)}.values())[::-1]  # one record per permit (the city repeats a few)
    # One project, several building permits (apartment buildings, clubhouse, garages): one row, values added up.
    groups = {}
    for r in rows:
        name = text(r.get("B1_SPECIAL_TEXT"))
        key = (name.upper(),) if len(name) > 4 and r.get("Permit_Type", "").startswith("Commercial") else (clean(r.get("Permit_No")),)
        groups.setdefault(key, []).append(r)
    # The city often files a building twice: first with no address ("FOR REVIEW ONLY WAY") or owner, then again with
    # them, at the same value. Keep one of each such pair. Same value at the same address and owner is a separate
    # identical building (apartment buildings), and stays.
    for key, grp in groups.items():
        grp.sort(key=lambda r: (not r.get("Latitude"), not r.get("Owner_Full_Name"), clean(r.get("Permit_No"))))
        kept = []
        for r in grp:
            if not any(num(k.get("JobValue")) == num(r.get("JobValue")) and
                       (clean(k.get("Address")) != clean(r.get("Address")) or clean(k.get("Owner_Full_Name")) != clean(r.get("Owner_Full_Name")))
                       for k in kept):
                kept.append(r)
        groups[key] = kept
    # The city leaves some permits unplaced; the Census geocoder places those with a real street address
    # (not the city's "FOR REVIEW ONLY" placeholders).
    missing = {clean(r.get("Permit_No")): clean(r.get("Address")) for r in rows
               if not r.get("Latitude") and clean(r.get("Address")) and "FOR REVIEW" not in clean(r.get("Address")).upper()}
    found = geocode(missing) if missing else {}
    for r in rows:
        if clean(r.get("Permit_No")) in found:
            r["Latitude"], r["Longitude"] = found[clean(r.get("Permit_No"))]
    print(f"Census geocoder placed {len(found)} of {len(missing)} permits the city left unplaced")
    # If the geocoder failed, keep the location an earlier pull found rather than drop the permit off the map.
    prev = R / "data/fortworth.json"
    before = {x["id"]: (x["lat"], x["lng"]) for x in json.loads(prev.read_text())["rows"] if x.get("lat")} if prev.exists() else {}
    for r in rows:
        if not r.get("Latitude") and clean(r.get("Permit_No")) in before:
            r["Latitude"], r["Longitude"] = before[clean(r.get("Permit_No"))]
    out, unplaced = [], 0
    for grp in groups.values():
        grp.sort(key=lambda r: (not r.get("Latitude"), -num(r.get("JobValue")), clean(r.get("Permit_No"))))  # a located permit leads
        r = grp[0]
        lat, lng = r.get("Latitude") or 0, r.get("Longitude") or 0
        dist = district_of(lng, lat, shapes) if lat else ""
        if not dist:
            # Often the earliest leads: new projects in review before the city assigns an address ("FOR REVIEW ONLY WAY").
            # They stay on every list under their own area, off the map.
            unplaced += 1
            dist, lat, lng = UNMAPPED, 0, 0
        owner = person(r.get("Owner_Full_Name"))
        res = clean(r.get("Permit_Type")).startswith("Residential")
        if res and re.search(r"CITY OF FORT WORTH|FORT WORTH CITY OF", owner, re.I):
            owner = ""  # new lots the county hasn't re-assigned yet still show the city as owner: these are private builders' houses
        stage = min(STAGE[clean(g.get("Current_Status"))] for g in grp)
        status = clean(r.get("Current_Status"))
        sub = clean(r.get("Permit_SubType"))
        use = clean(r.get("Specific_Use")) or clean(r.get("Use_Type"))
        desc = text(r.get("B1_WORK_DESC"))
        units = sum(int(num(g.get("Units"))) for g in grp) or int((re.search(r"\b(\d{1,4})[\s-]*(?:unit|apartment)", desc, re.I) or [0, 0])[1])
        filed = min(day(g.get("File_Date")) for g in grp)
        kind = (["new", "New house" if res else "New construction", 15 if res else 25] if sub == "New"
                else ["reno", "Addition", 12] if sub == "Addition" else ["amend", "Remodel", 10])
        out.append({
            "id": clean(r.get("Permit_No")), "addr": addr_of(r), "dist": dist, "lat": round(lat, 5), "lng": round(lng, 5), "city": "",
            "date": filed, "applied": filed, "issued": day(r.get("Status_Date")) if stage >= 2 else "",
            "stage": stage, "status": status, "res": res, "kind": kind, "use": use,
            "name": text(r.get("B1_SPECIAL_TEXT")) if not res else "", "desc": desc,
            "cost": round(sum(num(g.get("JobValue")) for g in grp)), "sqft": int(sum(num(g.get("SqFt")) for g in grp)),
            "units": units, "stories": 0, "scope": [],
            "contacts": [["Owner", owner, "", "Property owner on the permit"]] if owner else [],
            "subs": [], "pub": bool(PUBLIC.search(owner)),
            "permits": [clean(g.get("Permit_No")) for g in grp] if len(grp) > 1 else [],
            "links": [["Tarrant Appraisal District", f"{addr_of(r)}: owner, mailing address and property records", "https://www.tad.org/"]],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/fortworth.json")
    (R / "data/fortworth.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                      separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/fortworth.json: {len(out)} projects ({len(rows)} permits) filed since {since} ({unplaced} with no address or location yet, listed under '{UNMAPPED}'); "
          f"{sum(1 for x in out if x['stage'] < 2)} not yet issued, {sum(1 for x in out if x['contacts'])} with an owner")


if __name__ == "__main__":
    main()
