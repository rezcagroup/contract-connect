"""Build the Contract Connect site from src/. Run: python3 build.py [--site DIR]
(--site also copies the pages to publish into DIR; the daily GitHub job publishes that folder)

Pages (written to the repo root and published by the daily GitHub job; a new page must also be added to the
"pages" list at the bottom of this file):
  index.html        public landing page
  login.html        sign up, log in, password reset
  areas.html        pick towns, boroughs and districts
  westchester.html  Westchester app (County Planning Board referrals)
  nyc.html          NYC app (Department of Buildings filings)
  austin.html       Austin app (site plans and building permits)
  sf.html           San Francisco app (Department of Building Inspection filings)
  chicago.html      Chicago app (Department of Buildings permits)
  nashville.html    Nashville app (Metro Codes permit applications and permits)
  la.html           Los Angeles app (LADBS permit submissions)
  seattle.html      Seattle app (SDCI building permits and land use applications)

Regions listed in "hidden_regions" in site_config.json are not built or published, and drop out of the menus.
  privacy.html, terms.html, accessibility.html   legal pages (contact email from site_config.json)
  404.html          page-not-found, served by GitHub Pages for any missing address
  cc.js, cc.css     shared sign-in code and styles
  ccmap.js          the outline map both apps use (shapes from data/shapes.json, see pull_shapes.py)

No project data goes into these files. The app pages load it after sign-in from Supabase, which returns only the
areas the user picked (see supabase/schema.sql and push_supabase.py). Supabase settings come from site_config.json.
"""
import base64, hashlib, json, re, shutil, sys
from pathlib import Path
R = Path(__file__).parent
SRC = R / "src"
# Fonts are self-hosted in assets/fonts (declared in cc.css); no request goes to a font CDN. Preload the main face.
FONTS = '<link rel="preload" href="assets/fonts/instrument-sans.woff2" as="font" type="font/woff2" crossorigin>\n'
# Theme before first paint (no flash of the wrong theme on refresh). Login and area pages get it through CC_HEAD.
THEME = ('<script>(function(d){var t;try{t=localStorage.getItem("cc-theme")}catch(e){}'
         'd.dataset.theme=t==="light"?"light":"dark"})(document.documentElement)</script>\n')
SB = '<script src="https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2"></script>\n<script src="cc.js"></script>\n'
ICONS = ('<link rel="icon" type="image/png" sizes="32x32" href="assets/favicon-32.png">\n'
         '<link rel="icon" type="image/png" sizes="192x192" href="assets/favicon-192.png">\n'
         '<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">\n<meta name="theme-color" content="#0b0c0f">\n')
SITE = "https://rezcagroup.github.io/contract-connect/"
# Link previews (texts, Slack, social posts) for the landing page.
SHARE = ('<meta property="og:type" content="website">\n<meta property="og:site_name" content="Contract Connect">\n'
         '<meta property="og:title" content="Contract Connect: find the job before everyone else bids it">\n'
         '<meta property="og:description" content="Early private construction leads for New York City, Los Angeles, Chicago, San Francisco, Seattle, Austin and Nashville, sized for your trade, with who to call.">\n'
         f'<meta property="og:url" content="{SITE}">\n<meta property="og:image" content="{SITE}assets/og-image.png">\n'
         '<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
         '<meta name="twitter:card" content="summary_large_image">\n')
CC_HEAD = THEME + ICONS + FONTS + '<link rel="stylesheet" href="cc.css">\n' + SB
# Landing and legal pages: same look, no sign-in code.
SITE_HEAD = THEME + ICONS + FONTS + '<link rel="stylesheet" href="cc.css">\n'


VERSIONS = {}  # shared file -> short hash of its contents, so pages ask for the matching copy after an update


def write(out, text):
    if out.endswith(".html"):
        # Browsers keep cc.js, cc.css and ccmap.js for up to 10 minutes (GitHub Pages caching). A version tag that changes
        # with the file makes them fetch the new copy as soon as a page from a new build loads.
        for name, v in VERSIONS.items():
            text = re.sub(r'((?:src|href)="' + re.escape(name) + r')"', r'\1?v=' + v + '"', text)
    else:
        VERSIONS[out] = hashlib.sha1(text.encode()).hexdigest()[:10]
    (R / out).write_text(text)
    print("Built", out, len(text), "bytes")


SHAPES = json.loads((R / "data" / "shapes.json").read_text()) if (R / "data" / "shapes.json").exists() else {}


