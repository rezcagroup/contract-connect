"""Pull San Francisco building permit filings and their contacts from DataSF into data/sf.json.

Run: python3 pull_sf.py [days]     (default 180 days back), then python3 build.py

Sources (Socrata API on data.sf.gov, no key needed; set SF_APP_TOKEN to avoid rate limits):
  i98e-djp9  Building Permits: every permit application from the day it is filed, with its status (filed, approved,
             issued, complete...), estimated cost, existing and proposed units and stories, use, and supervisor district.
  3pee-9qhc  Building Permits Contacts: the people and firms on each permit, by role (architect, engineer, contractor,
             authorized agent, permit expediter, project contact...), with the contractor's state license number.
DataSF publishes no phone numbers. A contractor's license number links to the state license lookup, which shows one.

Kept: permits filed in the window for new buildings, additions and alterations with $500,000+ estimated cost or 5+ new
homes. One row per permit (the primary address). Follow-up paperwork on an earlier permit (revisions, deferred MEP
submittals, as-builts) is left out: it isn't a new job.
"""
import json, os, re, sys, time, datetime, urllib.error, urllib.parse, urllib.request
from pathlib import Path

R = Path(__file__).parent
HOST = "https://data.sf.gov/resource/"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST, MIN_UNITS = 500000, 5
TYPES = ("new construction", "new construction wood frame", "additions alterations or repairs", "otc alterations permit")
# Contact roles, in the order the page lists them. Roles not here (payor, lessee...) are kept under their own name.
ROLES = {"architect": "Architect", "engineer": "Engineer", "designer": "Designer", "contractor": "Contractor",
         "pmt consultant/expediter": "Permit expediter", "authorized agent-others": "Authorized agent",
         "project contact": "Project contact", "lessee": "Tenant", "payor": "Fee payer", "attorney": "Attorney"}
# Descriptions that mark a follow-up filing on an earlier permit rather than a new job.
FOLLOW_UP = re.compile(r"^\s*(deferred|revision|revised|revise|to revise|addendum|to comply|comply with|reinstate|renew|"
                       r"extension|to obtain (final|cfc)|cfc\b|as.?built)", re.I)
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "PE", "II", "III", "IV", "USA", "AIA", "SE", "CA", "SF", "DBA", "JV", "HVAC"}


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
            print(f"DataSF request failed ({e}); retry {attempt}/{tries - 1} in {wait}s", file=sys.stderr)
            time.sleep(wait)


def get(dataset, **params):
    """Every row for a query, paging 20,000 at a time."""
    out, offset = [], 0
    while True:
        q = dict(params, **{"$limit": 20000, "$offset": offset, "$order": ":id"})
        req = urllib.request.Request(HOST + dataset + ".json?" + urllib.parse.urlencode(q))
        if os.environ.get("SF_APP_TOKEN"):
            req.add_header("X-App-Token", os.environ["SF_APP_TOKEN"])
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
    """Title-case names stored in all capitals or all lower case; keep LLC, AIA and the like in capitals."""
    v = clean(v)
    if v.upper().strip(".") in ("", "NONE", "N/A", "NA", "NULL", "TBD", "UNKNOWN", "OWNER", "SELF"):
        return ""
    if not (v.isupper() or v.islower()):
        return v
    return " ".join(w.upper() if w.strip(".,").upper() in UPPER else w.capitalize() for w in v.split())


