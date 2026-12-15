"""Pull City of Pittsburgh building permits from the Western Pennsylvania Regional Data Center into data/pittsburgh.json.

Run: python3 pull_pittsburgh.py [days]     (default 180 days back), then python3 build.py

Sources (CKAN datastore on data.wprdc.org, public, no key needed):
  PLI Permits (resource f4d1177a-...)  every permit the Department of Permits, Licenses and Inspections issues,
      updated daily, with the total project value, work type, description, council district, neighborhood,
      parcel and location. Building permits name no owner or contractor; electrical, mechanical, sprinkler
      and fire alarm permits name the contractor, so those at the same parcel are listed as trade contractors.
  Allegheny County Property Assessments (resource 65855e14-...)  each parcel's owner type and the owner's
      mailing address (the county doesn't publish owner names).

Kept: building permits (new construction and alterations/additions) with $250,000+ project value.
Rows use the shared format read by src/fl_script.js.
"""
import datetime, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

R = Path(__file__).parent
API = "https://data.wprdc.org/api/3/action/datastore_search_sql"
PERMITS = "f4d1177a-f597-4c32-8cbf-7885f56253f6"
ASSESS = "65855e14-549e-4992-b5be-d629afc676fa"
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 180
MIN_COST = 250000  # lower than most cities ($500K): Pittsburgh has few large permits
SUBS = {"ELECTRICAL": "Electrical", "MECHANICAL": "Mechanical (HVAC)", "Suppression System Permit": "Fire sprinkler",
        "Fire Alarm Permit": "Fire alarm"}
UPPER = {"LLC", "LP", "LLP", "INC", "LTD", "PC", "II", "III", "IV", "USA", "PA", "HVAC", "MEP", "PNC", "PPG", "UPMC", "CMU", "N", "S",
         "E", "W", "NE", "NW", "SE", "SW", "PO", "ADA", "ATM", "EV", "RTU", "RTUS"}


# Mailing addresses of public owners: the City-County Building, the County Courthouse, the Housing Authority.
GOV = re.compile(r"(414|436) Grant St\b|542 Forbes Ave\b|100 Ross St\b", re.I)


def sql(q):
    url = API + "?" + urllib.parse.urlencode({"sql": q})
    for attempt in range(1, 7):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "contract-connect-pull"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)["result"]["records"]
        except (urllib.error.URLError, TimeoutError, ConnectionError, KeyError) as e:
            if attempt == 6:
                raise
            wait = 10 * 2 ** (attempt - 1)
            print(f"Pittsburgh request failed ({e}); retry {attempt}/5 in {wait}s", file=sys.stderr)
            time.sleep(wait)


def clean(v):
    return " ".join(str(v or "").split())


def title(v):
    v = clean(v)
    cap = lambda w: "-".join(p.capitalize() for p in w.split("-"))
    return " ".join(w.lower() if re.fullmatch(r"\d+(ST|ND|RD|TH)", w) else w if any(c.isdigit() for c in w) else w.upper() if w.strip(".,").upper() in UPPER else cap(w)
                    for w in v.split()) if v.isupper() else v


def sentence(text):
    text = clean(text)
    if sum(c.isupper() for c in text) > 0.6 * max(1, sum(c.isalpha() for c in text)):
        text = re.sub(r"(^|[.!?;]\s+)([a-z])", lambda m: m[1] + m[2].upper(), text.lower())
        text = re.sub(r"\b(" + "|".join(w.lower() for w in UPPER if len(w) > 1) + r")\b", lambda m: m[1].upper(), text)
    return text if len(text) <= 320 else text[:317].rsplit(" ", 1)[0] + "..."


def quote(values):
    return ",".join("'" + v.replace("'", "''") + "'" for v in values)


