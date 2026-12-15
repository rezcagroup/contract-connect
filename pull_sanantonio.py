"""Pull City of San Antonio commercial permit applications and permits from the city's open data into data/sanantonio.json.

Run: python3 pull_sanantonio.py [days]     (default 180 days back), then python3 build.py

Source (CKAN datastore on data.sanantonio.gov, public, no key needed), dataset "building-permits":
  APPLICATIONS SUBMITTED  every permit application from the day it is submitted: for commercial projects, the
      "Commercial Project Application" with the declared valuation, floor area, project name, address, location,
      council district and the primary contact (person and company). Not yet issued until DATE ISSUED is set.
  PERMITS ISSUED          the permits once issued (new buildings, additions, remodels, finish-outs, shells).
An issued permit at the address of an application on the list is that project's permit: the application moves to
"permit issued". Several applications at one address (resubmittals) are one project.

Kept: valuation of $500,000 or more. Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

R = Path(__file__).parent
API = "https://data.sanantonio.gov/api/3/action/"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 500000
ISSUED_TYPES = re.compile(r"New Building|Addition|Remodel|Finish Out|Shell|Multi|Apartment", re.I)
PUBLIC = re.compile(r"\b(City of San Antonio|COSA|Bexar County|SAWS|San Antonio Water System|CPS Energy|VIA Metropolitan|"
                    r"\bISD\b|Independent School District|UTSA|University of Texas|Alamo Colleges|State of Texas|TxDOT|"
                    r"San Antonio Housing Authority|Opportunity Home|Port San Antonio|Brooks Development Authority)\b", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PA", "PC", "PE", "PLLC", "II", "III", "IV", "USA", "TX", "DBA", "JV", "HVAC",
         "NW", "NE", "SW", "SE", "N", "S", "E", "W", "CORP", "CO", "HEB", "IH", "US", "FM"}


def get(action, **params):
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(API + action + "?" + urllib.parse.urlencode(params), timeout=300) as r:
                return json.load(r)["result"]
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"San Antonio request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def rows_since(rid, since):
    """Rows newest first until DATE SUBMITTED is older than since."""
    out, offset = [], 0
    while True:
        page = get("datastore_search", resource_id=rid, limit=20000, offset=offset, sort="_id desc")["records"]
        out += page
        if len(page) < 20000 or min((day(x.get("DATE SUBMITTED")) for x in page), default="") < since:
            return [x for x in out if day(x.get("DATE SUBMITTED")) >= since]
        offset += 20000


def num(v):
    try:
        return float(str(v or 0).replace(",", "").replace("$", ""))
    except ValueError:
        return 0.0


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    if v.upper() in ("", "NONE", "N/A", "NA", "TBD"):
        return ""
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()) if (v.isupper() or v.islower()) else v


def day(v):
    return clean(v)[:10]


def kind_of(t):
    if re.search(r"New Building|Multi|Apartment", t, re.I):
        return ["new", "New building", 25]
    if re.search(r"Shell", t, re.I):
        return ["new", "New shell building", 22]
    if re.search(r"Addition", t, re.I):
        return ["reno", "Addition", 15]
    if re.search(r"Finish Out", t, re.I):
        return ["amend", "Finish-out", 10]
    return ["amend", "Remodel", 10]


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    ids = {x["name"]: x["id"] for x in get("package_show", id="building-permits")["resources"]}
    apps = [x for x in rows_since(ids["APPLICATIONS SUBMITTED"], since)
            if clean(x.get("PERMIT TYPE")) == "Commercial Project Application" and num(x.get("DECLARED VALUATION")) >= MIN_COST]
    issued = [x for x in rows_since(ids["PERMITS ISSUED"], since)
              if ISSUED_TYPES.search(clean(x.get("PERMIT TYPE"))) and num(x.get("DECLARED VALUATION")) >= MIN_COST]
    addr_key = lambda x: clean(x.get("ADDRESS")).split(",")[0].upper()
    newest = {}
    for a in sorted(apps, key=lambda a: day(a.get("DATE SUBMITTED"))):
        newest[addr_key(a)] = a  # the latest application at an address
    permit_at = {}
    for b in sorted(issued, key=lambda b: day(b.get("DATE ISSUED"))):
        permit_at.setdefault(addr_key(b), b)  # the first permit issued at an address
    out = []
    for src, x in [("app", a) for a in newest.values()] + [("bp", b) for k, b in permit_at.items() if k not in newest]:
        permit = permit_at.get(addr_key(x)) if src == "app" else x
        try:
            dist = f"District {int(num(x.get('CD')))}"
        except ValueError:
            continue
        if not 1 <= int(num(x.get("CD"))) <= 10:
            continue
        contact = clean(x.get("PRIMARY CONTACT"))
        person, _, company = contact.partition(",")
        if re.fullmatch(r"\s*(inc|llc|ltd|lp|llp|co|corp|corporation|company|pllc|pc)\.?\s*", company, re.I):
            person, company = "", contact  # "KAJIMA ASSOCIATES, INC." is one company, not a person and a company
        person, company = title(person), title(company)
        # Drop the city's review-track prefixes ("Complex Plans - ", "EXPRESS - ", "Minor Plans").
        name = title(re.sub(r"^\s*((complex|minor|express)\s+plans|express)\s*[-:]?\s*", "", clean(x.get("PROJECT NAME")), flags=re.I))
        addr = title(clean(x.get("ADDRESS")).split(",")[0])
        if addr.lower().startswith("city of"):
            addr = ""  # applications with no street address carry only the city here
        issued_on = day(x.get("DATE ISSUED")) or (day(permit.get("DATE ISSUED")) if permit else "")
        is_issued = bool(issued_on)
        typ = clean((permit or x).get("PERMIT TYPE"))
        out.append({
            "id": clean(x.get("PERMIT #")), "addr": addr, "dist": dist, "lat": round(num(x.get("Y_COORD")), 5), "lng": round(num(x.get("X_COORD")), 5),
            "city": title(x.get("HD")) and title(x.get("HD")) + " historic district",
            "date": day(x.get("DATE SUBMITTED")) if src == "app" else day(x.get("DATE ISSUED")),
            "applied": day(x.get("DATE SUBMITTED")), "issued": issued_on,
            "stage": 1 if is_issued else 0, "status": ("Permit issued" if is_issued else "Application in review"),
            "res": False, "kind": kind_of(typ) if permit else ["early", "Commercial project", 25],
            "use": "Commercial", "name": "" if name.upper() == addr.upper() else name, "desc": "",
            "cost": round(max(num(x.get("DECLARED VALUATION")), num((permit or {}).get("DECLARED VALUATION")))), "sqft": round(num(x.get("AREA (SF)"))), "units": 0, "stories": 0,
            "scope": [typ] if permit else [],
            "contacts": [["Applicant contact", company or person, "", "Contact " + person if company and person else "Primary contact on the application"]] if contact else [],
            "subs": [], "pub": bool(PUBLIC.search(name + " " + contact)),
            "links": [["Bexar Appraisal District", "Search the address for the owner, mailing address and property history",
                       "https://bexar.trueautomation.com/clientdb/?cid=110"]],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/sanantonio.json")
    (R / "data/sanantonio.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                       separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/sanantonio.json: {len(out)} projects since {since} ({sum(1 for x in out if x['stage'] == 0)} applications not yet issued); "
          f"{sum(1 for x in out if x['contacts'])} with a contact")


if __name__ == "__main__":
    main()