def app(out, title, body, script, region, swaps):
    """An app page: the old page's markup and styles, with its script wrapped to run once CC.boot has the user's data."""
    js = (SRC / script).read_text()
    for old, new in swaps:
        assert old in js, f"{script}: expected {old!r}"
        js = js.replace(old, new)
    body_html = (SRC / body).read_text()
    if "__PULLED__" in body_html:
        body_html = body_html.replace("__PULLED__", re.search(r'const PULLED = "([^"]*)";', js).group(1))
    head = (SRC / "head.html").read_text().replace("Westchester Construction Lead Machine", title)
    head += ICONS + FONTS + '<link rel="stylesheet" href="cc.css">\n' + SB + '<script src="ccmap.js"></script>\n'
    # Town / borough outlines for the map (public boundary data, not project data).
    head += '<script>window.CC_SHAPES=' + json.dumps(SHAPES.get(region, {}), separators=(',', ':')) + ';</script>\n'
    write(out, head + (SRC / "css.txt").read_text() + "\n</head>\n" + body_html
          + f"<script>\nCC.boot('{region}', function(D){{\n" + js + "\n});\n</script>\n</body>\n</html>\n")


cfg = json.loads((R / "site_config.json").read_text())
APPS = {"nyc": "nyc.html", "atx": "austin.html", "sf": "sf.html", "chi": "chicago.html", "nash": "nashville.html", "la": "la.html", "sea": "seattle.html", "wc": "westchester.html"}
HIDDEN = [r for r in cfg.get("hidden_regions", []) if r in APPS]
if len(HIDDEN) == len(APPS):
    raise SystemExit("site_config.json hides every region; leave at least one out of hidden_regions.")
url, key = cfg.get("supabase_url", "").strip(), cfg.get("supabase_publishable_key", "").strip()
def is_secret(k):
    if k.startswith("sb_secret_"):
        return True
    if k.startswith("eyJ") and k.count(".") == 2:  # legacy key: a JWT whose payload names its role
        try:
            part = k.split(".")[1]
            return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("role") == "service_role"
        except ValueError:
            return False
    return False


# Business contact for the footer and legal pages. Fill "contact_email" in site_config.json.
contact = cfg.get("contact_email", "").strip()
if contact and not re.fullmatch(r"[^@\s<>\"']+@[^@\s<>\"']+\.[a-z]{2,}", contact, re.I):
    raise SystemExit(f"site_config.json contact_email doesn't look like an email: {contact!r}")
CONTACT_LINK = (f'<a href="mailto:{contact}">{contact}</a>' if contact
                else '<span class="cc-todo">our contact email (coming soon)</span>')
if not contact:
    print("Note: site_config.json has no contact_email yet; legal pages and the footer show a placeholder.")
HEADER = (SRC / "site_header.html").read_text()
FOOTER = (SRC / "site_footer.html").read_text()


def site_page(text, extra_head=""):
    """Landing and legal pages: shared head, header and footer, contact filled in."""
    text = text.replace("<!--SITE_HEAD-->", SITE_HEAD + extra_head).replace("<!--SITE_HEADER-->", HEADER).replace("<!--SITE_FOOTER-->", FOOTER)
    return text.replace("__CONTACT_LINK__", CONTACT_LINK)


if is_secret(key):
    raise SystemExit("site_config.json holds a SECRET key. Use the publishable (anon) key; the secret key belongs only in GitHub secrets.")
if not (url and key):
    print("Note: site_config.json has no Supabase URL/key yet; sign-in pages will say accounts aren't switched on.")
write("cc.js", (SRC / "cc.js").read_text().replace("__SB_URL__", url).replace("__SB_KEY__", key)
      .replace("__HIDDEN__", json.dumps(HIDDEN)))
