"""Back up, and restore, what customers enter: public.profiles (email, cities and trades picked, access, saved leads).

The permit data is not backed up: every run of refresh.yml pulls it fresh. Passwords are not backed up either; after a
restore into a new project, customers sign up again (or reset their password) and their settings come back by email.

  python3 backup_profiles.py export profiles.json     write every profile to profiles.json
  python3 backup_profiles.py restore profiles.json    put each saved profile's cities, trades, access and leads back
                                                      on the account with the same email (accounts with no match are
                                                      listed and skipped)

Needs SUPABASE_URL and SUPABASE_SECRET_KEY, like push_supabase.py. .github/workflows/backup.yml runs the export every week
and keeps it encrypted (the repository is public); the README says how to decrypt a backup.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
KEY = os.environ.get("SUPABASE_SECRET_KEY", "")
FIELDS = "id,email,areas,trades,has_access,created_at,leads"


def api(method, path, body=None):
    headers = {"apikey": KEY, "Content-Type": "application/json"}
    if KEY.startswith("eyJ"):  # legacy service_role key is a JWT and also goes in Authorization
        headers["Authorization"] = "Bearer " + KEY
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


def export(out):
    rows, offset = [], 0
    while True:
        page = json.loads(api("GET", f"profiles?select={FIELDS}&order=created_at&limit=1000&offset={offset}"))
        rows += page
        if len(page) < 1000:
            break
        offset += 1000
    if not rows:
        sys.exit("No profiles came back: nothing written (a backup with no accounts would be worse than none)")
    backup = {"taken": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "project": URL, "profiles": rows}
    with open(out, "w") as f:
        json.dump(backup, f)
    leads = sum(len(r.get("leads") or {}) for r in rows)
    print(f"Backed up {len(rows)} accounts with {leads} saved leads")


def restore(src):
    saved = json.load(open(src))["profiles"]
    restored, missing = 0, []
    for p in saved:
        email = (p.get("email") or "").lower()
        if not email:
            continue
        found = json.loads(api("GET", "profiles?select=id&email=ilike." + urllib.parse.quote(email)))
        if not found:
            missing.append(email)
            continue
        body = {k: p[k] for k in ("areas", "trades", "has_access", "leads") if k in p}
        api("PATCH", "profiles?id=eq." + found[0]["id"], body)
        restored += 1
    print(f"Restored {restored} of {len(saved)} accounts")
    if missing:
        print("No account with these emails yet (they need to sign up again, then run restore once more):", ", ".join(missing))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("export", "restore"):
        sys.exit(__doc__)
    if not URL or not KEY:
        sys.exit("SUPABASE_URL / SUPABASE_SECRET_KEY not set")
    (export if sys.argv[1] == "export" else restore)(sys.argv[2])