def day(v):
    return (v or "")[:10]


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    types = ",".join("'" + t + "'" for t in TYPES)
    rows = get("i98e-djp9", **{"$where": f"filed_date >= '{since}' AND permit_type_definition in ({types}) AND "
                                         f"primary_address_flag = 'Y' AND (estimated_cost::number >= {MIN_COST} OR "
                                         f"revised_cost::number >= {MIN_COST} OR proposed_units - existing_units >= {MIN_UNITS})"})
    seen, permits = set(), []
    for r in sorted(rows, key=lambda r: r.get("data_as_of", ""), reverse=True):
        if r["permit_number"] not in seen and clean(r.get("supervisor_district")) and not FOLLOW_UP.search(clean(r.get("description"))):
            seen.add(r["permit_number"])
            permits.append(r)

    contacts = {}
    for part in chunks([p["permit_number"] for p in permits], 150):
        ids = ",".join("'" + i + "'" for i in part)
        for c in get("3pee-9qhc", **{"$where": f"permit_number in ({ids})"}):
            if clean(c.get("to_date")) and day(c["to_date"]) < today.isoformat():
                continue  # no longer on the permit
            person = title(" ".join(x for x in (clean(c.get("first_name")), clean(c.get("last_name"))) if x))
            firm = title(c.get("firm_name"))
            if not (person or firm):
                continue
            role = clean(c.get("role")).lower()
            addr = ", ".join(x for x in (title(c.get("firm_address") or c.get("agent_address")), title(c.get("firm_city") or c.get("city"))) if x)
            lic = clean(c.get("license1"))
            contacts.setdefault(c["permit_number"], {})[(role, firm or person)] = [
                ROLES.get(role, role.capitalize()), firm, person, lic if re.fullmatch(r"\d{5,8}", lic) else "", addr,
                clean(c.get("is_applicant")) == "Y"]

    order = list(ROLES.values())
    out = []
    for p in permits:
        cs = sorted(contacts.get(p["permit_number"], {}).values(),
                    key=lambda c: (order.index(c[0]) if c[0] in order else 99, c[1] or c[2]))
        loc = (p.get("location") or {}).get("coordinates") or [0, 0]
        cost = max(num(p.get("revised_cost")), num(p.get("estimated_cost")))
        addr = title(" ".join(clean(p.get(k)) for k in ("street_number", "street_number_suffix", "street_name", "street_suffix")))
        out.append({
            "id": p["permit_number"], "addr": addr, "dist": "District " + clean(p["supervisor_district"]),
            "hood": clean(p.get("neighborhoods_analysis_boundaries")), "zip": clean(p.get("zipcode")),
            "lat": round(num(loc[1]), 5), "lng": round(num(loc[0]), 5), "block": clean(p.get("block")), "lot": clean(p.get("lot")),
            "date": day(p.get("filed_date")), "approved": day(p.get("approved_date")), "issued": day(p.get("issued_date")),
            "completed": day(p.get("completed_date")), "status": clean(p.get("status")), "statusDate": day(p.get("status_date")),
            "type": clean(p.get("permit_type_definition")), "desc": clean(p.get("description"))[:1200],
            "cost": round(cost), "units": int(num(p.get("proposed_units"))), "exUnits": int(num(p.get("existing_units"))),
            "stories": int(num(p.get("number_of_proposed_stories")) or num(p.get("number_of_existing_stories"))),
            "use": clean(p.get("proposed_use")) or clean(p.get("existing_use")), "exUse": clean(p.get("existing_use")),
            "constr": clean(p.get("proposed_construction_type_description")), "site": clean(p.get("site_permit")) == "Y",
            "contacts": cs,
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/sf.json")
    (R / "data/sf.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                               separators=(",", ":"), ensure_ascii=False))
    named = lambda role: sum(1 for x in out if any(c[0] == role for c in x["contacts"]))
    print(f"Wrote data/sf.json: {len(out)} permits filed since {since}, {sum(1 for x in out if not x['issued'])} not yet issued; "
          f"{sum(1 for x in out if x['contacts'])} with a contact: {named('Architect')} architect, {named('Contractor')} contractor "
          f"({sum(1 for x in out if any(c[0] == 'Contractor' and c[3] for c in x['contacts']))} with a license number), "
          f"{named('Engineer')} engineer, {named('Permit expediter')} expediter")


if __name__ == "__main__":
    main()
