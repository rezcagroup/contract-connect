"""Build the Contract Connect site from src/. Run: python3 build.py [--site DIR]
(--site also copies the pages to publish into DIR; the daily GitHub job publishes that folder)

Pages (written to the repo root and published by the daily GitHub job; a new page must also be added to the
"pages" list at the bottom of this file):
  index.html        public landing page
  login.html        sign up, log in, password reset
  areas.html        pick towns, boroughs and districts
  leads.html        the user's tracked jobs: status, follow-ups, bids and wins
  westchester.html  Westchester app (County Planning Board referrals)
  nyc.html          NYC app (Department of Buildings filings)
  austin.html       Austin app (site plans and building permits)
  sf.html           San Francisco app (Department of Building Inspection filings)
  chicago.html      Chicago app (Department of Buildings permits)
  nashville.html    Nashville app (Metro Codes permit applications and permits)
  la.html           Los Angeles app (LADBS permit submissions)
  seattle.html      Seattle app (SDCI building permits and land use applications)
  miami.html        Miami-Dade County app (county building permits)
  orlando.html      Orlando app (City of Orlando permit applications)
  raleigh.html      Raleigh app (City of Raleigh building permits)
  sanantonio.html   San Antonio app (commercial project applications and permits)
  lasvegas.html     Las Vegas app (City of Las Vegas building permits)
  boston.html       Boston app (approved building permits)
  mesa.html         Mesa, Arizona app (building permits, from the day opened)
  neworleans.html   New Orleans app (issued building permits)
  pittsburgh.html   Pittsburgh app (issued building permits)
  cincinnati.html   Cincinnati app (issued building permits)
  batonrouge.html   Baton Rouge app (East Baton Rouge Parish building permits)
  denver.html       Denver app (residential and commercial construction permits)
  fortworth.html    Fort Worth app (building permit applications, from the day filed)
  louisville.html   Louisville app (active construction permits)
  columbus.html     Columbus, Ohio app (building permits)
  minneapolis.html  Minneapolis app (building permits)
  (miami, orlando, raleigh, sanantonio, lasvegas, boston, mesa, neworleans, pittsburgh, cincinnati, batonrouge, denver, fortworth, louisville, columbus and minneapolis share src/fl_body.html and src/fl_script.js, set up by FL_CITIES below)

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
# Supabase client, pinned to one exact release with a Subresource Integrity hash, so the browser refuses any changed file.
# To upgrade: pick the new version, download its file from the same URL, and replace the version and the sha384 hash
# (openssl dgst -sha384 -binary FILE | openssl base64 -A).
SUPABASE_JS = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.120.0"
SUPABASE_SRI = "sha384-WNkkpSDVun++lc5olg6hk3UJoG6WIndnfdfLtjOTYBJYWqroRMUETn46wGgXAmM5"
SB = (f'<script src="{SUPABASE_JS}" integrity="{SUPABASE_SRI}" crossorigin="anonymous"></script>\n'
      '<script src="cc.js"></script>\n')
ICONS = ('<link rel="icon" type="image/png" sizes="32x32" href="assets/favicon-32.png">\n'
         '<link rel="icon" type="image/png" sizes="192x192" href="assets/favicon-192.png">\n'
         '<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">\n<meta name="theme-color" content="#0b0c0f">\n'
         '<link rel="manifest" href="manifest.webmanifest">\n')
SITE = "https://rezcagroup.github.io/contract-connect/"
# Link previews (texts, Slack, social posts) for the landing page.
SHARE = ('<meta property="og:type" content="website">\n<meta property="og:site_name" content="Contract Connect">\n'
         '<meta property="og:title" content="Contract Connect: find the job before everyone else bids it">\n'
         '<meta property="og:description" content="Early private construction leads in __CITY_COUNT__ US cities, from New York to Los Angeles, sized for your trade, with who to call.">\n'
         f'<meta property="og:url" content="{SITE}">\n<meta property="og:image" content="{SITE}assets/og-image.png">\n'
         '<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
         '<meta name="twitter:card" content="summary_large_image">\n'
         f'<link rel="canonical" href="{SITE}">\n')
# Sign-in pages show a search engine nothing but a loading screen: keep them out of search results.
NOINDEX = '<meta name="robots" content="noindex">\n'
# The public pages: listed in sitemap.xml, each with its canonical address.
PUBLIC = ["", "privacy.html", "terms.html", "accessibility.html"]
CC_HEAD = THEME + ICONS + FONTS + '<link rel="stylesheet" href="cc.css">\n' + SB
# Landing and legal pages: same look, no sign-in code.
SITE_HEAD = THEME + ICONS + FONTS + '<link rel="stylesheet" href="cc.css">\n'

# Content Security Policy. GitHub Pages can't send headers, so each page carries it in a <meta> tag, placed first in <head>.
# Scripts may come only from this site, the pinned Supabase file and the inline scripts of that page, each allowed by its
# SHA-256 hash (computed from the built page, so it follows any change). Network calls may go only to this site and the
# Supabase project. Styles keep 'unsafe-inline' because the pages use inline style attributes. A meta policy can't set
# frame-ancestors, so clickjacking protection needs a header on the host if it ever matters.
_SB_URL = json.loads((R / "site_config.json").read_text()).get("supabase_url", "").strip()
_SB_ORIGIN = re.match(r"https://[^/]+", _SB_URL).group(0) if re.match(r"https://[^/]+", _SB_URL) else ""
CSP_BASE = [
    "default-src 'self'",
    "script-src 'self' https://cdn.jsdelivr.net",          # plus per-page hashes added in csp_meta()
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'" + (f" {_SB_ORIGIN} wss://{_SB_ORIGIN.removeprefix('https://')}" if _SB_ORIGIN else ""),
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
]


def csp_meta(text):
    """The <meta> tag for one page: the base policy plus a hash for each of its inline <script> blocks."""
    hashes = sorted({"'sha256-" + base64.b64encode(hashlib.sha256(m.group(1).encode()).digest()).decode() + "'"
                     for m in re.finditer(r"<script>(.*?)</script>", text, re.S)})
    policy = "; ".join(CSP_BASE[:1] + [CSP_BASE[1] + " " + " ".join(hashes)] + CSP_BASE[2:])
    return f'<meta http-equiv="Content-Security-Policy" content="{policy}">\n'


VERSIONS = {}  # shared file -> short hash of its contents, so pages ask for the matching copy after an update


def write(out, text):
    if out.endswith(".html"):
        # Browsers keep cc.js, cc.css and ccmap.js for up to 10 minutes (GitHub Pages caching). A version tag that changes
        # with the file makes them fetch the new copy as soon as a page from a new build loads.
        for name, v in VERSIONS.items():
            text = re.sub(r'((?:src|href)="' + re.escape(name) + r')"', r'\1?v=' + v + '"', text)
        # Content Security Policy first in <head>, before any script runs (see CSP_BASE above).
        assert text.count("<head>") == 1, f"{out}: expected exactly one <head>"
        text = text.replace("<head>", "<head>\n" + csp_meta(text), 1)
    else:
        VERSIONS[out] = hashlib.sha1(text.encode()).hexdigest()[:10]
    (R / out).write_text(text)
    print("Built", out, len(text), "bytes")


SHAPES = json.loads((R / "data" / "shapes.json").read_text()) if (R / "data" / "shapes.json").exists() else {}


def app(out, title, body, script, region, swaps, body_swaps=()):
    """An app page: the old page's markup and styles, with its script wrapped to run once CC.boot has the user's data."""
    js = (SRC / script).read_text()
    for old, new in swaps:
        assert old in js, f"{script}: expected {old!r}"
        js = js.replace(old, new)
    body_html = (SRC / body).read_text()
    for old, new in body_swaps:
        assert old in body_html, f"{body}: expected {old!r}"
        body_html = body_html.replace(old, new)
    if "__PULLED__" in body_html:
        body_html = body_html.replace("__PULLED__", re.search(r'const PULLED = "([^"]*)";', js).group(1))
    head = (SRC / "head.html").read_text().replace("Westchester Construction Lead Machine", title)
    head += ICONS + FONTS + '<link rel="stylesheet" href="cc.css">\n' + SB + '<script src="ccmap.js"></script>\n'
    # Town / borough outlines for the map (public boundary data, not project data).
    head += '<script>window.CC_SHAPES=' + json.dumps(SHAPES.get(region, {}), separators=(',', ':')).replace('<', '\\u003c') + ';</script>\n'
    write(out, head + (SRC / "css.txt").read_text() + "\n</head>\n" + body_html
          + f"<script>\nCC.boot('{region}', function(D){{\n" + js + "\n});\n</script>\n</body>\n</html>\n")


cfg = json.loads((R / "site_config.json").read_text())
APPS = {"nyc": "nyc.html", "atx": "austin.html", "sf": "sf.html", "chi": "chicago.html", "nash": "nashville.html", "la": "la.html", "sea": "seattle.html", "mia": "miami.html", "orl": "orlando.html", "ral": "raleigh.html", "sa": "sanantonio.html", "lv": "lasvegas.html", "bos": "boston.html", "mesa": "mesa.html", "nola": "neworleans.html", "pgh": "pittsburgh.html", "cin": "cincinnati.html", "btr": "batonrouge.html", "den": "denver.html", "ftw": "fortworth.html", "lou": "louisville.html", "cbus": "columbus.html", "mpls": "minneapolis.html", "wc": "westchester.html"}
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
    "mia": ("Miami-Dade County", "13 commission districts", [f"District {n}" for n in range(1, 14)]),
    "orl": ("Orlando", "6 commissioner districts", [f"District {n}" for n in range(1, 7)]),
    "ral": ("Raleigh", "18 planning areas", sorted(SHAPES.get("ral", {}))),
    "sa": ("San Antonio", "10 council districts", [f"District {n}" for n in range(1, 11)]),
    "lv": ("Las Vegas", "6 wards", [f"Ward {n}" for n in range(1, 7)]),
    "bos": ("Boston", "26 neighborhoods", sorted(SHAPES.get("bos", {}))),
    "mesa": ("Mesa, Arizona", "6 council districts", [f"District {n}" for n in range(1, 7)]),
    "nola": ("New Orleans", "5 council districts", [f"District {c}" for c in "ABCDE"]),
    "pgh": ("Pittsburgh", "9 council districts", [f"District {n}" for n in range(1, 10)]),
    "cin": ("Cincinnati", "50 neighborhoods", sorted(SHAPES.get("cin", {}))),
    "btr": ("Baton Rouge", "12 Metro Council districts", [f"District {n}" for n in range(1, 13)]),
    "den": ("Denver", "11 council districts", [f"District {n}" for n in range(1, 12)]),
    "ftw": ("Fort Worth", "10 council districts", [f"District {n}" for n in range(2, 12)]),
    "lou": ("Louisville", "26 Metro Council districts", [f"District {n}" for n in range(1, 27)]),
    "cbus": ("Columbus, Ohio", "9 council districts", [f"District {n}" for n in range(1, 10)]),
    "mpls": ("Minneapolis", "13 wards", [f"Ward {n}" for n in range(1, 14)]),
    "wc": ("Westchester County", f"{len(SHAPES.get('wc', {}))} cities, towns and villages", sorted(SHAPES.get("wc", {}))),
}
# What each city's leads come from, for the landing page's city list: US region, whether its records show a project
# before the permit is issued (True) or once it is (False), the records used, and who they name.
CITY_INFO = {
    "nyc": ("Northeast", True, "Department of Buildings job filings", "Owner, architect or engineer, filing rep, and the GC once a permit is pulled"),
    "bos": ("Northeast", False, "Approved building permits", "Owner, applicant and trade contractors"),
    "pgh": ("Northeast", False, "Issued building permits", "Owner's mailing address and trade contractors"),
    "wc": ("Northeast", True, "County Planning Board referrals", "Developer, architect, engineer and town planning contacts"),
    "mia": ("Southeast", False, "County building permits as issued", "Owner, architect and contractor with phone"),
    "orl": ("Southeast", True, "Permit applications from the day processed", "Owner, contractor with phone, and trade contractors"),
    "ral": ("Southeast", False, "Building permits as issued", "Owner and contractor with phone"),
    "nash": ("Southeast", True, "Permit applications in plans review", "Permit contact and trade contractors"),
    "lou": ("Southeast", False, "Active construction permits", "Contractor where named, and trade contractors"),
    "atx": ("Texas and the Gulf", True, "Site plans, then building permits", "Owner and civil engineer with phones, then the GC and trade contractors"),
    "sa": ("Texas and the Gulf", True, "Commercial project applications", "Applicant contact, person and company"),
    "ftw": ("Texas and the Gulf", True, "Permit applications from the day filed", "Owner, often before the permit is issued"),
    "nola": ("Texas and the Gulf", False, "Issued building permits", "Owner, applicant, contractor and trade contractors"),
    "btr": ("Texas and the Gulf", False, "Parish building permits as issued", "Owner, applicant and contractor"),
    "chi": ("Midwest", False, "Department of Buildings permits", "Owner, architect, GC and each trade contractor"),
    "cin": ("Midwest", False, "Issued building permits", "Contractor and trade contractors"),
    "cbus": ("Midwest", False, "Building permits as issued", "Applicant and trade contractors"),
    "mpls": ("Midwest", False, "Building permits as issued", "Owner, contractor and often the architect"),
    "la": ("West", True, "LADBS permit submissions", "Owner of record from county parcel records"),
    "sf": ("West", True, "DBI permit applications from the day filed", "Architect, engineer, permit expediter and contractor"),
    "sea": ("West", True, "Building permit and land use applications", "Owner of record from county parcel records"),
    "lv": ("West", False, "Building permits as issued", "Owner and applicant"),
    "mesa": ("West", True, "Building permits from the day opened", "Contractor, often with phone"),
    "den": ("West", False, "Construction permits as issued", "Owner and contractor"),
}
assert set(CITY_INFO) == set(AREA_GROUPS), "every region needs a CITY_INFO line for the landing page"
SHOWN = [r for r in AREA_GROUPS if r not in HIDDEN]
SHORT = {"atx": "Austin", "mia": "Miami-Dade", "mesa": "Mesa", "cbus": "Columbus", "wc": "Westchester"}
short = lambda r: SHORT.get(r, AREA_GROUPS[r][0])
def and_list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
EARLY = [r for r in SHOWN if CITY_INFO[r][1]]
def city_card(r):
    t, c, areas = AREA_GROUPS[r]
    _, early, src, who = CITY_INFO[r]
    stage = ('<span class="tag early">Before the permit</span>' if early else '<span class="tag issued">At permit issue</span>')
    return (f'        <details class="city"><summary><span class="city-h"><b>{t}</b><span class="city-m">{c}</span></span>{stage}</summary>\n'
            f'          <dl><dt>Leads from</dt><dd>{src}</dd><dt>Who\'s named</dt><dd>{who}</dd></dl>\n'
            '          <div class="chips">' + "".join(f'<span class="chip">{a}</span>' for a in areas) + '</div>\n        </details>')
def region_block(name):
    rs = sorted((r for r in SHOWN if CITY_INFO[r][0] == name), key=lambda r: AREA_GROUPS[r][0])
    if not rs:
        return ""
    return (f'      <div class="region"><h3>{name} <span class="count">{len(rs)} {"city" if len(rs) == 1 else "cities"}</span></h3>\n'
            '      <div class="cities">\n' + "\n".join(city_card(r) for r in rs) + "\n      </div></div>")
REGION_ORDER = ["Northeast", "Southeast", "Texas and the Gulf", "Midwest", "West"]
assert {v[0] for v in CITY_INFO.values()} <= set(REGION_ORDER)
CITY_COUNT = str(len(SHOWN))
landing = (landing.replace("__AREA_GROUPS__", "\n".join(b for b in map(region_block, REGION_ORDER) if b))
           .replace("__CITY_LIST__", and_list([AREA_GROUPS[r][0] for r in SHOWN]))
           .replace("__EARLY_LIST__", and_list([short(r) for r in EARLY]))
           .replace("__EARLY_COUNT__", str(len(EARLY)))
           .replace("__AREA_COUNT__", str(sum(len(AREA_GROUPS[r][2]) for r in SHOWN)))
           .replace("__CITY_COUNT__", CITY_COUNT))
SHARE = SHARE.replace("__CITY_COUNT__", CITY_COUNT)
FOOTER = FOOTER.replace("__CITY_COUNT__", CITY_COUNT)
write("index.html", site_page(landing, SHARE))
for page in ("privacy.html", "terms.html", "accessibility.html", "404.html"):
    write(page, site_page((SRC / page).read_text(), f'<link rel="canonical" href="{SITE}{page}">\n' if page in PUBLIC else ""))
for page in ("login.html", "areas.html", "leads.html"):
    write(page, (SRC / page).read_text().replace("<!--CC_HEAD-->", CC_HEAD + ("" if page == "login.html" else NOINDEX)).replace("__CONTACT_LINK__", CONTACT_LINK))
# Lets phone users add the site to their home screen. It opens at sign-in, which sends a signed-in user to their own city.
write("manifest.webmanifest", json.dumps({
    "name": "Contract Connect", "short_name": "Contract Connect",
    "description": "Early construction leads, sized for your trade, with who to call.",
    "start_url": "login.html", "scope": "./", "display": "standalone",
    "background_color": "#0b0c0f", "theme_color": "#0b0c0f",
    "icons": [{"src": "assets/favicon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "assets/icon.png", "sizes": "512x512", "type": "image/png"}]}, indent=1) + "\n")
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
      + "".join(f"  <url><loc>{SITE}{p}</loc></url>\n" for p in PUBLIC) + "</urlset>\n")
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

# Miami-Dade, Orlando, Raleigh, San Antonio, Las Vegas, Boston, Mesa, New Orleans, Pittsburgh, Cincinnati, Baton Rouge, Denver, Fort Worth, Louisville, Columbus and Minneapolis: one shared page (src/fl_body.html, src/fl_script.js), set up per city here.
FL_CITIES = {
  "mia": dict(out="miami.html", data="__FL__", cfg=dict(key="mia", city="Miami-Dade County", short="Miami-Dade", agency="Miami-Dade",
      areaWord="commission district", nAreas=13, stages=["Permit issued", "Under inspection", "Certificate issued"], issuedAt=0, early=False,
      florida=True, proRole="Architect",
      permitSearch="https://www.miamidade.gov/global/economy/building/home.page",
      contactsNote="Names, the contractor's phone and Florida license number are as the county lists them on the permit. The owner's mailing address comes from the Property Appraiser's parcel records."),
    text={"__CITY__": "Miami-Dade County", "__SCOPE__": "County building permits",
      "__HEADLINE__": "Private jobs just permitted by Miami-Dade County, worth an estimated",
      "__CALL_NOTE__": "The county publishes permits once issued, with the owner, the architect and the contractor's phone.",
      "__PRO_PLURAL__": "Owners, architects and contractors", "__PRO_TITLE__": "Architects", "__CUT_NOTE__": "Roof-only, fence, demolition and event permits come out.",
      "__HOW_PULL__": "Miami-Dade County's building department publishes every building permit it issues, mostly in unincorporated Miami-Dade, with the estimated value, use, square footage, units, floors and the scope categories on the permit, the owner, the architect of record, and the contractor with license number and phone. The county's parcel records add each property's location and the owner's mailing address.",
      "__HOW_STAGE__": "Permit issued, under inspection (an inspection has been approved), certificate issued. The county publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the contractor with a phone number and Florida license number; most name the owner, whose mailing address comes from the Property Appraiser; about a third name the architect.",
      "__SOURCE__": "Miami-Dade County Open Data, Building Permits Issued By Miami-Dade County and Property Point View",
      "__FOOTER__": "Built from public Miami-Dade County building permit and property records.", "__SHARE_NOTE__": " for Florida construction"}),
  "orl": dict(out="orlando.html", data="__FL__", cfg=dict(key="orl", city="Orlando", short="Orlando", agency="Orlando",
      areaWord="commissioner district", nAreas=6, stages=["In review", "Ready to issue", "Permit issued", "Complete"], issuedAt=2, early=True,
      florida=True, proRole="Private plan reviewer",
      permitSearch="https://www.orlando.gov/Building-Development/Permits-Inspections",
      contactsNote="Names and the contractor's phone are as the city lists them on the application. Trade contractors come from the electrical, mechanical, plumbing and fire permits filed at the same parcel."),
    text={"__CITY__": "Orlando", "__SCOPE__": "Permit applications",
      "__HEADLINE__": "Private jobs just filed with the City of Orlando, worth an estimated",
      "__CALL_NOTE__": "\"In review\" is the earliest look: the application is in plans review and the permit hasn't been issued.",
      "__PRO_PLURAL__": "Owners, private plan reviewers and contractors", "__PRO_TITLE__": "Private plan reviewers", "__CUT_NOTE__": "",
      "__HOW_PULL__": "The City of Orlando publishes every permit application from the day it's processed, through review cycles, to issue and certificate of occupancy, with the estimated cost, square footage, project name and work type, the property owner, and the contractor with qualifier, address and phone. Trade permits at the same parcel name the electrical, mechanical, plumbing and fire contractors. The city's records carry no map location, so the page places each address with the US Census geocoder and, for new streets it doesn't know yet, Orange County's own address lookup; the few neither can place are left off the map but stay on every list.",
      "__HOW_STAGE__": "In review, ready to issue, permit issued, complete (final inspection or certificate of occupancy).",
      "__HOW_CONTACT__": "Every application names the property owner; the contractor is named, often with a phone, once one is on the job. If your trade's permit is already pulled, the project page says so.",
      "__SOURCE__": "City of Orlando Open Data, Permit Applications",
      "__FOOTER__": "Built from public City of Orlando permit records.", "__SHARE_NOTE__": " for Florida construction"}),
  "ral": dict(out="raleigh.html", data="__FL__", cfg=dict(key="ral", city="Raleigh", short="Raleigh", agency="Raleigh",
      areaWord="planning area", areas=sorted(SHAPES.get("ral", {})), stages=["Permit issued", "Certificate of occupancy"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://permitportal.raleighnc.gov/",
      contactsNote="Names, the contractor's phone, email and NC license are as the city lists them on the permit. The owner and mailing address are the parcel owner of record."),
    text={"__CITY__": "Raleigh", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted by the City of Raleigh, worth an estimated",
      "__CALL_NOTE__": "Raleigh publishes permits once issued, with the owner and the contractor's phone and email.",
      "__PRO_PLURAL__": "Owners and contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "",
      "__HOW_PULL__": "The City of Raleigh publishes every building permit it issued in the last 180 days, with the estimated cost, square footage, stories, housing units, project name and description, the parcel owner with mailing address, and the contractor with phone, email and state license number. The areas are Raleigh's Citizen Advisory Council planning areas (Five Points, Midtown and so on): the permits don't name one, so the page places each by its location.",
      "__HOW_STAGE__": "Permit issued, then certificate of occupancy. Raleigh publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the contractor with a phone number, email and NC license number, and the parcel owner with a mailing address.",
      "__SOURCE__": "City of Raleigh Open Data, Building Permits Issued Past 180 Days",
      "__FOOTER__": "Built from public City of Raleigh building permit records.", "__SHARE_NOTE__": ""}),
  "sa": dict(out="sanantonio.html", data="__FL__", cfg=dict(key="sa", city="San Antonio", short="San Antonio", agency="San Antonio",
      areaWord="council district", nAreas=10, stages=["Application in review", "Permit issued"], issuedAt=1, early=True,
      florida=False, proRole="", permitSearch="https://aca-prod.accela.com/COSA/Default.aspx",
      contactsNote="The contact is the primary contact the city lists on the application: a person, and the company where given. No phone numbers are published; the Bexar Appraisal District shows the owner."),
    text={"__CITY__": "San Antonio", "__SCOPE__": "Commercial project applications",
      "__HEADLINE__": "Private commercial projects just filed with the City of San Antonio, worth an estimated",
      "__CALL_NOTE__": "\"Application in review\" is the earliest look: the commercial project has been submitted and no permit has been issued.",
      "__PRO_PLURAL__": "Applicant contacts", "__PRO_TITLE__": "", "__CUT_NOTE__": "Commercial project applications only; the city states no valuation on house applications.",
      "__HOW_PULL__": "The City of San Antonio publishes every permit application from the day it is submitted, and every permit once issued. For commercial work the Commercial Project Application comes first, with the declared valuation, floor area, project name, address, council district and the primary contact (a person and their company). A permit issued at the same address moves the project to permit issued.",
      "__HOW_STAGE__": "Application in review, then permit issued.",
      "__HOW_CONTACT__": "Nearly every application names a primary contact, usually the applicant's project manager or the contractor's permit person. No phones or owners are published; the Bexar Appraisal District link shows the owner of record.",
      "__SOURCE__": "City of San Antonio Open Data, Building Permits (Applications Submitted and Permits Issued)",
      "__FOOTER__": "Built from public City of San Antonio permit records.", "__SHARE_NOTE__": ""}),
  "lv": dict(out="lasvegas.html", data="__FL__", cfg=dict(key="lv", city="Las Vegas", short="Las Vegas", agency="Las Vegas",
      areaWord="ward", areas=["Ward 1", "Ward 2", "Ward 3", "Ward 4", "Ward 5", "Ward 6"], stages=["Permit issued", "Closed"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://www.lasvegasnevada.gov/Business/Permits-Licenses/Building-Permits",
      contactsNote="The owner and mailing address are the parcel owner of record. The applicant is who filed the permit, usually the contractor's company, with the Nevada contractor license numbers on the permit."),
    text={"__CITY__": "Las Vegas", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted by the City of Las Vegas, worth an estimated",
      "__CALL_NOTE__": "The city publishes permits once issued, with the owner and the applicant (usually the contractor).",
      "__PRO_PLURAL__": "Owners and applicants", "__PRO_TITLE__": "", "__CUT_NOTE__": "New buildings, multifamily, tenant improvements and over-the-counter building permits; grading, fences, signs and pools come out.",
      "__HOW_PULL__": "The City of Las Vegas publishes every building permit it issues, with the declared valuation and work type, the applicant (usually the contractor's company) with address, the parcel owner with mailing address, and the Nevada contractor license numbers on the permit. The city's parcel records give each permit's ward and map location. This is the City of Las Vegas only, not unincorporated Clark County (the Strip).",
      "__HOW_STAGE__": "Permit issued, then closed. The city publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Every permit names the parcel owner with a mailing address, and the applicant with the contractor's Nevada license numbers. No phones are published.",
      "__SOURCE__": "City of Las Vegas Open Data, Building Permits and City Parcels",
      "__FOOTER__": "Built from public City of Las Vegas building permit and parcel records.", "__SHARE_NOTE__": ""}),
  "bos": dict(out="boston.html", data="__FL__", cfg=dict(key="bos", city="Boston", short="Boston", agency="Boston ISD",
      areaWord="neighborhood", areas=sorted(SHAPES.get("bos", {})), stages=["Permit approved", "Closed"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://www.boston.gov/departments/inspectional-services",
      contactsNote="The owner and mailing address come from the city's FY2026 property assessment. The applicant is who filed the permit, often the contractor. Trade contractors come from the electrical, plumbing and fire alarm permits at the same parcel."),
    text={"__CITY__": "Boston", "__SCOPE__": "Approved building permits",
      "__HEADLINE__": "Private jobs just approved by Boston Inspectional Services, worth an estimated",
      "__CALL_NOTE__": "Boston publishes permits once approved, with the applicant; the owner comes from the property assessment.",
      "__PRO_PLURAL__": "Owners and applicants", "__PRO_TITLE__": "", "__CUT_NOTE__": "Roof, solar and low-voltage permits come out; electrical, plumbing and fire alarm permits are shown as trade contractors.",
      "__HOW_PULL__": "Boston's Inspectional Services Department publishes every building permit it approves, with the declared valuation, work type, description, square footage, the applicant and the parcel. The city's FY2026 property assessment adds each parcel's owner and mailing address, and electrical, plumbing and fire alarm permits at the same parcel name the trade contractors. Each permit is placed in its neighborhood by location.",
      "__HOW_STAGE__": "Permit approved, then closed. Boston publishes permits once approved, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the applicant, and the assessment names the owner with a mailing address. Trade contractors are shown where their permits are pulled. No phones are published.",
      "__SOURCE__": "Analyze Boston, Approved Building Permits and Property Assessment FY2026",
      "__FOOTER__": "Built from public City of Boston permit and assessing records.", "__SHARE_NOTE__": ""}),
  "mesa": dict(out="mesa.html", data="__FL__", cfg=dict(key="mesa", city="Mesa", short="Mesa", agency="Mesa",
      areaWord="council district", nAreas=6, stages=["Not yet issued", "Permit issued", "Certificate issued"], issuedAt=1, early=True,
      florida=False, proRole="", permitSearch="https://aca-prod.accela.com/MESA/Default.aspx",
      contactsNote="Names, the contractor's phone, email and Arizona ROC license are as the city lists them on the permit. No owners are published; the Maricopa County Assessor shows the owner of record."),
    text={"__CITY__": "Mesa", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just filed with the City of Mesa, worth an estimated",
      "__CALL_NOTE__": "\"Not yet issued\" is the earliest look: the permit is through review with fees due or paid, and hasn't been issued.",
      "__PRO_PLURAL__": "Contractors and applicants", "__PRO_TITLE__": "", "__CUT_NOTE__": "",
      "__HOW_PULL__": "The City of Mesa, Arizona publishes every building permit from the day it is opened, updated daily, with the declared valuation, type of work, project name and description, square footage, dwelling units, council district and map location, the applicant, and the contractor with address, phone, email and Arizona ROC license number.",
      "__HOW_STAGE__": "Not yet issued (fees due or paid), permit issued, certificate of occupancy or completion issued.",
      "__HOW_CONTACT__": "Most permits name the contractor, about half with a phone and email, and nearly all name the applicant. No owners are published; the Maricopa County Assessor link shows the owner of record.",
      "__SOURCE__": "City of Mesa Open Data, Building Permits",
      "__FOOTER__": "Built from public City of Mesa building permit records.", "__SHARE_NOTE__": ""}),
  "nola": dict(out="neworleans.html", data="__FL__", cfg=dict(key="nola", city="New Orleans", short="New Orleans", agency="New Orleans",
      areaWord="council district", areas=[f"District {c}" for c in "ABCDE"], stages=["Permit issued", "Under inspection", "Finaled"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://onestopapp.nola.gov/",
      contactsNote="The owner, applicant and contractor are as the city lists them on the permit. Trade contractors come from the electrical, mechanical, gas, generator, elevator and roofing permits at the same parcel. No phones are published."),
    text={"__CITY__": "New Orleans", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted by the City of New Orleans, worth an estimated",
      "__CALL_NOTE__": "New Orleans publishes permits once issued, with the owner, the applicant and the contractor.",
      "__PRO_PLURAL__": "Owners, applicants and contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "New construction and renovation permits; demolition, signs, pools and stand-alone trade permits come out (trade permits are shown as trade contractors).",
      "__HOW_PULL__": "The City of New Orleans publishes every permit it issues, updated daily, with the construction value, type, description and land use, the property owner, the applicant and the contractor. Electrical, mechanical, gas, generator, elevator and roofing permits at the same parcel name the trade contractors. Most permits don't name a council district, so the page places each by its location.",
      "__HOW_STAGE__": "Permit issued, under inspection (foundation or meter release), finaled. New Orleans publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the owner and the contractor, and most name the applicant. Trade contractors are shown where their permits are pulled. No phones are published.",
      "__SOURCE__": "City of New Orleans Open Data, BLDS Permits",
      "__FOOTER__": "Built from public City of New Orleans permit records.", "__SHARE_NOTE__": ""}),
  "pgh": dict(out="pittsburgh.html", data="__FL__", cfg=dict(key="pgh", city="Pittsburgh", short="Pittsburgh", agency="Pittsburgh PLI",
      areaWord="council district", nAreas=9, stages=["Permit issued", "Completed"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://pittsburghpa.gov/pli/",
      contactsNote="Pittsburgh's building permits name no owner or contractor. The owner's mailing address is from Allegheny County's property records (the county doesn't publish owner names; the Real Estate link shows them). Trade contractors come from the electrical, mechanical, sprinkler and fire alarm permits at the same parcel."),
    text={"__CITY__": "Pittsburgh", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted by the City of Pittsburgh, worth an estimated",
      "__CALL_NOTE__": "Pittsburgh publishes permits once issued. The owner's mailing address and the trade contractors already on the job are the leads.",
      "__PRO_PLURAL__": "Owner addresses and trade contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "",
      "__HOW_PULL__": "The City of Pittsburgh's Department of Permits, Licenses and Inspections publishes every permit it issues, updated daily, with the total project value, work type, description, council district, neighborhood and location. Building permits name no owner or contractor, so the page adds the owner's mailing address from Allegheny County's property records and lists the contractors on the electrical, mechanical, sprinkler and fire alarm permits at the same parcel.",
      "__HOW_STAGE__": "Permit issued, then completed. Pittsburgh publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every job has the owner's mailing address (the county doesn't publish owner names), and most list trade contractors already holding permits there. No phones are published.",
      "__SOURCE__": "Western Pennsylvania Regional Data Center, PLI Permits and Allegheny County Property Assessments",
      "__FOOTER__": "Built from public City of Pittsburgh permit and Allegheny County property records.", "__SHARE_NOTE__": ""}),
  "cin": dict(out="cincinnati.html", data="__FL__", cfg=dict(key="cin", city="Cincinnati", short="Cincinnati", agency="Cincinnati",
      areaWord="neighborhood", areas=sorted(SHAPES.get("cin", {})), stages=["Permit issued", "Finaled"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://cagis.hamilton-co.org/opal/",
      contactsNote="The contractor is the company the city lists on the permit; the permit record link shows the full contact list. No owners are published; the Hamilton County Auditor shows the owner. Trade contractors come from the HVAC, plumbing, fire protection and elevator permits at the same parcel."),
    text={"__CITY__": "Cincinnati", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted by the City of Cincinnati, worth an estimated",
      "__CALL_NOTE__": "Cincinnati publishes permits once issued, with the contractor's company and a link to the permit record.",
      "__PRO_PLURAL__": "Contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "New buildings, additions, alterations and repairs; signs, wrecking and parking lots come out.",
      "__HOW_PULL__": "The City of Cincinnati publishes every permit it issues, updated daily, with the estimated project cost, work class, use group, square footage, units, the contractor's company and the parcel, plus a link to the permit's record on the county's permit system. HVAC, plumbing, fire protection and elevator permits at the same parcel name the trade contractors. Each permit is placed in one of Cincinnati's 50 statistical neighborhoods by location.",
      "__HOW_STAGE__": "Permit issued, then finaled. Cincinnati publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Every permit names the contractor's company, and most list trade contractors already holding permits at the parcel. No phones or owners are published; the Hamilton County Auditor shows the owner of record.",
      "__SOURCE__": "City of Cincinnati Open Data, Cincinnati Building Permits",
      "__FOOTER__": "Built from public City of Cincinnati building permit records.", "__SHARE_NOTE__": ""}),
  "btr": dict(out="batonrouge.html", data="__FL__", cfg=dict(key="btr", city="Baton Rouge", short="Baton Rouge", agency="EBR",
      areaWord="council district", nAreas=12, stages=["Permit issued", "Occupancy permit issued"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://www.brla.gov/193/Permits-Inspections",
      contactsNote="The owner, applicant and contractor (company and qualifying person, with address) are as the parish lists them on the permit. No phones are published."),
    text={"__CITY__": "Baton Rouge", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted in East Baton Rouge Parish, worth an estimated",
      "__CALL_NOTE__": "East Baton Rouge publishes permits once issued, with the owner, the applicant and the contractor.",
      "__PRO_PLURAL__": "Owners, applicants and contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "New buildings, additions, remodels and shell build-outs; re-roofs, signs, fences and pools come out (trade permits are shown as trade contractors).",
      "__HOW_PULL__": "The City of Baton Rouge and Parish of East Baton Rouge publish every permit they issue, updated daily, with the project value, permit type, description, square footage, the owner, the applicant and the contractor (company, qualifying person and address). This covers the whole parish, including Zachary, Baker and Central addresses the parish permits. Electrical, mechanical, plumbing, gas, generator and re-roof permits at the same address name the trade contractors. Each permit is placed in one of the 12 Metro Council districts by location.",
      "__HOW_STAGE__": "Permit issued, then occupancy permit issued. The parish publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the contractor with the qualifying person and address; more than half name the owner. No phones are published.",
      "__SOURCE__": "Open Data BR, EBR Building Permits",
      "__FOOTER__": "Built from public East Baton Rouge Parish building permit records.", "__SHARE_NOTE__": ""}),
  "den": dict(out="denver.html", data="__FL__", cfg=dict(key="den", city="Denver", short="Denver", agency="Denver",
      areaWord="council district", nAreas=11, stages=["Permit issued", "Finaled"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://aca-prod.accela.com/DENVER/Default.aspx",
      contactsNote="The contractor is as the city lists it on the permit. The owner and mailing address come from Denver's parcel records. No phones are published."),
    text={"__CITY__": "Denver", "__SCOPE__": "Construction permits",
      "__HEADLINE__": "Private jobs just permitted by the City and County of Denver, worth an estimated",
      "__CALL_NOTE__": "Denver publishes permits once issued, with the contractor; the owner comes from the city's parcel records.",
      "__PRO_PLURAL__": "Owners and contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "Change-of-contractor and special event permits come out.",
      "__HOW_PULL__": "The City and County of Denver publishes every residential and commercial construction permit it issues, updated daily, with the valuation, class of work, units, the contractor, the neighborhood and the parcel. The city's parcel records add each property's owner and mailing address. Each permit is placed in one of Denver's 11 council districts by location (the two at-large seats cover the whole city).",
      "__HOW_STAGE__": "Permit issued, then finaled (final inspection or certificate of occupancy). Denver publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the contractor, and the parcel records name the owner with a mailing address. No phones are published.",
      "__SOURCE__": "Denver Open Data, Residential and Commercial Construction Permits and Parcels",
      "__FOOTER__": "Built from public City and County of Denver permit and parcel records.", "__SHARE_NOTE__": ""}),
  "ftw": dict(out="fortworth.html", data="__FL__", cfg=dict(key="ftw", city="Fort Worth", short="Fort Worth", agency="Fort Worth",
      areaWord="council district", areas=[f"District {n}" for n in range(2, 12)] + ["Not yet mapped"], stages=["In review", "Approved", "Permit issued", "Finaled"], issuedAt=2, early=True,
      florida=False, proRole="", permitSearch="https://aca-prod.accela.com/CFW/Default.aspx",
      contactsNote="The owner is the property owner the city lists on the permit. Fort Worth publishes no contractor or phone; the Tarrant Appraisal District shows the owner's mailing address."),
    text={"__CITY__": "Fort Worth", "__SCOPE__": "Building permit applications",
      "__HEADLINE__": "Private jobs just filed with the City of Fort Worth, worth an estimated",
      "__CALL_NOTE__": "\"In review\" is the earliest look: the application is in plan review or waiting on the applicant, and no permit has been issued.",
      "__PRO_PLURAL__": "Property owners", "__PRO_TITLE__": "", "__CUT_NOTE__": "Void and withdrawn applications come out.",
      "__HOW_PULL__": "The City of Fort Worth publishes every permit application from the day it is filed, updated daily, through plan review to issue and final, with the job value, use, units, square footage, project name and description, and the property owner. Buildings filed under one project name at one address are one project here, with their values added up. Each is placed in a council district by location; new projects the city hasn't given an address yet (and the few it hasn't located) are listed under \"Not yet mapped\".",
      "__HOW_STAGE__": "In review (pending, plan review, incomplete or awaiting the applicant), approved, permit issued, finaled.",
      "__HOW_CONTACT__": "Most applications name the property owner, often the builder or developer's company. No contractor or phone is published. On new subdivision lots the city sometimes still shows itself as owner; those houses are listed with no owner.",
      "__SOURCE__": "City of Fort Worth Open Data, Development Permits",
      "__FOOTER__": "Built from public City of Fort Worth permit records.", "__SHARE_NOTE__": ""}),
  "lou": dict(out="louisville.html", data="__FL__", cfg=dict(key="lou", city="Louisville", short="Louisville", agency="Louisville Metro",
      areaWord="council district", nAreas=26, stages=["Permit issued", "Completed"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://louisvilleky.gov/government/construction-review",
      contactsNote="The contractor is as Louisville Metro lists it on the permit. No owners or phones are published; the Jefferson County PVA shows the owner. Trade contractors come from the electrical, HVAC and fire protection permits at the same address."),
    text={"__CITY__": "Louisville", "__SCOPE__": "Active construction permits",
      "__HEADLINE__": "Private jobs just permitted by Louisville Metro, worth an estimated",
      "__CALL_NOTE__": "Louisville publishes permits once issued, with the contractor where one is named.",
      "__PRO_PLURAL__": "Contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "New, addition, alteration and foundation permits; wrecking, parking lots and changes of use come out.",
      "__HOW_PULL__": "Louisville Metro publishes every active construction permit it has issued in Jefferson County, updated daily, with the project cost, permit type, square footage, zoning, the contractor and the Metro Council district. Completed permits drop off the city's list. Electrical, HVAC and fire protection permits at the same address name the trade contractors.",
      "__HOW_STAGE__": "Permit issued. Louisville publishes permits once issued, not while in review, and drops them when complete.",
      "__HOW_CONTACT__": "About half the permits name the contractor; a few list trade contractors already holding permits at the address. No owners or phones are published; the Jefferson County PVA link shows the owner.",
      "__SOURCE__": "Louisville Metro Open Data, Active Construction Permits",
      "__FOOTER__": "Built from public Louisville Metro permit records.", "__SHARE_NOTE__": ""}),
  "cbus": dict(out="columbus.html", data="__FL__", cfg=dict(key="cbus", city="Columbus", short="Columbus", agency="Columbus",
      areaWord="council district", nAreas=9, stages=["Permit issued", "Final inspection approved"], issuedAt=0, early=False,
      florida=False, proRole="", permitSearch="https://ca.columbus.gov/permits/",
      contactsNote="The applicant is the company and person who filed the permit: often the contractor, sometimes the architect. Trade contractors are the applicants on the electrical, mechanical, plumbing and fire protection permits at the same parcel. No owners or phones are published; the Franklin County Auditor shows the owner."),
    text={"__CITY__": "Columbus", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted by the City of Columbus, worth an estimated",
      "__CALL_NOTE__": "Columbus publishes permits once issued, with the applicant and a link to the permit record.",
      "__PRO_PLURAL__": "Applicants and trade contractors", "__PRO_TITLE__": "", "__CUT_NOTE__": "New structures, additions, alterations, foundations and damage repairs; roof, siding and window permits come out.",
      "__HOW_PULL__": "The City of Columbus publishes every building permit it issues, updated daily, with the total value, type (1 to 3 family, multifamily, commercial), category, square footage, units, the applicant (company and person), the parcel and a link to the permit record. Electrical, mechanical, plumbing and fire protection permits at the same parcel name the trade contractors. Each permit is placed in one of the 9 council districts by location.",
      "__HOW_STAGE__": "Permit issued, then final inspection approved. Columbus publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the applicant's company and person, and most list trade contractors already holding permits at the parcel. No owners or phones are published.",
      "__SOURCE__": "City of Columbus Open Data, Building Permits",
      "__FOOTER__": "Built from public City of Columbus building permit records.", "__SHARE_NOTE__": ""}),
  "mpls": dict(out="minneapolis.html", data="__FL__", cfg=dict(key="mpls", city="Minneapolis", short="Minneapolis", agency="Minneapolis",
      areaWord="ward", areas=[f"Ward {n}" for n in range(1, 14)], stages=["Permit issued", "Closed"], issuedAt=0, early=False,
      florida=False, proRole="Architect", permitSearch="https://www.minneapolismn.gov/business-services/licenses-permits-inspections/",
      contactsNote="The owner and the applicant (usually the contractor, sometimes the architect, with address) are as the city lists them on the permit. The architect or engineer comes from the plan reviewer's notes where named. Trade contractors are the applicants on the mechanical and plumbing permits at the same parcel. Phones and emails come from Minnesota's contractor license lists, matched on the exact business name."),
    text={"__CITY__": "Minneapolis", "__SCOPE__": "Building permits",
      "__HEADLINE__": "Private jobs just permitted by the City of Minneapolis, worth an estimated",
      "__CALL_NOTE__": "Minneapolis publishes permits once issued, with the owner and the contractor; the phone comes from Minnesota's license lists.",
      "__PRO_PLURAL__": "Owners, contractors and architects", "__PRO_TITLE__": "Architects", "__CUT_NOTE__": "New buildings, additions and remodels; roof and wind repair permits come out.",
      "__HOW_PULL__": "The City of Minneapolis publishes every permit it issues, updated daily, with the value, work type, occupancy, new dwelling units, the applicant (usually the contractor) with address, the property owner, the ward and neighborhood, and the plan reviewer's notes, which often name the architect or engineer. Mechanical and plumbing permits at the same parcel name the trade contractors. Minnesota's Department of Labor and Industry publishes every licensed contractor, electrical, plumbing and mechanical business with its phone; the page matches the contractor and trade contractors to it on the exact business name.",
      "__HOW_STAGE__": "Permit issued, then closed. Minneapolis publishes permits once issued, not while in review.",
      "__HOW_CONTACT__": "Nearly every permit names the contractor (a few name the architect who filed instead) and most name the owner; some name the architect or engineer. Trade contractors are shown where their permits are pulled. Nearly every job has a phone for the contractor or a trade contractor, from the state license lists.",
      "__SOURCE__": "City of Minneapolis Open Data, CCS Permits, and Minnesota Department of Labor and Industry license lists",
      "__FOOTER__": "Built from public City of Minneapolis permit records.", "__SHARE_NOTE__": ""}),
}
for region, c in FL_CITIES.items():
    if region not in HIDDEN:
        app(c["out"], c["cfg"]["city"] + " · Contract Connect", "fl_body.html", "fl_script.js", region,
            [("const CFG = __CFG__;", "const CFG = " + json.dumps(c["cfg"]).replace("<", "\\u003c") + ";"), ("const SRC = __FL__;", "const SRC = D.SRC;")],
            list(c["text"].items()))

# The published site: shared files, the landing, sign-in and legal pages, and the app of every region not hidden.
if "--site" in sys.argv:
    out = R / sys.argv[sys.argv.index("--site") + 1]
    out.mkdir(exist_ok=True)
    pages = ["index.html", "login.html", "areas.html", "leads.html", "privacy.html", "terms.html", "accessibility.html", "404.html",
             "sitemap.xml", "manifest.webmanifest", "cc.js", "cc.css", "ccmap.js"] + [p for r, p in APPS.items() if r not in HIDDEN]
    for p in pages:
        shutil.copy(R / p, out / p)
    shutil.copytree(R / "assets", out / "assets", dirs_exist_ok=True)
    print("Copied", len(pages), "pages and assets/ to", out)
