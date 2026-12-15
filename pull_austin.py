"""Pull Austin, TX site plans and building permits from the City of Austin Open Data portal into data/austin.json.

Run: python3 pull_austin.py [days]     (default 180 days of building permits; site plans go back 365 days), then python3 build.py

Sources (Socrata API, no key needed; set AUSTIN_APP_TOKEN to avoid rate limits):
  mavg-96ck  Site Plan Cases: the earliest public step for a commercial or multifamily project. Names the owner and the
             applicant (usually the civil engineer), each with a phone number. No size or cost.
  3syk-w9eu  Issued Construction Permits: building permits (BP) with valuation, floor area, units and floors, the general
             contractor with phone, and the electrical, mechanical and plumbing permits (EP, MP, PP) with each trade
             contractor. Trade permits share the building permit's number ("2026-012345 BP" / "2026-012345 EP").

One project per property (TCAD id): a building permit on a property with an earlier site plan carries the site plan's
owner and engineer. Site plans with no building permit yet are the early leads.
"""
import json, os, re, sys, time, datetime, urllib.error, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

R = Path(__file__).parent
HOST = "https://data.austintexas.gov/resource/"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
SP_DAYS = 365          # site plans filed in the last year are early leads
SP_LOOKBACK = 5 * 365  # a building permit is matched to a site plan on its property filed up to 5 years earlier
MIN_COST, MIN_SQFT, MIN_UNITS = 500000, 5000, 5
# Site plan work types that mean a building or a site being built out (not extensions, boat docks, utility lines...).
SP_WORK = ("Consolidated", "Bldg/Prkg,Clring,Cut/Fill,Spoil Disposal")
BP_WORK = ("New", "Addition", "Addition and Remodel", "Remodel", "Shell")
TRADE = {"EP": "Electrical", "MP": "Mechanical (HVAC)", "PP": "Plumbing"}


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
            print(f"Austin Open Data request failed ({e}); retry {attempt}/{tries - 1} in {wait}s", file=sys.stderr)
            time.sleep(wait)


def get(dataset, **params):
    """Every row for a query, paging 20,000 at a time."""
    out, offset = [], 0
    while True:
        q = dict(params, **{"$limit": 20000, "$offset": offset, "$order": ":id"})
        req = urllib.request.Request(HOST + dataset + ".json?" + urllib.parse.urlencode(q))
        if os.environ.get("AUSTIN_APP_TOKEN"):
            req.add_header("X-App-Token", os.environ["AUSTIN_APP_TOKEN"])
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


UPPER = {"LLC", "LP", "LLP", "PLLC", "INC", "LTD", "PC", "PA", "PE", "II", "III", "IV", "USA", "TX", "HOA", "ISD", "DBA", "MUD", "CO"}


def title(v):
    """Title-case names the city stores in capitals ("KIM & KIM PROPERTIES LLC" -> "Kim & Kim Properties LLC").
    Also drops the city's account markers ("***MAIN***", "(MAIN)") from company names."""
    v = clean(re.sub(r"\s*(\(\s*MAIN\s*\)|\*+\s*MAIN\s*\*+)\s*$", "", clean(v), flags=re.I)).strip(" -")
    if v.upper().strip(".") in ("NONE", "N/A", "NA", "NULL", "TBD", "UNKNOWN", "SELF", "OWNER", "0"):
        return ""
    if not (v.isupper() or v.islower()):
        return v
    return " ".join(w.upper() if w.strip(".,").upper() in UPPER else w.capitalize() for w in v.split())


