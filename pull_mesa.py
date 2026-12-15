"""Pull City of Mesa, Arizona building permits from the city's open data into data/mesa.json.

Run: python3 pull_mesa.py [days]     (default 180 days back), then python3 build.py

Source (Socrata on data.mesaaz.gov, public, no key needed):
  dzpk-hxfb  Building Permits: every building permit applied for in Mesa, updated daily, from the day it is opened,
      with the declared valuation, type of work, project name and description, square footage, dwelling units,
      council district, map location, the applicant, and the contractor with address, phone, email and
      Arizona ROC license number. A permit shows "Fees Due" or "Fees Paid" before it is issued.

Kept: permits opened in the window with $500,000+ total valuation. Mesa fills in the valuation days or weeks after a permit
is opened (most permits opened in the last two weeks have none yet), so new commercial and multifamily permits with no
valuation are kept too when their name or description reads as a new building, a big addition or a project of 5+ units
("GROUND UP", "new tilt-up building", "261 multifamily units", "18,000 SF"). They carry "noval": true and cost 0; the page
lists them as "value not stated yet". Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import mapped_district

R = Path(__file__).parent
API = "https://data.mesaaz.gov/resource/dzpk-hxfb.json"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
KINDS = {"Single Family (Detached)": ["new", "New house", 15], "Single Family (Attached)": ["new", "New townhouse", 15],
         "Multi-Family Residential": ["new", "Multifamily", 25], "Commercial/Industrial Projects": ["new", "Commercial project", 25],
         "Other Commercial": ["amend", "Commercial alteration", 10], "Tenant Improvement (Interior Only)": ["amend", "Tenant improvement", 10]}
BIG = re.compile(r"GROUND.?UP|TILT.?UP|SHELL BUILDING|CORE AND SHELL|\bNEW (CONSTRUCTION|BUILDING|SHELL|OFFICE|WAREHOUSE|MULTI)|"
                 r"\bNEW\b[^.]{0,40}\b(BUILDING|FACILITY|STATION|BANK|RESTAURANT|STORE|HOTEL|CLINIC)|\bEXPANSION\b|\bADDITION\b|"
                 r"\b([5-9]|\d{2,})\s+(MULTI.?FAMILY\s+|DWELLING\s+|APARTMENT\s+)?UNITS\b|\b\d{1,3},?\d{3}\s*(SF|SQ)", re.I)
# Permit names of equipment, racking and other trade work at a (sometimes new) building; "AFP26-..." are Boeing's in-plant
# work orders. Only the name is checked: a new building's description often mentions its separate civil or fire permits.
SMALL = re.compile(r"PERGOLA|CANOP|RACK(S|ING)?\b|FENCE|\bSIGNS?\b|MAGLOCK|ACCESS CONTROL|SOLAR|GENERATOR|EQUIPMENT|CRANES?\b|"
                   r"FIBER|TEST BENCH|LINEN|\bCIVIL\b|\bAFP\d|\bEP LAB\b|DEMOLITION ONLY", re.I)
DONE = {"C of O Issued", "C of C Issued", "Finaled", "Closed"}
PUBLIC = re.compile(r"\b(CITY OF MESA|MARICOPA COUNTY|STATE OF ARIZONA|ARIZONA STATE UNIVERSITY|UNITED STATES|"
                    r"SCHOOL DISTRICT|PUBLIC SCHOOLS|MESA PUBLIC|HOUSING AUTHORITY|SALT RIVER PROJECT)\b", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "PLLC", "II", "III", "IV", "USA", "AZ", "DBA", "JV", "HVAC", "NW", "NE", "SW",
         "SE", "N", "S", "E", "W", "DR HORTON", "CORP", "CO", "STE", "DPR", "IHG", "LHM", "TI"}


def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(1, 7):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "contract-connect-pull"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Mesa request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    if v.upper() in ("", "NONE", "N/A", "NA", "TBD"):
        return ""
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()).replace("Dr Horton", "D.R. Horton") if v.isupper() else v


def num(v):
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def phone(v):
    d = re.sub(r"\D", "", str(v or ""))[-10:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 and d[0] not in "01" else ""


def summary(text):
    """The work, without the inspection and review boilerplate the city appends ("Special inspection req. ...")."""
    text = clean(text)
    if sum(c.isupper() for c in text) > 0.6 * sum(c.isalpha() for c in text):  # ALL CAPS -> sentence case
        text = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), text.lower())
        text = re.sub(r"\b(sf|hvac|mep|ti|coo|cofo)\b", lambda m: m[1].upper(), text)
    cut = re.search(r"\s(Special inspections?\b|Deferred\b|REF:|Results in\b|Approved\b|Reviewed\b|See permit\b)", text, re.I)
    text = text[:cut.start()] if cut else text
    return text if len(text) <= 320 else text[:317].rsplit(" ", 1)[0] + "..."


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    rows, offset = [], 0
    while True:
        page = get({"$where": f"opened_date >= '{since}' AND total_valuation >= {MIN_COST}", "$order": "permit_number",
                    "$limit": 5000, "$offset": offset})
        rows += page
        if len(page) < 5000:
            break
        offset += 5000
    # Not valued yet: new buildings and big jobs only (the rest of the unvalued permits are mostly small trade work).
    seen = {r.get("permit_number") for r in rows}
    unvalued = get({"$where": f"opened_date >= '{since}' AND (total_valuation IS NULL OR total_valuation = 0) AND "
                              "type_of_work IN ('Commercial/Industrial Projects', 'Multi-Family Residential')", "$limit": 50000})
    for r in unvalued:
        name = clean(r.get("application_name"))
        if r.get("permit_number") not in seen and BIG.search(name + " " + clean(r.get("description_of_work"))) and not SMALL.search(name):
            r["_noval"] = True
            rows.append(r)
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("mesa", {})
    out, skipped, moved = [], 0, 0
    for r in rows:
        dist = clean(r.get("council_district"))
        kind = KINDS.get(clean(r.get("type_of_work")))
        if not dist.isdigit() or not 1 <= int(dist) <= 6 or not kind:
            skipped += 1
            continue
        label = f"District {int(dist)}"
        dist = mapped_district(num(r.get("longitude")), num(r.get("latitude")), shapes, label)
        moved += dist != label
        status, issued = clean(r.get("status")), clean(r.get("issued_date"))[:10]
        stage = 2 if status in DONE else 1 if issued else 0
        desc = summary(r.get("description_of_work"))
        gc, app = title(r.get("contractor_name")), title(r.get("applicant"))
        contacts = []
        if gc:
            where = ", ".join(x for x in (title(r.get("contractor_address")), title(r.get("contractor_city")),
                                          " ".join(x for x in (clean(r.get("contractor_state")), clean(r.get("contractor_zip"))[:5]) if x)) if x)
            detail = " · ".join(x for x in (("AZ ROC license " + clean(r.get("contractor_license"))) if clean(r.get("contractor_license")) else "",
                                            clean(r.get("contractor_email")).lower(), where) if x)
            contacts.append(["Contractor", gc, phone(r.get("contractor_phone")), detail])
        if app and app.upper() != gc.upper():
            contacts.append(["Applicant", app, "", "Filed the permit"])
        res = clean(r.get("permit_type")) == "RES" or kind[1] == "Multifamily"
        words = {"one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        stories = re.search(r"\b(\d+|one|single|two|three|four|five|six)[- ]stor(?:y|ies)", desc, re.I)
        units = int(num(r.get("number_of_dwelling_units"))) or int((re.search(r"(\d+)[- ](?:multi-?family |dwelling |apartment )?units?\b", desc, re.I) or [0, 0])[1])
        parcel = clean(r.get("parcel_number"))
        name = title(r.get("application_name"))
        if re.fullmatch(r"(NSFR|SFR|LOT)\b.*", name, re.I):  # "NSFR LOT 424": a builder's lot number, not a project name
            name = ""
        links = []
        if parcel:
            links.append(["Maricopa County Assessor", f"Parcel {parcel}: owner, mailing address and property records",
                          "https://mcassessor.maricopa.gov/mcs/?q=" + urllib.parse.quote(parcel)])
        out.append({
            "id": clean(r.get("permit_number")), "addr": title(r.get("property_address")), "dist": dist,
            "lat": round(num(r.get("latitude")), 5), "lng": round(num(r.get("longitude")), 5), "city": "",
            "date": clean(r.get("opened_date"))[:10], "applied": clean(r.get("opened_date"))[:10], "issued": issued,
            "stage": stage, "status": status or ("Issued" if issued else "Fees due"),
            "res": res, "kind": kind, "use": "Residential" if res else "Commercial", "name": name, "desc": desc,
            "cost": round(num(r.get("total_valuation"))), "sqft": int(num(r.get("total_square_feet"))), "units": units,
            "stories": (words.get(stories[1].lower()) or int(stories[1])) if stories else 0, "scope": [], "contacts": contacts, "subs": [],
            "pub": clean(r.get("public_owned")) == "Y" or bool(PUBLIC.search(app + " " + name)),
            "links": links,
        })
        if r.get("_noval"):
            out[-1]["noval"] = True
    out.sort(key=lambda x: x["date"], reverse=True)
    print(f"{moved} permits placed in the district their map location falls in, not the one the city labels")
    if not out:
        sys.exit("No rows came back; keeping the existing data/mesa.json")
    (R / "data/mesa.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                 separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/mesa.json: {len(out)} permits opened since {since} ({skipped} without a council district or of another type left out); "
          f"{sum(1 for x in out if x.get('noval'))} new buildings with no valuation yet, {sum(1 for x in out if x['stage'] == 0)} not yet issued, "
          f"{sum(1 for x in out if any(c[0] == 'Contractor' for c in x['contacts']))} with a contractor, "
          f"{sum(1 for x in out if any(c[2] for c in x['contacts']))} with a phone")


if __name__ == "__main__":
    main()
