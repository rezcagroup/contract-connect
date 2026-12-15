"""Pull Chicago building permits from the City of Chicago Data Portal into data/chicago.json.

Run: python3 pull_chicago.py [days]     (default 180 days back), then python3 build.py

Source (Socrata API, no key needed; set CHICAGO_APP_TOKEN to avoid rate limits):
  ydr8-5enu  Building Permits: every permit the Department of Buildings issues, with the reported cost, the work
             description, the community area and ward, and up to 15 contacts on the permit (owner, architect,
             general contractor, electrical, plumbing and other trade contractors, expediter), each with a city.
             Chicago publishes permits once they are issued, not while they are in review, and no phone numbers.
  igwz-8jzy  Boundaries - Community Areas: the names of the 77 community areas (the permit gives only the number).

Kept: new construction and renovation/alteration permits issued in the window with $500,000+ reported cost or
5+ new homes. Permits at one address (phases: foundation, then the full building) are one project.
"""
import json, os, re, sys, time, datetime, urllib.error, urllib.parse, urllib.request
from pathlib import Path

R = Path(__file__).parent
HOST = "https://data.cityofchicago.org/resource/"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST, MIN_UNITS = 500000, 5
TYPES = ("PERMIT - NEW CONSTRUCTION", "PERMIT - RENOVATION/ALTERATION", "PERMIT – EXPRESS PERMIT PROGRAM")
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "PE", "II", "III", "IV", "USA", "AIA", "SE", "IL", "DBA", "JV", "HVAC", "CHA", "CTA", "CPS", "NFP", "MEP"}
# Contact types, grouped into the roles the page shows (in this order). Other types keep their own name.
ROLES = [
    ("Owner", ("OWNER", "OWNER OCCUPIED", "OWNER AS GENERAL CONTRACTOR", "OWNER AS ARCHITECT", "OWNER AS ARCHITECT & CONTRACTR")),
    ("Tenant", ("TENANT", "LESSEE")),
    ("Architect", ("ARCHITECT", "SELF CERT ARCHITECT", "REGISTERED DESIGN PROFESSIONAL")),
    ("Engineer", ("STRUCTURAL ENGINEER", "MECHANICAL ENGINEER", "ELECTRICAL ENGINEER", "ENGINEER", "PROFESSIONAL ENGINEER")),
    ("General contractor", ("CONTRACTOR-GENERAL CONTRACTOR", "GENERAL CONTRACTOR", "OWNER AS GENERAL CONTRACTOR", "OWNER AS ARCHITECT & CONTRACTR")),
    ("Electrical contractor", ("CONTRACTOR-ELECTRICAL", "ELECTRICAL CONTRACTOR")),
    ("Plumbing contractor", ("CONTRACTOR-PLUMBER/PLUMBING", "PLUMBING CONTRACTOR")),
    ("HVAC contractor", ("CONTRACTOR-REFRIGERATION", "CONTRACTOR-VENTILATION", "CONTRACTOR-HEATING")),
    ("Masonry contractor", ("MASONRY CONTRACTOR", "MASON CONTRACTOR", "CONTRACTOR-MASONRY")),
    ("Elevator contractor", ("CONTRACTOR-ELEVATOR",)),
    ("Expediter", ("EXPEDITOR", "EXPEDITER", "APPLICANT’S REPRESENTATIVE", "APPLICANT'S REPRESENTATIVE")),
]


def fetch(req, tries=6):
    """Open a request, retrying with backoff (10s, 20s, 40s...) on 429/5xx errors and network failures."""
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ConnectionError) as e:
            code = getattr(e, "code", None)
            if not (code is None or code == 429 or code >= 500) or attempt == tries:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Chicago Data Portal request failed ({e}); retry {attempt}/{tries - 1} in {wait}s", file=sys.stderr)
            time.sleep(wait)


def get(dataset, **params):
    """Every row for a query, paging 20,000 at a time."""
    out, offset = [], 0
    while True:
        q = dict(params, **{"$limit": 20000, "$offset": offset, "$order": ":id"})
        req = urllib.request.Request(HOST + dataset + ".json?" + urllib.parse.urlencode(q))
        if os.environ.get("CHICAGO_APP_TOKEN"):
            req.add_header("X-App-Token", os.environ["CHICAGO_APP_TOKEN"])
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


def title(v):
    """Title-case names the city stores in capitals; keep LLC, IL and the like in capitals."""
    v = clean(v)
    if v.upper().strip(".") in ("", "NONE", "N/A", "NA", "NULL", "TBD", "UNKNOWN", "BUILDING PERMITS"):
        return ""
    if not (v.isupper() or v.islower()):
        return v
    return " ".join(w.upper() if w.strip(".,").upper() in UPPER else w.capitalize() for w in v.split())


