"""Pull East Baton Rouge Parish building permits from Open Data BR into data/batonrouge.json.

Run: python3 pull_batonrouge.py [days]     (default 180 days back), then python3 build.py
Needs data/shapes.json with the Metro Council districts ("btr", from pull_shapes.py): each permit is placed by its location.

Source (Socrata on data.brla.gov, public, no key needed):
  7fq7-8j7r  EBR Building Permits: every permit the City of Baton Rouge / Parish of East Baton Rouge issues, updated
      daily, with the project value, permit type, description, square footage, subdivision and lot, the owner, the
      applicant, the contractor (company and qualifying person) with address, and the location. Published once issued.
      Electrical, mechanical, plumbing, gas, generator and re-roof permits at the same address are listed as trade
      contractors, and an occupancy permit at the address marks the job as complete.

Kept: new building, addition, remodel and shell build-out permits with $250,000+ project value.
Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from pull_seattle import district_of

R = Path(__file__).parent
API = "https://data.brla.gov/resource/7fq7-8j7r.json"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 250000  # lower than most cities ($500K): few large permits here
KINDS = {"New Building Permit": ["new", "New building", 25], "Existing Bldg - Addition Only": ["reno", "Addition", 12],
         "Existing Bldg - Addition & Remodel (Both)": ["reno", "Addition and remodel", 12],
         "Existing Bldg - Remodel with Addition": ["reno", "Addition and remodel", 12],
         "Existing Bldg - Remodel Only": ["amend", "Remodel", 10], "Interior Shell Buildout": ["amend", "Shell build-out", 10]}
SUBS = {"Electrical Permit": "Electrical", "Mechanical Permit": "Mechanical (HVAC)", "Plumbing Permit": "Plumbing",
        "Gas Test Permit": "Gas piping", "Generator Permit": "Generator", "Re-Roof": "Roofing"}
PUBLIC = re.compile(r"\b(CITY OF BATON ROUGE|PARISH OF EAST BATON ROUGE|EAST BATON ROUGE PARISH|STATE OF LOUISIANA|"
                    r"UNITED STATES|SCHOOL (BOARD|SYSTEM)|HOUSING AUTHORITY|LSU|LOUISIANA STATE UNIVERSITY|SOUTHERN UNIVERSITY|"
                    r"BREC|BOARD OF SUPERVISORS|CATS\b|CAPITAL AREA TRANSIT)", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "II", "III", "IV", "USA", "LA", "DBA", "JV", "N", "S", "E", "W", "HWY"}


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
            print(f"Baton Rouge request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def query(where, select="*"):
    rows, offset = [], 0
    while True:
        page = get({"$select": select, "$where": where, "$order": "permitid", "$limit": 5000, "$offset": offset})
        rows += page
        if len(page) < 5000:
            return rows
        offset += 5000


def clean(v):
    v = " ".join(str(v or "").split())
    return "" if v.upper() in ("N/A", "NA", "NONE", "TBD", ", ,") else v


def title(v):
    v = clean(v)
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w.lower() if re.fullmatch(r"\d+(ST|ND|RD|TH)", w) else w if any(c.isdigit() for c in w)
                    else w if w.strip(".,").upper() in UPPER - {"HWY"} else cap(w) for w in v.split()) if v.isupper() else v


def num(v):
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def base(t):
    """"New Building Permit (C)" -> "New Building Permit"."""
    return re.sub(r"\s*\((C|R)\)$", "", clean(t))


def quote(values):
    return ",".join("'" + v.replace("'", "''") + "'" for v in values)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    shapes = json.loads((R / "data" / "shapes.json").read_text()).get("btr") or sys.exit(
        "data/shapes.json has no Baton Rouge council districts: run python3 pull_shapes.py btr")
    types = [f"{k} ({c})" for k in KINDS for c in "CR"]
    rows = query(f"issueddate >= '{since}' AND projectvalue >= {MIN_COST} AND permittype IN ({quote(types)})")
    addrs = sorted({clean(r.get("streetaddress")) for r in rows if clean(r.get("streetaddress"))})
    early = (today - datetime.timedelta(days=DAYS + 90)).isoformat()
    trades, occupied = {}, {}
    subtypes = [f"{k} ({c})" for k in SUBS for c in "CR"] + ["Occupancy Permit (C)", "Occupancy Permit (R)"]
    for i in range(0, len(addrs), 80):
        for t in query(f"issueddate >= '{early}' AND permittype IN ({quote(subtypes)}) AND streetaddress IN ({quote(addrs[i:i + 80])})",
                       "streetaddress, permittype, contractorname, issueddate"):
            a, kind = clean(t.get("streetaddress")), base(t.get("permittype"))
            if kind == "Occupancy Permit":
                occupied[a] = max(occupied.get(a, ""), clean(t.get("issueddate"))[:10])
            elif clean(t.get("contractorname")):
                trades.setdefault(a, {}).setdefault(SUBS[kind], re.sub(r"(?i)\bL\.L\.C\.?", "LLC", title(clean(t.get("contractorname")).split(" - ")[0])))
    out, unplaced = [], 0
    for r in rows:
        lat, lng = num(r.get("lat")), num(r.get("long"))
        dist = district_of(lng, lat, shapes) if lat else ""
        if not dist:
            unplaced += 1
            continue
        owner, app = title(r.get("ownername")), title(r.get("applicantname"))
        co, _, person = clean(r.get("contractorname")).partition(" - ")
        co = re.sub(r"(?i)\bL\.L\.C\.?", "LLC", title(co)).replace("Llc", "LLC")
        contacts = []
        if owner:
            contacts.append(["Owner", owner, "", "Owner on the permit"])
        if co:
            contacts.append(["Contractor", co, "", " · ".join(x for x in (("Qualifier: " + person) if person else "", clean(r.get("contractoraddress")).strip(", ")) if x)])
        if app and app.upper() not in (owner.upper(), co.upper(), person.upper()):
            contacts.append(["Applicant", app, "", "Filed the permit"])
        addr = clean(r.get("streetaddress"))
        issued = clean(r.get("issueddate"))[:10]
        done = occupied.get(addr, "") > issued
        desc = clean(r.get("projectdescription"))
        desc = desc if len(desc) <= 320 else desc[:317].rsplit(" ", 1)[0] + "..."
        units = re.search(r"\b(\d{1,4})[\s-]*(?:dwelling |residential |apartment )*units?\b", desc, re.I)
        stories = re.search(r"\b(\d{1,2}|one|two|three|four|five|six)[\s-]*stor(?:y|ies)\b", desc, re.I)
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        res = clean(r.get("designation")) == "Residential"
        out.append({
            "id": clean(r.get("permitnumber")), "addr": title(addr), "dist": dist, "lat": round(lat, 5), "lng": round(lng, 5),
            "city": title(r.get("city1")) if clean(r.get("city1")).upper() not in ("BATON ROUGE", "") else "",
            "date": issued, "applied": clean(r.get("creationdate"))[:10], "issued": issued,
            "stage": 1 if done else 0, "status": "Occupancy permit issued" if done else "Permit issued",
            "res": res, "kind": KINDS[base(r.get("permittype"))], "use": "Residential" if res else "Commercial",
            "name": "", "desc": desc,
            "cost": round(num(r.get("projectvalue"))), "sqft": int(num(r.get("squarefootage"))),
            "units": int(units[1]) if units else (1 if res and "New" in r["permittype"] else 0),
            "stories": (words.get(stories[1].lower()) or int(stories[1])) if stories else 0, "scope": [],
            "contacts": contacts, "subs": [[t, c, ""] for t, c in trades.get(addr, {}).items() if c.upper() != co.upper()],
            "pub": bool(PUBLIC.search(owner + " " + app)),
            "links": [["EBR Assessor", f"{title(addr)}: owner, mailing address and property records", "https://www.ebrpa.org/"]],
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/batonrouge.json")
    (R / "data/batonrouge.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                       separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/batonrouge.json: {len(out)} building permits issued since {since} ({unplaced} not placed in a council district left out); "
          f"{sum(1 for x in out if any(c[0] == 'Owner' for c in x['contacts']))} with an owner, "
          f"{sum(1 for x in out if any(c[0] == 'Contractor' for c in x['contacts']))} with a contractor, "
          f"{sum(1 for x in out if x['subs'])} with trade contractors, {sum(1 for x in out if x['stage'])} with an occupancy permit")


if __name__ == "__main__":
    main()