def phone(v):
    d = "".join(c for c in str(v or "") if c.isdigit())[-10:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 and d[0] not in "01" and len(set(d)) > 2 else ""


def day(v):
    return (v or "")[:10]


def link(r):
    v = r.get("link")
    return clean(v.get("url") if isinstance(v, dict) else v)


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def district(v):
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return ""
    return f"District {n}" if 1 <= n <= 10 else ""


def case_name(s):
    """The site plan's name without references to other cases ("Walnut Creek (W/R SP-2021-0075B)" -> "Walnut Creek")."""
    return clean(re.sub(r"\s*[\(\[][^)\]]*\b(SP|SPC|C8|C14)-\d[^)\]]*[\)\]]", "", clean(s.get("case_name")))) or clean(s.get("case_name"))


def addr_sp(r):
    return title(" ".join(clean(r.get(k)) for k in ("street_number", "street_prefix", "street_name", "street_type")))


def bp_sqft(b):
    return num(b.get("total_new_add_sqft")) or num(b.get("remodel_repair_sqft"))


def group_cost(g):
    """A project's stated cost from its building permits. Valuations under $1,000 are placeholders ("1", "2"). The city
    often puts one figure on every permit of a project: either the whole project's cost repeated on each phase (two
    phases of 26,839 and 7,451 sq ft, both $23,899,293) or a round placeholder ($1,000,000 on each of 8 permits for a
    640,000 sq ft apartment complex). A value repeated on permits of different sizes is counted once, and if it is then
    under $75 a sq ft of the project's floor area it is no real cost: 0 here, so the page estimates from floor area.
    Identical values on identical sizes (a row of matching townhouses) still add up."""
    by_value = {}
    for b in g:
        v = num(b.get("total_job_valuation"))
        if v >= 1000:
            by_value.setdefault(v, []).append(bp_sqft(b))
    total, repeated = 0.0, False
    for v, sizes in by_value.items():
        if len(sizes) > 1 and len(set(sizes)) > 1:
            total += v
            repeated = True
        else:
            total += v * len(sizes)
    area = sum(bp_sqft(b) for b in g)
    return 0 if repeated and area and total < 75 * area else round(total)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    sp_since = (today - datetime.timedelta(days=SP_DAYS)).isoformat()
    sp_back = (today - datetime.timedelta(days=DAYS + SP_LOOKBACK)).isoformat()
    works = ",".join("'" + w + "'" for w in SP_WORK)

    # Building permits issued in the window that pass the size cut.
    bps = get("3syk-w9eu", **{"$where": f"permittype = 'BP' AND issue_date >= '{since}' AND work_class in "
                                        f"({','.join(repr(w) for w in BP_WORK)}) AND (total_job_valuation >= {MIN_COST} OR "
                                        f"total_new_add_sqft >= {MIN_SQFT} OR housing_units >= {MIN_UNITS})"})
    bps = [b for b in bps if district(b.get("council_district"))]
    # Trade permits for those jobs: same permit number with EP / MP / PP in place of BP.
    bases = sorted({clean(b["permit_number"]).rsplit(" ", 1)[0] for b in bps})
    trades = []
    for part in chunks(bases, 150):
        ors = " OR ".join(f"starts_with(permit_number, '{b} ')" for b in part)
        trades += get("3syk-w9eu", **{"$select": "permit_number,permittype,contractor_company_name,contractor_full_name,contractor_phone,issue_date",
                                      "$where": f"permittype in ('EP','MP','PP') AND ({ors})"})
    # Site plans: the last year's are leads on their own; older ones are matched to building permits by property.
    sps = get("mavg-96ck", **{"$where": f"case_type = 'Site Plan' AND work in ({works}) AND application_start_date >= '{sp_back}'"})
    sps = [s for s in sps if district(s.get("council_district"))]

    sp_by_tcad = {}
    for s in sorted(sps, key=lambda s: s.get("application_start_date", "")):
        if clean(s.get("tcad_id")):
            sp_by_tcad[clean(s["tcad_id"])] = s  # latest site plan on the property wins

    subs = {}
    for t in sorted(trades, key=lambda t: t.get("issue_date", "")):
        base = clean(t["permit_number"]).rsplit(" ", 1)[0]
        co = title(t.get("contractor_company_name"))
        if co:
            subs.setdefault(base, {})[t["permittype"]] = [TRADE[t["permittype"]], co, title(t.get("contractor_full_name")), phone(t.get("contractor_phone"))]

    # Group building permits by property (several buildings or phases of one project), else by master permit.
    groups = {}
    for b in bps:
        key = clean(b.get("tcad_id")) or "m" + clean(b.get("masterpermitnum") or b.get("project_id"))
        groups.setdefault(key, []).append(b)

    def sp_part(s):
        return {
            "num": clean(s.get("permit_number")) or clean(s.get("folderrsn")), "name": case_name(s),
            "status": clean(s.get("status")), "filed": day(s.get("application_start_date")), "approved": day(s.get("approval_date")),
            "statusDate": day(s.get("status_date")), "type": clean(s.get("sub_type")), "manager": title(s.get("case_manager")),
            "link": link(s), "desc": clean(s.get("description_of_work")), "use": clean(s.get("proposed_land_use")),
            "zoning": clean(s.get("existing_zoning")), "acres": round(num(s.get("gross_site_area_acres")), 2),
            "smart": clean(s.get("smart_housing")) == "Yes",
        }

    def owner_of(s):
        return [title(s.get("owner_organization_name")), title(s.get("owner_fullname")), phone(s.get("owner_phone1"))]

    def eng_of(s):
        return [title(s.get("applicant_organization_name")), title(s.get("applicant_fullname")), phone(s.get("applicant_phone1"))]

    out, used_sp = [], set()
    for key, g in groups.items():
        g.sort(key=lambda b: (b.get("issue_date", ""), b["permit_number"]))
        first, last = g[0], g[-1]
        gcs = Counter((title(b.get("contractor_company_name")), title(b.get("contractor_full_name")), phone(b.get("contractor_phone")))
                      for b in g if clean(b.get("contractor_company_name")))
        gc = list(gcs.most_common(1)[0][0]) if gcs else 0
        app = next(([title(b.get("applicant_org")), title(b.get("applicant_full_name")), phone(b.get("applicant_phone"))]
                    for b in g if clean(b.get("applicant_org")) or clean(b.get("applicant_full_name"))), 0)
        sb = {}
        for b in g:
            sb.update(subs.get(clean(b["permit_number"]).rsplit(" ", 1)[0], {}))
        s = sp_by_tcad.get(clean(first.get("tcad_id")))
        if s and day(s.get("application_start_date")) > day(first.get("applieddate")) and day(first.get("applieddate")):
            s = None  # a site plan filed after the permit was applied for is a different project
        if s:
            used_sp.add(s["folderrsn"])
        loc = next(((round(num(b["latitude"]), 5), round(num(b["longitude"]), 5)) for b in g if num(b.get("latitude"))), None)
        if not loc and s and num(s.get("latitude")):
            loc = (round(num(s["latitude"]), 5), round(num(s["longitude"]), 5))
        statuses = {clean(b.get("status_current")) for b in g}
        out.append({
            "id": clean(first["permit_number"]).rsplit(" ", 1)[0], "src": "bp",
            "name": (s and case_name(s)) or "",
            "addr": title(first.get("permit_location") or first.get("original_address1")),
            "dist": district(first.get("council_district")), "zip": clean(first.get("original_zip"))[:5],
            "lat": loc[0] if loc else 0, "lng": loc[1] if loc else 0, "tcad": clean(first.get("tcad_id")),
            "date": day(last.get("issue_date")), "applied": day(first.get("applieddate")), "issued": day(first.get("issue_date")),
            "cls": clean(first.get("permit_class_mapped")), "use": re.sub(r"^[CR]-\s*\d+\s*", "", clean(first.get("permit_class"))),
            "work": clean(first.get("work_class")),
            "desc": " / ".join(dict.fromkeys(clean(b.get("description")) for b in g if clean(b.get("description"))))[:1200],
            "status": "Final" if statuses == {"Final"} else "Active" if "Active" in statuses else sorted(statuses)[0] if statuses else "",
            "cost": group_cost(g),
            "sqft": round(sum(num(b.get("total_new_add_sqft")) or num(b.get("remodel_repair_sqft")) for b in g)),
            # Housing units only mean homes on residential building classes ("Five or More Family Bldgs", "Two Family"...).
            "units": int(sum(num(b.get("housing_units")) for b in g if re.search(r"Family|Dwelling|Apartment|Townho", clean(b.get("permit_class")), re.I))),
            "floors": int(max(num(b.get("number_of_floors")) for b in g)),
            "nbp": len(g), "bpLink": link(first), "co": any(clean(b.get("certificate_of_occupancy")) == "Yes" for b in g),
            "gc": gc, "app": app, "subs": list(sb.values()),
            "owner": owner_of(s) if s else 0, "eng": eng_of(s) if s else 0, "sp": sp_part(s) if s else 0,
        })

    # Site plans filed in the last year that have no building permit yet: the earliest leads.
    for s in sps:
        if s["folderrsn"] in used_sp or day(s.get("application_start_date")) < sp_since:
            continue
        p = sp_part(s)
        if re.search(r"\btest\b", p["name"], re.I) and re.search(r"\b(sp|timeline)\b", p["name"], re.I):
            continue  # the city's own test records ("SP Timeline Test 3")
        out.append({
            "id": p["num"], "src": "sp", "name": p["name"], "addr": addr_sp(s),
            "dist": district(s.get("council_district")), "zip": clean(s.get("zip_code"))[:5],
            "lat": round(num(s.get("latitude")), 5), "lng": round(num(s.get("longitude")), 5), "tcad": clean(s.get("tcad_id")),
            "date": p["filed"], "applied": p["filed"], "issued": "", "cls": "", "use": p["use"], "work": clean(s.get("work")),
            "desc": p["desc"][:1200], "status": p["status"], "cost": 0, "sqft": 0,
            "units": int(num(s.get("proposed_no_of_units"))), "floors": 0, "nbp": 0, "bpLink": "", "co": False,
            "gc": 0, "app": 0, "subs": [], "owner": owner_of(s), "eng": eng_of(s), "sp": p,
        })

    out.sort(key=lambda x: x["date"], reverse=True)
    if not out:
        sys.exit("No rows came back; keeping the existing data/austin.json")
    (R / "data/austin.json").write_text(json.dumps(
        {"pulled": today.isoformat(), "since": since, "spSince": sp_since, "minCost": MIN_COST, "rows": out},
        separators=(",", ":"), ensure_ascii=False))
    bp = [x for x in out if x["src"] == "bp"]
    print(f"Wrote data/austin.json: {len(bp)} permitted projects since {since} ({sum(1 for x in bp if x['sp'])} matched to a site plan, "
          f"{sum(1 for x in bp if x['gc'] and x['gc'][2])} with a GC phone, {sum(1 for x in bp if x['subs'])} with trade subs), "
          f"{len(out) - len(bp)} site plans since {sp_since} with no building permit yet "
          f"({sum(1 for x in out if x['src'] == 'sp' and (x['owner'][2] or x['eng'][2]))} with a phone)")


if __name__ == "__main__":
    main()