write("cc.css", (SRC / "cc.css").read_text())
write("ccmap.js", (SRC / "ccmap.js").read_text())
landing = (SRC / "landing.html").read_text()
# The landing page lists every area customers can pick in the regions not hidden (from the maps; public names only).
AREA_GROUPS = {
    "nyc": ("New York City", "5 boroughs", ["Manhattan", "Brooklyn", "Queens", "The Bronx", "Staten Island"]),
    "atx": ("Austin, Texas", "10 city council districts", [f"District {n}" for n in range(1, 11)]),
    "sf": ("San Francisco", "11 supervisor districts", [f"District {n}" for n in range(1, 12)]),
    "chi": ("Chicago", "77 community areas", sorted(SHAPES.get("chi", {}))),
    "nash": ("Nashville", "35 council districts", [f"District {n}" for n in range(1, 36)]),
    "la": ("Los Angeles", "15 council districts", [f"District {n}" for n in range(1, 16)]),
    "sea": ("Seattle", "7 council districts", [f"District {n}" for n in range(1, 8)]),
    "wc": ("Westchester County", "all 45 cities, towns and villages", sorted(SHAPES.get("wc", {}))),
}
landing = landing.replace("__AREA_GROUPS__", "\n".join(
    f'      <h3>{t} <span class="count">{c}</span></h3>\n      <div class="chips" style="margin:10px 0 28px">'
    + "".join(f'<span class="chip">{a}</span>' for a in areas) + "</div>"
    for r, (t, c, areas) in AREA_GROUPS.items() if r not in HIDDEN))
write("index.html", site_page(landing, SHARE))
for page in ("privacy.html", "terms.html", "accessibility.html", "404.html"):
    write(page, site_page((SRC / page).read_text()))
for page in ("login.html", "areas.html"):
    write(page, (SRC / page).read_text().replace("<!--CC_HEAD-->", CC_HEAD).replace("__CONTACT_LINK__", CONTACT_LINK))
if "wc" not in HIDDEN:
  app("westchester.html", "Westchester · Contract Connect", "body.html", "script.js", "wc", [
    ("const RAW = __DATA__;", "const RAW = D.RAW;"), ("const CONTACTS = __CONTACTS__;", "const CONTACTS = D.CONTACTS;"),
    ("const ATT = __ATT__;", "const ATT = D.ATT;"), ("const TEAM = __TEAM__;", "const TEAM = D.TEAM;"),
    ("const EV = __EV__;", "const EV = D.EV;"), ("const PERMITS = __PERMITS__;", "const PERMITS = D.PERMITS;")])
if "nyc" not in HIDDEN:
  app("nyc.html", "New York City · Contract Connect", "nyc_body.html", "nyc_script.js", "nyc", [
    ("const SRC = __NYC__;", "const SRC = D.NYC;"),
    # The borough buttons show only the boroughs this user picked.
    ("const BOROS = ['Manhattan','Brooklyn','Queens','Bronx','Staten Island'];",
     "const BOROS = ['Manhattan','Brooklyn','Queens','Bronx','Staten Island'].filter(b=>D.areas.includes(b));")])
if "atx" not in HIDDEN:
  app("austin.html", "Austin · Contract Connect", "austin_body.html", "austin_script.js", "atx", [
    ("const SRC = __AUSTIN__;", "const SRC = D.SRC;")])
if "sf" not in HIDDEN:
  app("sf.html", "San Francisco · Contract Connect", "sf_body.html", "sf_script.js", "sf", [
    ("const SRC = __SF__;", "const SRC = D.SRC;")])
if "chi" not in HIDDEN:
  app("chicago.html", "Chicago · Contract Connect", "chicago_body.html", "chicago_script.js", "chi", [
    ("const SRC = __CHICAGO__;", "const SRC = D.SRC;")])
if "nash" not in HIDDEN:
  app("nashville.html", "Nashville · Contract Connect", "nashville_body.html", "nashville_script.js", "nash", [
    ("const SRC = __NASHVILLE__;", "const SRC = D.SRC;")])
if "la" not in HIDDEN:
  app("la.html", "Los Angeles · Contract Connect", "la_body.html", "la_script.js", "la", [
    ("const SRC = __LA__;", "const SRC = D.SRC;")])
if "sea" not in HIDDEN:
  app("seattle.html", "Seattle · Contract Connect", "seattle_body.html", "seattle_script.js", "sea", [
    ("const SRC = __SEATTLE__;", "const SRC = D.SRC;")])

# The published site: shared files, the landing, sign-in and legal pages, and the app of every region not hidden.
if "--site" in sys.argv:
    out = R / sys.argv[sys.argv.index("--site") + 1]
    out.mkdir(exist_ok=True)
    pages = ["index.html", "login.html", "areas.html", "privacy.html", "terms.html", "accessibility.html", "404.html",
             "cc.js", "cc.css", "ccmap.js"] + [p for r, p in APPS.items() if r not in HIDDEN]
    for p in pages:
        shutil.copy(R / p, out / p)
    shutil.copytree(R / "assets", out / "assets", dirs_exist_ok=True)
    print("Copied", len(pages), "pages and assets/ to", out)
