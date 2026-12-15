"""Pull City of Orlando permit applications from the Orlando open data portal into data/orlando.json.

Run: python3 pull_orlando.py [days]     (default 180 days back), then python3 build.py

Source (Socrata API on data.cityoforlando.net, no key needed; set ORLANDO_APP_TOKEN to avoid rate limits):
  ryhf-m453  Permit Applications: every permit application from the day it is processed, through review cycles,
             to issue and certificate of occupancy, with the estimated cost, square footage, project name, work type,
             commissioner district, the property owner, and the contractor (company, qualifier, address and phone).
             Electrical, mechanical, plumbing and fire permits on the same parcel name the trade contractors.

  US Census Geocoder  (geocoding.geo.census.gov, public batch service) places each address on the map: the
             portal's records carry no coordinates.
  Orange County address lookups  (ocgis4.ocfl.net, public, no key) place the addresses the Census geocoder misses,
             mostly new streets around Lake Nona and the airport; a point is kept only if it is in the permit's district.

Kept: building permit applications processed in the window with $500,000+ estimated cost. Rows use the shared
Florida format read by src/fl_script.js.
"""
import datetime, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
HOST = "https://data.cityoforlando.net/resource/"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
TRADES = {"Electrical": "Electrical", "Mechanical Permit": "Mechanical (HVAC)", "Plumbing": "Plumbing", "Fire Permit": "Fire protection"}
PUBLIC = re.compile(r"\b(CITY OF ORLANDO|ORANGE COUNTY|SCHOOL BOARD|STATE OF FLORIDA|UNITED STATES|GREATER ORLANDO AVIATION|"
                    r"CENTRAL FLORIDA REGIONAL TRANSPORTATION|LYNX|ORLANDO UTILITIES|\bOUC\b|HOUSING AUTHORITY|UNIVERSITY OF CENTRAL FLORIDA|FDOT)\b", re.I)
UPPER = {"LLC", "LP", "LLLP", "LLP", "INC", "LTD", "PA", "PC", "PE", "II", "III", "IV", "USA", "FL", "DBA", "JV", "HVAC",
         "NW", "NE", "SW", "SE", "N", "S", "E", "W", "TR", "CORP", "CO"}


def fetch(req, tries=6):
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ConnectionError) as e:
            code = getattr(e, "code", None)
            if not (code is None or code == 429 or code >= 500) or attempt == tries:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Orlando open data request failed ({e}); retry {attempt}/{tries - 1} in {wait}s", file=sys.stderr)
            time.sleep(wait)


def get(dataset, **params):
    out, offset = [], 0
    while True:
        q = dict(params, **{"$limit": 20000, "$offset": offset, "$order": ":id"})
        req = urllib.request.Request(HOST + dataset + ".json?" + urllib.parse.urlencode(q))
        if os.environ.get("ORLANDO_APP_TOKEN"):
            req.add_header("X-App-Token", os.environ["ORLANDO_APP_TOKEN"])
        page = fetch(req)
        out += page
        if len(page) < 20000:
            return out
        offset += 20000


def num(v):
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def clean(v):
    return " ".join(str(v or "").split())


def phone(v):
    """"(954)917-7107", "954 917 7107" -> "(954) 917-7107", the format every city page uses; an extension is kept ("ext. 123").
    Anything that isn't a 10-digit US number is returned as written."""
    v = clean(v)
    m = re.fullmatch(r"\(?(\d{3})\)?[\s.-]*(\d{3})[\s.-]*(\d{4})\s*(?:x|ext\.?|extension)?\s*(\d+)?", v, re.I)
    return f"({m[1]}) {m[2]}-{m[3]}" + (f" ext. {m[4]}" if m[4] else "") if m else v


def title(v):
    v = clean(v)
    if v.upper() in ("", "NONE", "N/A", "NA", "OWNER", "SAME", "TBD"):
        return ""
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()) if v.isupper() else v


def day(v):
    return (v or "")[:10]


