"""Upload every region's data (NYC, Austin, San Francisco, Chicago, Nashville, Los Angeles, Seattle, Miami-Dade, Orlando, Raleigh, San Antonio, Las Vegas, Boston, Mesa, New Orleans, Pittsburgh, Cincinnati, Baton Rouge, Denver, Fort Worth, Louisville, Columbus, Minneapolis, Westchester) to Supabase, where signed-in users can read only the areas they picked.

Run after pull_westchester.py / pull_nyc.py / pull_austin.py / pull_sf.py / pull_chicago.py / pull_nashville.py / pull_la.py / pull_seattle.py / pull_miami.py / pull_orlando.py / pull_raleigh.py / pull_sanantonio.py / pull_lasvegas.py / pull_boston.py / pull_mesa.py / pull_neworleans.py / pull_pittsburgh.py / pull_cincinnati.py / pull_batonrouge.py / pull_denver.py / pull_fortworth.py / pull_louisville.py / pull_columbus.py / pull_minneapolis.py:  python3 push_supabase.py
Regions listed in "hidden_regions" in site_config.json are skipped: their rows already in Supabase are left as they are.
Needs two environment variables (in GitHub they are repository secrets):
  SUPABASE_URL         e.g. https://abcd1234.supabase.co
  SUPABASE_SECRET_KEY  the project's secret key (sb_secret_...) or legacy service_role key. Never put it in the page.
Without them it prints a note and exits without error, so the rest of the daily job still runs.

Tables (see supabase/schema.sql):
  projects   one row per referral / filing / project: region, id, area ('wc:<town>', 'nyc:<borough>' or
             'atx:District <n>', 'sf:District <n>', 'chi:<community area>', 'nash:District <n>', 'la:District <n>', 'sea:District <n>', 'mia:District <n>', 'orl:District <n>', 'ral:<planning area>', 'sa:District <n>', 'lv:Ward <n>', 'mesa:District <n>', 'nola:District <letter>', 'pgh:District <n>', 'cin:<neighborhood>', 'btr:District <n>', 'den:District <n>', 'ftw:District <n> or Not yet mapped', 'lou:District <n>', 'cbus:District <n>', 'mpls:Ward <n>', 'bos:<neighborhood>'), payload
  area_info  town contacts, keyed by area
  meta       each region's pull info (all but Westchester), and the list of areas with project counts for the area picker
Each run stamps its rows with a run id, then deletes rows of that region left over from older runs.
"""
import json, os, sys, time, urllib.request, urllib.error, urllib.parse
from pathlib import Path

R = Path(__file__).parent
URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
KEY = os.environ.get("SUPABASE_SECRET_KEY", "")
RUN = time.strftime("%Y%m%d%H%M%S", time.gmtime())
HIDDEN = set(json.loads((R / "site_config.json").read_text()).get("hidden_regions", []))
BATCH = 500


def load(name, default):
    p = R / "data" / name
    return json.loads(p.read_text()) if p.exists() else default