def main():
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=DAYS)).isoformat()
    rows = sql(f'SELECT * FROM "{PERMITS}" WHERE issue_date >= \'{since}\' AND total_project_value >= {MIN_COST} '
               f"AND permit_type = 'Building & Development Application' ORDER BY issue_date DESC")
    parcels = sorted({clean(r.get("parcel_num")) for r in rows if clean(r.get("parcel_num"))})
    early = (today - datetime.timedelta(days=DAYS + 90)).isoformat()
    trades, mail = {}, {}
    for i in range(0, len(parcels), 50):  # 50 at a time: the server refuses query URLs much over 2,000 characters
        chunk = quote(parcels[i:i + 50])
        for t in sql(f'SELECT parcel_num, permit_type, contractor_name FROM "{PERMITS}" WHERE issue_date >= \'{early}\' '
                     f"AND permit_type IN ({quote(SUBS)}) AND contractor_name IS NOT NULL AND parcel_num IN ({chunk})"):
            trades.setdefault(t["parcel_num"], {}).setdefault(SUBS[t["permit_type"]], title(t["contractor_name"]))
        for a in sql(f'SELECT "PARID", "OWNERDESC", "CHANGENOTICEADDRESS1", "CHANGENOTICEADDRESS3", "CHANGENOTICEADDRESS4" '
                     f'FROM "{ASSESS}" WHERE "PARID" IN ({chunk})'):
            where = ", ".join(x for x in (title(a.get("CHANGENOTICEADDRESS1")), re.sub(r" ([A-Za-z]{2})$", lambda m: ", " + m[1].upper(), title(a.get("CHANGENOTICEADDRESS3")))) if x)
            zipc = clean(a.get("CHANGENOTICEADDRESS4"))[:5]
            mail[a["PARID"]] = (clean(a.get("OWNERDESC")), where + (" " + zipc if zipc else ""))
    out, missing = [], 0
    for r in rows:
        dist = clean(r.get("council_district"))
        if not dist.isdigit() or not 1 <= int(dist) <= 9:
            missing += 1
            continue
        parcel = clean(r.get("parcel_num"))
        odesc, where = mail.get(parcel, ("", ""))
        contacts = []
        if where:
            # The county publishes the owner's mailing address but not the name: the address stands in for it.
            contacts.append(["Owner", where, "", "Owner's mailing address from county records" + (f" ({odesc.lower()} owner)" if odesc else "")])
        desc = sentence(r.get("work_description"))
        new = clean(r.get("work_type")) == "New Construction"
        res = clean(r.get("commercial_or_residential")) == "Residential"
        units = re.search(r"\b(\d{1,4})[\s-]*(?:dwelling |residential |apartment )*units?\b", desc, re.I)
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        stories = re.search(r"\b(\d{1,2}|one|two|three|four|five|six)[\s-]*stor(?:y|ies)\b", desc, re.I)
        addr = title(clean(r.get("address")).split(",")[0])
        links = [["Allegheny County Real Estate", f"Parcel {parcel}: owner name, sales and assessment",
                  "https://www2.alleghenycounty.us/RealEstate/Search.aspx"]] if parcel else []
        out.append({
            "id": clean(r.get("permit_id")), "addr": addr, "dist": f"District {int(dist)}",
            "lat": round(float(r.get("latitude") or 0), 5), "lng": round(float(r.get("longitude") or 0), 5),
            "city": title(r.get("neighborhood")),
            "date": clean(r.get("issue_date"))[:10], "applied": "", "issued": clean(r.get("issue_date"))[:10],
            "stage": 1 if clean(r.get("status")) == "Completed" else 0, "status": clean(r.get("status")) or "Issued",
            "res": res, "kind": ["new", "New construction", 25] if new else ["amend", "Alteration or addition", 10],
            "use": "Residential" if res else "Commercial", "name": "", "desc": desc,
            "cost": round(float(r.get("total_project_value") or 0)), "sqft": 0,
            "units": int(units[1]) if units else 0,
            "stories": (words.get(stories[1].lower()) or int(stories[1])) if stories else 0,
            "scope": [], "contacts": contacts, "subs": [[t, co, ""] for t, co in trades.get(parcel, {}).items()],
            "pub": bool(GOV.match(where)),
            "links": links,
        })
    if not out:
        sys.exit("No rows came back; keeping the existing data/pittsburgh.json")
    (R / "data/pittsburgh.json").write_text(json.dumps({"pulled": today.isoformat(), "since": since, "minCost": MIN_COST, "rows": out},
                                                       separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote data/pittsburgh.json: {len(out)} building permits issued since {since} ({missing} without a council district left out); "
          f"{sum(1 for x in out if x['contacts'])} with the owner's mailing address, {sum(1 for x in out if x['subs'])} with trade contractors")


if __name__ == "__main__":
    main()