def geocode(addrs):
    """{key: (lat, lng)} for {key: street address in Orlando}, through the Census batch geocoder (10,000 a call)."""
    out, items = {}, list(addrs.items())
    for i in range(0, len(items), 9000):
        csv = "".join(f'{k},"{a.replace(chr(34), "")}",Orlando,FL,\n' for k, a in items[i:i + 9000])
        b = "----contractconnect"
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"benchmark\"\r\n\r\nPublic_AR_Current\r\n"
                f"--{b}\r\nContent-Disposition: form-data; name=\"addressFile\"; filename=\"a.csv\"\r\nContent-Type: text/csv\r\n\r\n{csv}\r\n--{b}--\r\n").encode()
        req = urllib.request.Request("https://geocoding.geo.census.gov/geocoder/locations/addressbatch", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        text = ""
        for attempt in range(3):
            try:
                text = urllib.request.urlopen(req, timeout=600).read().decode()
                break
            except (urllib.error.URLError, TimeoutError) as e:
                print(f"Census geocoder failed on batch {i // 9000 + 1}, try {attempt + 1} of 3 ({e})", file=sys.stderr)
                time.sleep(20 * (attempt + 1))
        else:
            print("Census geocoder gave up on this batch; earlier map locations are kept where there are any", file=sys.stderr)
            continue
        for line in text.splitlines():
            parts = [x.strip('"') for x in line.split('","')]
            if len(parts) >= 6 and parts[2] == "Match":
                lng, lat = parts[5].split(",")
                out[parts[0]] = (round(float(lat), 5), round(float(lng), 5))
    return out


COUNTY_LOOKUP = "https://ocgis4.ocfl.net/arcgis/rest/services/{}/GeocodeServer/findAddressCandidates?"


def county_geocode(addr):
    """(lat, lng) from Orange County's own address lookups, which know new streets (Lake Nona, the airport area) that the
    Census geocoder doesn't yet: the county's site-address locator first, then its combined one. None below a 90 score."""
    for svc in ("PUBLIC_SITUS_ADDRESS_LOC", "PublicCompositeLoc_AGO"):
        url = COUNTY_LOOKUP.format(svc) + urllib.parse.urlencode({"SingleLine": addr, "outSR": 4326, "maxLocations": 1, "f": "json"})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "contract-connect-pull"}), timeout=30) as r:
                c = json.load(r).get("candidates", [])
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
            continue
        if c and c[0].get("score", 0) >= 90:
            return round(c[0]["location"]["y"], 5), round(c[0]["location"]["x"], 5)
    return None