def api(method, path, body=None, prefer=None):
    headers = {"apikey": KEY, "Content-Type": "application/json"}
    if KEY.startswith("eyJ"):  # legacy service_role key is a JWT and also goes in Authorization
        headers["Authorization"] = "Bearer " + KEY
    if prefer:
        headers["Prefer"] = prefer
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(4):
        req = urllib.request.Request(f"{URL}/rest/v1/{path}", data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 3:
                sys.exit(f"Supabase {method} {path.split('?')[0]} failed: {e.code} {e.read().decode()[:400]}")
        except urllib.error.URLError as e:
            if attempt == 3:
                sys.exit(f"Supabase unreachable: {e}")
        time.sleep(2 ** attempt * 3)


def upsert(table, rows, conflict):
    for i in range(0, len(rows), BATCH):
        api("POST", f"{table}?on_conflict={conflict}", rows[i:i + BATCH], "resolution=merge-duplicates,return=minimal")


def westchester():
    rows = load("data.json", [])
    if not rows:
        print("Westchester: no rows in data/data.json, skipped")
        return [], {}
    ev, att, team, permits = load("ev.json", {}), load("att.json", {}), load("team.json", {}), load("permits.json", {})
    contacts = load("contacts.json", {})
    projects = []
    for r in rows:
        fid, town = r[0], r[3]
        payload = {"r": r}
        for k, src in (("ev", ev), ("att", att), ("team", team), ("permit", permits)):
            if fid in src:
                payload[k] = src[fid]
        projects.append({"region": "wc", "id": fid, "area": "wc:" + town, "payload": payload, "run": RUN})
    upsert("projects", projects, "region,id")
    api("DELETE", f"projects?region=eq.wc&run=neq.{RUN}")
    info = [{"area": "wc:" + t, "payload": c, "run": RUN} for t, c in contacts.items()]
    if info:
        upsert("area_info", info, "area")
        api("DELETE", f"area_info?area=like.wc:*&run=neq.{RUN}")
    counts = {}
    for r in rows:
        counts[r[3]] = counts.get(r[3], 0) + 1
    print(f"Westchester: {len(projects)} projects in {len(counts)} towns, {len(info)} town contact entries")
    return projects, counts


def kept_live(region, src, file, label):
    """True when data/<file> is older than what Supabase already holds for the region: this run's pull failed, so the
    file is an old local copy (pulled data is no longer committed to the repo). Uploading it would replace fresher data, so the
    region is left as it is (its page warns if the data gets more than 3 days old)."""
    live = json.loads(api("GET", f"meta?select=payload&key=eq.{region}") or b"[]")
    live_pulled = (live[0]["payload"] or {}).get("pulled", "") if live else ""
    if live_pulled and src.get("pulled", "") < live_pulled:
        print(f"{label}: data/{file} is from {src.get('pulled') or 'an unknown date'}, older than the {live_pulled} data "
              f"already uploaded (its pull failed this run?): kept the uploaded data")
        return True
    return False


def live_counts(region):
    """{area name: projects} from what Supabase holds for the region, for the area list when the region is kept as it is."""
    counts, offset = {}, 0
    while True:
        page = json.loads(api("GET", f"projects?select=area&region=eq.{region}&order=id&limit=1000&offset={offset}") or b"[]")
        for r in page:
            name = r["area"].split(":", 1)[1]
            counts[name] = counts.get(name, 0) + 1
        if len(page) < 1000:
            return counts
        offset += 1000


def shrunk(region, n, label):
    """True when this run's pull has far fewer rows than Supabase holds for the region (under 80%; day to day a region moves about 1%), which is how a source
    that answers with partial results looks (NYC Open Data did on 5 Dec 2026: 2,858 filings for the usual 4,150). The
    region keeps its uploaded data and the run shows a warning; its page warns users once the data is more than 3 days old.
    Set ALLOW_SHRINK=1 to upload a smaller pull on purpose."""
    live = sum(live_counts(region).values())
    if live >= 50 and n < 0.8 * live and not os.environ.get("ALLOW_SHRINK"):
        print(f"::warning title={label} data kept::{label}: this pull has {n} rows, under 80% of the {live} already uploaded; "
              f"kept the uploaded data (set ALLOW_SHRINK=1 to upload it anyway)")
        return True
    return False


def nyc():
    src = load("nyc.json", {})
    rows = src.get("rows", [])
    if not rows:
        print("NYC: no rows in data/nyc.json, skipped")
        return live_counts("nyc")
    if kept_live("nyc", src, "nyc.json", "NYC") or shrunk("nyc", len(rows), "NYC"):
        return live_counts("nyc")
    projects = [{"region": "nyc", "id": r[0], "area": "nyc:" + r[4], "payload": r, "run": RUN} for r in rows]
    upsert("projects", projects, "region,id")
    api("DELETE", f"projects?region=eq.nyc&run=neq.{RUN}")
    upsert("meta", [{"key": "nyc", "payload": {k: v for k, v in src.items() if k != "rows"}}], "key")
    counts = {}
    for r in rows:
        counts[r[4]] = counts.get(r[4], 0) + 1
    print(f"NYC: {len(projects)} filings in {len(counts)} boroughs")
    return counts


def districts(region, file, label, key="dist"):
    """Austin, San Francisco and Chicago: one row per project, keyed by its district or community area (row[key]);
    pull info goes to meta under the region."""
    src = load(file, {})
    rows = src.get("rows", [])
    if not rows:
        print(f"{label}: no rows in data/{file}, skipped")
        return live_counts(region)
    if kept_live(region, src, file, label) or shrunk(region, len({r["id"] for r in rows}), label):
        return live_counts(region)
    seen, projects = set(), []
    for r in rows:  # one row per permit: Supabase refuses a batch that names the same (region, id) twice
        if r["id"] not in seen:
            seen.add(r["id"])
            projects.append({"region": region, "id": r["id"], "area": region + ":" + r[key], "payload": r, "run": RUN})
    if len(projects) < len(rows):
        print(f"{label}: {len(rows) - len(projects)} repeated permit numbers in data/{file} skipped")
    upsert("projects", projects, "region,id")
    api("DELETE", f"projects?region=eq.{region}&run=neq.{RUN}")
    upsert("meta", [{"key": region, "payload": {k: v for k, v in src.items() if k != "rows"}}], "key")
    counts = {}
    for r in rows:
        counts[r[key]] = counts.get(r[key], 0) + 1
    print(f"{label}: {len(projects)} projects in {len(counts)} areas")
    return counts


def main():
    if not URL or not KEY:
        print("SUPABASE_URL / SUPABASE_SECRET_KEY not set: nothing uploaded")
        return
    _, wc_counts = westchester() if "wc" not in HIDDEN else ([], {})
    nyc_counts = nyc() if "nyc" not in HIDDEN else {}
    atx_counts = districts("atx", "austin.json", "Austin") if "atx" not in HIDDEN else {}
    sf_counts = districts("sf", "sf.json", "San Francisco") if "sf" not in HIDDEN else {}
    chi_counts = districts("chi", "chicago.json", "Chicago", key="area") if "chi" not in HIDDEN else {}
    nash_counts = districts("nash", "nashville.json", "Nashville") if "nash" not in HIDDEN else {}
    la_counts = districts("la", "la.json", "Los Angeles") if "la" not in HIDDEN else {}
    sea_counts = districts("sea", "seattle.json", "Seattle") if "sea" not in HIDDEN else {}
    mia_counts = districts("mia", "miami.json", "Miami-Dade") if "mia" not in HIDDEN else {}
    orl_counts = districts("orl", "orlando.json", "Orlando") if "orl" not in HIDDEN else {}
    ral_counts = districts("ral", "raleigh.json", "Raleigh") if "ral" not in HIDDEN else {}
    sa_counts = districts("sa", "sanantonio.json", "San Antonio") if "sa" not in HIDDEN else {}
    lv_counts = districts("lv", "lasvegas.json", "Las Vegas") if "lv" not in HIDDEN else {}
    bos_counts = districts("bos", "boston.json", "Boston") if "bos" not in HIDDEN else {}
    mesa_counts = districts("mesa", "mesa.json", "Mesa") if "mesa" not in HIDDEN else {}
    nola_counts = districts("nola", "neworleans.json", "New Orleans") if "nola" not in HIDDEN else {}
    pgh_counts = districts("pgh", "pittsburgh.json", "Pittsburgh") if "pgh" not in HIDDEN else {}
    cin_counts = districts("cin", "cincinnati.json", "Cincinnati") if "cin" not in HIDDEN else {}
    btr_counts = districts("btr", "batonrouge.json", "Baton Rouge") if "btr" not in HIDDEN else {}
    den_counts = districts("den", "denver.json", "Denver") if "den" not in HIDDEN else {}
    ftw_counts = districts("ftw", "fortworth.json", "Fort Worth") if "ftw" not in HIDDEN else {}
    lou_counts = districts("lou", "louisville.json", "Louisville") if "lou" not in HIDDEN else {}
    cbus_counts = districts("cbus", "columbus.json", "Columbus") if "cbus" not in HIDDEN else {}
    mpls_counts = districts("mpls", "minneapolis.json", "Minneapolis") if "mpls" not in HIDDEN else {}
    # The area picker's list: every area on the county map (43 areas covering all 45 municipalities), so people can
    # pick a town before its next project is filed. Towns with no current projects show 0.
    towns = sorted(set(wc_counts) | set(load("contacts.json", {})) | set(load("shapes.json", {}).get("wc", {})))
    boros = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]
    dists = [f"District {n}" for n in range(1, 11)]
    areas = {
        "wc": [{"area": "wc:" + t, "name": t, "count": wc_counts.get(t, 0)} for t in towns],
        "nyc": [{"area": "nyc:" + b, "name": b, "count": nyc_counts.get(b, 0)} for b in boros],
        "atx": [{"area": "atx:" + d, "name": d, "count": atx_counts.get(d, 0)} for d in dists],
        "sf": [{"area": "sf:" + d, "name": d, "count": sf_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 12))],
        # All 77 community areas from the map, so people can pick one before its next permit.
        "nash": [{"area": "nash:" + d, "name": d, "count": nash_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 36))],
        "la": [{"area": "la:" + d, "name": d, "count": la_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 16))],
        "sea": [{"area": "sea:" + d, "name": d, "count": sea_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 8))],
        "mia": [{"area": "mia:" + d, "name": d, "count": mia_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 14))],
        "orl": [{"area": "orl:" + d, "name": d, "count": orl_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 7))],
        "ral": [{"area": "ral:" + a, "name": a, "count": ral_counts.get(a, 0)} for a in sorted(set(ral_counts) | set(load("shapes.json", {}).get("ral", {})))],
        "sa": [{"area": "sa:" + d, "name": d, "count": sa_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 11))],
        "lv": [{"area": "lv:" + d, "name": d, "count": lv_counts.get(d, 0)} for d in (f"Ward {n}" for n in range(1, 7))],
        "bos": [{"area": "bos:" + a, "name": a, "count": bos_counts.get(a, 0)} for a in sorted(set(bos_counts) | set(load("shapes.json", {}).get("bos", {})))],
        "mesa": [{"area": "mesa:" + d, "name": d, "count": mesa_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 7))],
        "nola": [{"area": "nola:" + d, "name": d, "count": nola_counts.get(d, 0)} for d in (f"District {c}" for c in "ABCDE")],
        "pgh": [{"area": "pgh:" + d, "name": d, "count": pgh_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 10))],
        "cin": [{"area": "cin:" + a, "name": a, "count": cin_counts.get(a, 0)} for a in sorted(set(cin_counts) | set(load("shapes.json", {}).get("cin", {})))],
        "btr": [{"area": "btr:" + d, "name": d, "count": btr_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 13))],
        "den": [{"area": "den:" + d, "name": d, "count": den_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 12))],
        # Fort Worth's council seats are 2 to 11 (the mayor holds 1); "Not yet mapped" holds projects with no address yet.
        "ftw": [{"area": "ftw:" + d, "name": d, "count": ftw_counts.get(d, 0)} for d in [f"District {n}" for n in range(2, 12)] + ["Not yet mapped"]],
        "lou": [{"area": "lou:" + d, "name": d, "count": lou_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 27))],
        "cbus": [{"area": "cbus:" + d, "name": d, "count": cbus_counts.get(d, 0)} for d in (f"District {n}" for n in range(1, 10))],
        "mpls": [{"area": "mpls:" + d, "name": d, "count": mpls_counts.get(d, 0)} for d in (f"Ward {n}" for n in range(1, 14))],
        "chi": [{"area": "chi:" + a, "name": a, "count": chi_counts.get(a, 0)} for a in sorted(set(chi_counts) | set(load("shapes.json", {}).get("chi", {})))],
    }
    if wc_counts or nyc_counts or atx_counts or sf_counts or chi_counts or nash_counts or la_counts or sea_counts or mia_counts or orl_counts or ral_counts or sa_counts or lv_counts or bos_counts or mesa_counts or nola_counts or pgh_counts or cin_counts or btr_counts or den_counts or ftw_counts or lou_counts or cbus_counts or mpls_counts:
        upsert("meta", [{"key": "areas", "payload": areas}], "key")
    print("Uploaded to", urllib.parse.urlparse(URL).netloc)


if __name__ == "__main__":
    main()