CORP = re.compile(r"^(INC|LLC|LTD|CO|CORP|CORPORATION|COMPANY|LP|LLP|PC|NFP)\.?$", re.I)


def person(v):
    """"GIRDWOOD, TRISHA M" -> "Trisha M Girdwood"; company names ("AMCO, INC") are left in their order."""
    v = title(v)
    m = re.fullmatch(r"([A-Za-z'\-]+), ([A-Za-z.' \-]+)", v)
    return f"{m.group(2)} {m.group(1)}" if m and not CORP.match(m.group(2).strip()) else v


def day(v):
    return (v or "")[:10]


def role_of(t):
    for name, types in ROLES:
        if t in types:
            return name
    return t.replace("CONTRACTOR-", "").capitalize() + (" contractor" if t.startswith("CONTRACTOR-") else "")


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    names = {int(num(a.get("area_numbe") or a.get("area_num_1"))): title(a.get("community"))
             for a in get("igwz-8jzy", **{"$select": "area_numbe,area_num_1,community"})}
    types = ",".join("'" + t + "'" for t in TYPES)
    rows = get("ydr8-5enu", **{"$where": f"issue_date >= '{since}' AND permit_type in ({types}) AND "
                                         f"(reported_cost >= {MIN_COST} OR residential_unit_change >= {MIN_UNITS})"})
    groups = {}
    for r in rows:
        area = names.get(int(num(r.get("community_area"))))
        if not area:
            continue
        addr = " ".join(clean(r.get(k)) for k in ("street_number", "street_direction", "street_name"))
        groups.setdefault((addr, area), []).append(r)

    out = []
    for (addr, area), g in groups.items():
        g.sort(key=lambda r: (r.get("issue_date", ""), r["permit_"]))
        first, last = g[0], g[-1]
        contacts, seen = [], set()
        for r in g:
            for i in range(1, 16):
                t, n = clean(r.get(f"contact_{i}_type")).upper(), person(r.get(f"contact_{i}_name"))
                if not t or not n or t in ("WEB APPLICANT",) or (role_of(t), n) in seen:
                    continue
                seen.add((role_of(t), n))
                where = ", ".join(x for x in (title(r.get(f"contact_{i}_city")), clean(r.get(f"contact_{i}_state"))) if x)
                contacts.append([role_of(t), n, where])
        order = [n for n, _ in ROLES]
        contacts.sort(key=lambda c: order.index(c[0]) if c[0] in order else 99)
        desc = " / ".join(dict.fromkeys(clean(r.get("work_description")) for r in g if clean(r.get("work_description"))))
        st = [int(x) for x in re.findall(r"(\d{1,3})[- ]?STOR(?:Y|IES)", desc.upper())]
        un = [int(x) for x in re.findall(r"(\d{1,4})[- ]?(?:NEW )?(?:(?:DWELLING |RESIDENTIAL |APARTMENT )?UNITS?|D\.?U\.?S?)\b", desc.upper())]
        status = clean(last.get("permit_milestone")) or clean(last.get("permit_status"))
        out.append({
            "id": clean(first["permit_"]), "addr": title(addr), "area": area, "ward": clean(first.get("ward")),
            "lat": round(num(first.get("latitude")), 5), "lng": round(num(first.get("longitude")), 5),
            "date": day(last.get("issue_date")), "applied": day(first.get("application_start_date")), "issued": day(first.get("issue_date")),
            "type": clean(first.get("permit_type")).split("-")[-1].split("–")[-1].strip().title(), "review": clean(first.get("review_type")).title(),
            "permits": [[clean(r["permit_"]), day(r.get("issue_date")), round(num(r.get("reported_cost")))] for r in g],
            "status": status.capitalize(), "complete": any(clean(r.get("permit_status")) == "COMPLETE" for r in g) and all(clean(r.get("permit_status")) in ("COMPLETE", "") for r in g),
            # Phases repeat the project's cost (a foundation permit, then the full building), so take the largest, not the sum.
            "cost": round(max(num(r.get("reported_cost")) for r in g)),
            "units": int(max([num(r.get("residential_unit_change")) for r in g] + un + [0])), "stories": max(st + [0]),
            "desc": desc[:1200], "pin": clean(first.get("pin_list")).split(" ")[0], "contacts": contacts,
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/chicago.json")
    (R / "data/chicago.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                    separators=(",", ":"), ensure_ascii=False))
    named = lambda role: sum(1 for x in out if any(c[0] == role for c in x["contacts"]))
    print(f"Wrote data/chicago.json: {len(out)} projects ({len(rows)} permits) issued since {since} in {len({x['area'] for x in out})} community areas; "
          f"{named('Owner')} owner, {named('Architect')} architect, {named('General contractor')} GC, "
          f"{named('Electrical contractor')} electrical, {named('Plumbing contractor')} plumbing, {named('Expediter')} expediter")


if __name__ == "__main__":
    main()