def kind_of(work, res):
    w = work.lower()
    if w == "new":
        return ["new", "New house" if res else "New building", 20 if res else 25]
    if w == "addition":
        return ["reno", "Addition", 15]
    if w in ("sitewo", "site"):
        return ["reno", "Site work", 12]
    return ["amend", "Alteration" if w.startswith("alt") else work.capitalize() or "Alteration", 10]


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    # The portal's firewall refuses a $where that combines several quoted conditions with AND, so the
    # application type goes in a plain column filter instead.
    rows = get("ryhf-m453", **{"$where": f"processed_date >= '{since}' AND estimated_cost >= {MIN_COST}", "application_type": "Building Permit"})
    parcels = sorted({clean(r.get("parcel_number")).split("*")[0].strip() for r in rows if clean(r.get("parcel_number"))})
    subs = {}
    trades = []
    for typ in TRADES:
        for i in range(0, len(parcels), 150):
            ids = ",".join("'" + p + "'" for p in parcels[i:i + 150])
            trades += get("ryhf-m453", **{"$select": "parcel_number,application_type,contractor_name,contractor_phone_number,processed_date",
                                         "$where": f"parcel_number in ({ids}) AND processed_date >= '{since}'", "application_type": typ})
    for t in trades:
        if True:
            co = title(t.get("contractor_name"))
            if co:
                subs.setdefault(clean(t["parcel_number"]), []).append([TRADES[t["application_type"]], co, phone(t.get("contractor_phone_number")), day(t.get("processed_date"))])

    spots = geocode({str(i): clean(r.get("permit_address")).split(",")[0] for i, r in enumerate(rows) if clean(r.get("permit_address"))})
    # The Census geocoder misses new streets; Orange County's lookup places most of the rest. A point is kept only if it
    # falls in the commissioner district the city gives the permit, so a wrong match can't put a job in the wrong place.
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("orl", {})
    county, tried = {}, 0
    for i, r in enumerate(rows):
        a, d = clean(r.get("permit_address")).split(",")[0], clean(r.get("commissioner_district"))
        if str(i) in spots or not a or not d.isdigit():
            continue
        if a not in county:
            county[a] = county_geocode(a); tried += 1
        pt = county[a]
        if pt and (not shapes or district_of(pt[1], pt[0], shapes) == f"District {int(d)}"):
            spots[str(i)] = pt
    print(f"Orange County address lookup: {sum(1 for v in county.values() if v)} of {tried} addresses the Census geocoder missed")
    prev = R / "data/orlando.json"
    before = {x["id"]: (x["lat"], x["lng"]) for x in json.loads(prev.read_text())["rows"] if x.get("lat")} if prev.exists() else {}
    out = []
    for i, r in enumerate(rows):
        status = clean(r.get("application_status"))
        d = clean(r.get("commissioner_district"))
        if not d.isdigit():
            continue
        lat, lng = spots.get(str(i)) or before.get(clean(r.get("permit_number")), (0, 0))  # an earlier pull's location if this one failed
        issued = day(r.get("issue_permit_date"))
        done = day(r.get("final_date")) or day(r.get("coo_date")) or day(r.get("coc_date"))
        if done and done > today.isoformat():
            done = ""  # placeholder dates far in the future
        if status in ("Closed", "Void", "Withdrawn", "Expired") and not issued:
            stage = -1
        elif done or status == "Finaled":
            stage = 3
        elif issued:
            stage = 2
        elif day(r.get("pending_issuance_date")):
            stage = 1
        else:
            stage = 0
        res = clean(r.get("plan_review_type")).lower().startswith("res")
        owner = title(r.get("property_owner_name")) or title(r.get("parcel_owner_name"))
        gc, qual, tel = title(r.get("contractor_name")), title(r.get("contractor")), phone(r.get("contractor_phone_number"))
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Property owner on the application"])
        if gc or qual:
            qual = re.sub(r"\s*\(.*\)\s*$", "", qual)  # "Scott P Lyons (Dpr Construction...)": the company is shown already
            contacts.append(["Contractor", gc or qual, tel, " · ".join(x for x in ((("Qualifier " + qual) if gc and qual else ""), title(r.get("contractor_address"))) if x)])
        if clean(r.get("private_provider_company_name")):
            contacts.append(["Private plan reviewer", title(r.get("private_provider_company_name")), "", "Third-party plan review and inspections"])
        parcel = clean(r.get("parcel_number")).split("*")[0].strip()
        mine = [s for s in subs.get(parcel, []) if s[3] >= day(r.get("processed_date"))]
        out.append({
            "id": clean(r.get("permit_number")), "addr": title(r.get("permit_address")), "dist": f"District {int(d)}",
            "lat": lat, "lng": lng, "city": title(r.get("neighborhood")),
            "date": day(r.get("processed_date")), "applied": day(r.get("processed_date")), "issued": issued,
            "stage": stage, "status": status + (f" · {int(num(r.get('of_cycles')))} review cycles" if num(r.get("of_cycles")) else ""),
            "res": res, "kind": kind_of(clean(r.get("worktype")), res), "use": clean(r.get("plan_review_type")),
            # Drop the city's routing prefixes ("SPC:", "PP - ") from project names.
            "name": re.sub(r"^(spc|pp|rev|res|com)\s*[:\-]\s*", "", title(r.get("project_name")), flags=re.I), "desc": "", "cost": round(num(r.get("estimated_cost"))),
            "sqft": round(num(r.get("square_footage"))), "units": 0, "stories": 0, "scope": [],
            "contacts": contacts, "subs": list({s[0]: s[:3] for s in mine}.values()), "pub": bool(PUBLIC.search(owner)),
            "links": [["Orange County Property Appraiser", f"Parcel {parcel}: owner, mailing address, building and sales history",
                       f"https://ocpaweb.ocpafl.org/parcelsearch/Parcel%20ID/{urllib.parse.quote(parcel, safe='')}"]] if parcel else [],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/orlando.json")
    (R / "data/orlando.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                    separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/orlando.json: {len(out)} building permit applications since {since} ({sum(1 for x in out if x['stage'] in (0, 1))} not yet issued); "
          f"{sum(1 for x in out if any(c[0] == 'Contractor' and c[2] for c in x['contacts']))} with a contractor phone, "
          f"{sum(1 for x in out if any(c[0] == 'Owner' for c in x['contacts']))} with an owner, {sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
