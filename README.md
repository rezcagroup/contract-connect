# Contract Connect

Early construction leads for New York City, Los Angeles, Chicago, Miami-Dade, San Francisco, Seattle, Austin, Orlando, Nashville, Raleigh, San Antonio, Las Vegas, Boston, Mesa, New Orleans, Pittsburgh, Cincinnati, Baton Rouge, Denver, Fort Worth, Louisville, Columbus and Minneapolis (Westchester County is built but hidden for now; see "Hiding a region"). Public landing page, sign-up, each user picks the boroughs, districts and towns they work in, then sees the call lists, project pages and trade estimates for those areas only.

## Pages

| Page | What it is |
|---|---|
| `index.html` | Public landing page |
| `login.html` | Sign up, log in, password reset |
| `areas.html` | Pick areas (first step after sign-up; "My areas" afterwards) |
| `leads.html` | My leads: every job the user tracks, with follow-ups due, bids sent, wins and win rate |
| `nyc.html` | NYC app: Department of Buildings filings |
| `austin.html` | Austin app: site plans and building permits |
| `sf.html` | San Francisco app: Department of Building Inspection filings |
| `chicago.html` | Chicago app: Department of Buildings permits |
| `nashville.html` | Nashville app: Metro Codes permit applications and permits |
| `la.html` | Los Angeles app: LADBS permit submissions |
| `seattle.html` | Seattle app: SDCI building permits and land use applications |
| `miami.html` | Miami-Dade County app: county building permits |
| `orlando.html` | Orlando app: City of Orlando permit applications |
| `raleigh.html` | Raleigh app: City of Raleigh building permits |
| `sanantonio.html` | San Antonio app: commercial project applications and permits |
| `lasvegas.html` | Las Vegas app: City of Las Vegas building permits |
| `boston.html` | Boston app: approved building permits |
| `mesa.html` | Mesa, Arizona app: building permits from the day opened |
| `neworleans.html` | New Orleans app: issued building permits |
| `pittsburgh.html` | Pittsburgh app: issued building permits |
| `cincinnati.html` | Cincinnati app: issued building permits |
| `batonrouge.html` | Baton Rouge app: East Baton Rouge Parish building permits |
| `denver.html` | Denver app: residential and commercial construction permits |
| `fortworth.html` | Fort Worth app: building permit applications from the day filed |
| `louisville.html` | Louisville app: active construction permits |
| `columbus.html` | Columbus, Ohio app: building permits |
| `minneapolis.html` | Minneapolis app: building permits |
| `westchester.html` | Westchester app: County Planning Board referrals (hidden for now, so not built or committed) |
| `privacy.html`, `terms.html`, `accessibility.html` | Privacy policy, terms of use and accessibility statement |
| `404.html` | Not-found page |
| `sitemap.xml` | The public pages, for search engines. `build.py` writes it from `PUBLIC`. The sign-in-only pages are marked noindex. |

## Hiding a region

`"hidden_regions"` in `site_config.json` lists regions to hide: `wc` (Westchester), `nyc`, `atx` (Austin), `sf` (San Francisco), `chi` (Chicago), `nash` (Nashville), `la` (Los Angeles), `sea` (Seattle), `mia` (Miami-Dade), `orl` (Orlando), `ral` (Raleigh), `sa` (San Antonio), `lv` (Las Vegas), `bos` (Boston), `mesa` (Mesa), `nola` (New Orleans), `pgh` (Pittsburgh), `cin` (Cincinnati), `btr` (Baton Rouge), `den` (Denver), `ftw` (Fort Worth), `lou` (Louisville), `cbus` (Columbus), `mpls` (Minneapolis). Westchester is hidden for now. A hidden region's page is not built or published, it drops out of the menus, the area picker, the landing page and sign-in routing, and the daily job leaves its rows out of the upload (Westchester's pull is also skipped; other hidden cities are still pulled, so their copies in the repo stay fresh). Its code and data stay in the repo, its rows already in Supabase are left alone, and users keep the areas they picked there (saving the area picker doesn't drop them). To bring it back, take it out of the list and push to `main`.

Sources are in `src/`; `python3 build.py` writes the pages above plus `cc.js` and `cc.css`. **The built pages contain no project data.** After sign-in, the app pages load data from Supabase, and the database returns only rows in the areas the user picked.

## Map and trades

- **Map** (`src/ccmap.js`, used by both apps): town and borough outlines, the user's areas lit up, one circle per project sized by the estimate for the user's trades (orange = call list, gray = filtered out). Zoom with the +/− buttons, Ctrl/⌘ + scroll, a double-click or two fingers; drag to move; click a town or borough to zoom to it. Outlines are in `data/shapes.json`, made by `python3 pull_shapes.py` from NYC Open Data (borough boundaries), Westchester County GIS (municipal boundaries) and Austin Open Data (council districts) DataSF (supervisor districts) the Chicago Data Portal (community areas) Nashville Open Data, LA Open Data and City of Seattle GIS (council districts). Boundaries rarely change, so run it only if they do.
- **Trades**: each account can sell several trades. Estimates, tables and emails add up the selected trades; with one trade everything reads as before. Users pick trades at sign-up (on the areas page) and switch them with the "Selling" menu in the apps. They are saved in `profiles.trades` (add the column with `supabase/2026-11-add-trades.sql` on a database set up before this change).

## Leads, bid timing and contractor profiles

- **Track this lead** (on every job page, from `src/cc.js`): status (to call, called, bid sent, won, lost, passed), a follow-up date, the user's bid and notes. Rows on the lists get a tag for the status and a FOLLOW UP tag when the date comes. `leads.html` lists them all with totals (bids sent, won, win rate) copies them as a spreadsheet, and downloads open follow-ups as a calendar file (`.ics`, one all-day event with a reminder per lead) so they show up in Google, Apple or Outlook calendar (the same file for one lead from its job page: `CC.ics` in `src/cc.js`). It also lists the companies the user follows, with a link to each profile and an Unfollow button. They are kept in the browser and in the account (`profiles.leads`; `supabase/2026-12-add-leads.sql` was run on the live database on 16 Dec 2026, and a new database gets it from `schema.sql`), so they follow the user to other devices; the newer edit of a lead wins.
- **Is it time to bid?** (on every job page): for each trade the user sells, whether it is usually being bought now, later, or probably already, from the job's stage, how long ago the permit was issued and a rule-of-thumb window per trade (`CC.TRADE_WINDOW` in `src/cc.js`, in months after the permit; renovations use 40% of it). Rows in the bidding window get a BID WINDOW tag, and the call list has an "Only jobs in my bid window" button that hides the rest (remembered in the browser).
- **Since your last visit**: each app already marks jobs whose date is on or after the last visit (`<city>-visit`) with a SINCE LAST VISIT tag, and offers "Since last visit only" under Show. `src/cc.js` adds a check by job ID: once a day the browser remembers which job IDs were on the city page (`cc-seen:<region>`), and `CC.isFresh(id)` is true for jobs not on that list. That catches permits the city published late, which the date check misses. The apps use either (`j.fresh`). A summary at the top of the call list counts the new jobs, their value to the user's trades, how many are in the bid window and how many involve companies they follow.
- **Company profiles** (`#pro-NAME`, linked from Repeat players and from each job page): every company or person a city names on its permits, with their phone where published, all their jobs, where they work and the trade contractors on the jobs they build or own. **Follow** tags their jobs on the lists (saved with the leads). Los Angeles publishes no names, so it has none.
- Each app script sets `CC.app = {byId, STAGES, trades, people, row, bind, allJobs}` (`people(j)` lists who is named on a job as `[role, name, phone]`); `cc.js` adds the tags, panels and profile pages, so the apps' own layouts don't change.

## How access works

- **Supabase** handles accounts and stores the data. Tables and rules: `supabase/schema.sql`.
- `profiles.areas` holds each user's picks (`nyc:Brooklyn`, `atx:District 9`, `wc:Yonkers`, ...), `profiles.trades` the trades they sell and `profiles.leads` the jobs they track. Users can change only those three columns.
- `profiles.has_access` is the paywall switch. It is `true` for everyone for now; payments will set it later. Users cannot change it.
- `projects` and `area_info` (town contacts) can be read only by signed-in users with access, and only for their areas. Signed-out visitors can read nothing.
- `push_supabase.py` uploads the data with the secret key. The daily job runs it after the pulls.

## Privacy policy: what was checked (16 Dec 2026)

How each claim in `src/privacy.html` was checked, so the policy can be kept true as the site changes:

- **Third parties loaded by the browser:** the Content-Security-Policy that `build.py` writes allows scripts only from the site and `cdn.jsdelivr.net`, fonts only from the site, and connections only to the site and the Supabase project. No analytics, ads, trackers or embeds can load. Links to city open-data portals are ordinary links.
- **jsDelivr:** serves only `@supabase/supabase-js`, pinned to one version with a `sha384` integrity hash, and only on the sign-in and app pages (`login`, `areas`, `leads` and the city pages). The landing, privacy, terms, accessibility and 404 pages load nothing from it.
- **Keys:** the built site holds only the `sb_publishable_` key; no secret or service-role key appears in any built file.
- **Access:** signed out, the publishable key can read no table (`projects`, `meta`, `area_info` and `profiles` all return 401). The schema lets signed-in users read only their own profile and the projects and area info for their areas (`can_see`), and update only `areas`, `trades` and `leads` on their own profile.
- **Encryption:** `http://` redirects to `https://`, and GitHub Pages sends `Strict-Transport-Security`.
- **Database advisor (16 Dec 2026):** Supabase's security and performance checks are clean apart from two expected warnings. `can_see` must stay callable by signed-in users because the data rules use it, and it only answers for the caller's own account. Leaked-password protection needs the Supabase Pro plan (the Management API refused it on the free plan, 16 Dec 2026). The trigger functions `handle_new_user` and Supabase's `rls_auto_enable` were made uncallable through the API. Logs showed no server errors.
- **Region:** confirmed 16 Dec 2026 through the Supabase project API: `us-east-2` (Ohio), which matches "eastern United States".
- **Sign-in settings (checked through the Management API, 16 Dec 2026):** the minimum password length was raised from 6 to 8 to match the sign-in page. New accounts must confirm their email before they can log in (`mailer_autoconfirm` off since 16 Dec 2026; tested: the confirmation email arrives through Resend). **Sign-in emails go through Resend** (set up 16 Dec 2026): SMTP `smtp.resend.com:465`, user `resend`. The password is a Resend API key named "Supabase auth emails (contract-connect)", which can only send from the verified domain `rezcagroup.com`. The sender is Contract Connect `<noreply@rezcagroup.com>` and the limit is 30 emails an hour. To replace the key, create a new sending-only key in Resend, paste it in Supabase under Authentication → Emails → SMTP settings, then delete the old one.

## One-time setup

1. Create a Supabase project (East US region).
2. In Supabase, open **SQL Editor**, paste `supabase/schema.sql` and run it.
3. In **Authentication -> URL Configuration**, set **Site URL** to `https://rezcagroup.github.io/contract-connect/` and add `https://rezcagroup.github.io/contract-connect/**` to the redirect URLs, so confirmation and reset emails link back to the site.
4. Put the **Project URL** and **publishable key** in `site_config.json`. Both are public. The build refuses a secret key there.
5. In GitHub: **Settings -> Secrets and variables -> Actions**, add `SUPABASE_URL` and `SUPABASE_SECRET_KEY` (the secret key, `sb_secret_...`). Never commit the secret key.
6. Run the **Refresh and publish** workflow once (Actions tab) to upload the data.

To look up a user or switch off someone's access: Supabase **Table Editor -> profiles**.

### Deleting an account (privacy requests)

The privacy policy promises to delete an account within 30 days of a request emailed from the account's address, with "Delete my account" in the subject.

1. Check the request came from the email address on the account (Supabase **Authentication -> Users**, search by email).
2. In **Authentication -> Users**, open the user and choose **Delete user**. The `profiles` row (areas, trades, access flag) is removed with it: `profiles.id` references `auth.users` with `on delete cascade` (`supabase/schema.sql`). No other table holds per-user data.
3. Reply to confirm the deletion, and keep a note of the date of the request and of the deletion.

For a request to see or correct data, the account's email, areas, trades and access flag are all in **Table Editor -> profiles**.

---

# Data sources and the apps

Twenty-four city apps, same idea: find private construction jobs at the earliest public moment, size each trade's slice, and show who to contact.

- `westchester.html`: Westchester County, from County Planning Board referrals (described below; hidden for now).
- `nyc.html`: New York City's five boroughs, from Department of Buildings filings (see "NYC").
- `austin.html`: Austin's ten council districts, from site plans and building permits (see "Austin").
- `sf.html`: San Francisco's eleven supervisor districts, from Department of Building Inspection filings (see "San Francisco").
- `chicago.html`: Chicago's 77 community areas, from Department of Buildings permits (see "Chicago").
- `nashville.html`: Nashville's 35 council districts, from Metro Codes permit applications and permits (see "Nashville").
- `la.html`: Los Angeles's 15 council districts, from LADBS building permit submissions (see "Los Angeles").
- `seattle.html`: Seattle's 7 council districts, from SDCI building permits and land use applications (see "Seattle").
- `miami.html` and `orlando.html`: Miami-Dade County's 13 commission districts and Orlando's 6 commissioner districts (see "Florida").
- `raleigh.html`: Raleigh's 18 planning areas (see "Raleigh").
- `sanantonio.html`, `lasvegas.html`, `boston.html`: San Antonio's 10 council districts, Las Vegas's 6 wards and Boston's 26 neighborhoods (see "San Antonio, Las Vegas and Boston").
- `mesa.html`, `neworleans.html`: Mesa's 6 council districts and New Orleans' 5 council districts, A to E (see "Mesa and New Orleans").
- `pittsburgh.html`, `cincinnati.html`, `batonrouge.html`: Pittsburgh's 9 council districts, Cincinnati's 50 neighborhoods and East Baton Rouge's 12 Metro Council districts (see "Pittsburgh, Cincinnati and Baton Rouge").
- `denver.html`: Denver's 11 council districts (see "Denver").
- `fortworth.html`, `louisville.html`: Fort Worth's 10 council districts (2 to 11) plus "Not yet mapped", and Louisville's 26 Metro Council districts (see "Fort Worth and Louisville").
- `columbus.html`, `minneapolis.html`: Columbus's 9 council districts and Minneapolis's 13 wards (see "Columbus and Minneapolis" at the end).

The account bar shows only the cities a user picked (cities are chosen once, at sign-up), with short labels when there are more than four.

New cities are added only where the city publishes its permit filings as a live, daily-updated API, as NYC does.

The landing page's city list, city counts and "before the permit" cities come from `AREA_GROUPS` and `CITY_INFO` in `build.py` (region, whether the records show projects before the permit is issued, the records used, and who they name). A new city needs a line in both; the build stops if `CITY_INFO` is missing one.

## Backups

`.github/workflows/backup.yml` backs up what customers enter every Sunday: `public.profiles` (email, cities, trades, access and saved leads), through `backup_profiles.py`. The permit data is not backed up because every refresh pulls it fresh. Passwords are not backed up either.

- **Where:** Actions → Weekly backup → a run → Artifacts. Each backup is kept 90 days. Run it any time with **Run workflow**.
- **Encrypted:** the repository is public, so the file is encrypted with the repository secret `BACKUP_PASSPHRASE` before it is stored. Keep that passphrase somewhere safe outside GitHub (a password manager): without it a backup can't be opened. If the secret is missing, the run fails and says so.
- **Open a backup:** unzip the downloaded artifact, then:
  `openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -md sha256 -in contract-connect-backup-DATE.json.enc -out profiles.json` (it asks for the passphrase).
- **Restore:** `SUPABASE_URL=... SUPABASE_SECRET_KEY=... python3 backup_profiles.py restore profiles.json`. Each account gets its cities, trades, access and leads back, matched by email. Accounts that don't exist yet are listed: once those customers sign up again, run it once more.

## Westchester

A single-page lead tool built from Westchester County Planning Board referrals. Every town in the county must send bigger land-use cases (site plans with 5,000+ sq ft of floor area, or 10,000+ sq ft of land disturbance) to the County Planning Board, so the referral list is a county-wide feed of new construction projects, months before a building permit.

The Westchester app is `westchester.html` (built from `src/body.html` and `src/script.js`).

## What it does

- **Call list:** private projects with a real building (5,000+ sq ft or 5+ units), under 250,000 sq ft, filed in the last 90 days by default (NYC: 30). Newest first, NEW tag for the last 14 days.
- **Trade picker:** general contractor, framing and carpentry, concrete, site work, HVAC, electrical, plumbing, roofing, windows and doors, painting. Every estimate, scope and email switches to the selected trades (several can be picked; their estimates add up).
- **Project pages:** full filing description, county review comments, per-trade scope with quotes from the filing, project team found in public records, links to the filing (county PDF where attached), town contacts, and two outreach emails.
- **By town:** planning contacts and phone numbers per municipality.
- **Contact sheet:** copies the call list as CSV.

## Layout

```
westchester.html  built Westchester app (data loads from Supabase after sign-in; not built while Westchester is hidden)
build.py          rebuilds all pages from src/ (no data goes into them)
src/
  head.html       <head> and font links
  css.txt         styles
  body.html       page markup
  script.js       app logic (placeholders __DATA__, __EV__, __ATT__, __TEAM__, __CONTACTS__, __PERMITS__)
data/            pulled files are written by each run and not committed (the repo is public; see .gitignore)
  data.json       referral rows (see field order below)
  ev.json         zoning district and county review comments, keyed by county file id
  att.json        county file id -> [objectid, attachment id] for attached PDFs
  team.json       developer / architect / engineer found in public records (hand-researched, committed)
  contacts.json   town building and planning phones, verified emails and pages (hand-researched, committed)
```

`data.json` row fields, in order: county file id, project name, reviewing board, municipality, approvals sought, floor area (sq ft), land disturbance (sq ft), address, latitude, longitude, county letter date, general land use, housing units, affordable units, commercial sq ft, description, stories, parking spaces, site acres, planning contact, contact title, contact agency.

## Refreshing the data

Source: Westchester County Department of Planning, Planning and Zoning Referrals
(`Westchester_County_Referrals_2_view` ArcGIS feature service; layer 0 = referrals, table 2 = county comments).

Refresh (needs network access to `services.arcgis.com`, no key):

```
python3 pull_westchester.py        # last 365 days; pass a number for a different window
python3 build.py
```

The published site is refreshed every morning without this (see "Automatic refresh" below). `pull_westchester.py` keeps site plans, subdivisions, special permits and use variances that state some scope (floor area, land disturbance, housing units or commercial floor area). It writes `data/data.json`, `data/ev.json` and `data/att.json`, and stamps `PULLED` and `TODAY` in `src/script.js`. `team.json` and `contacts.json` are hand-researched and left alone; the script lists any municipality that has referrals but no entry in `contacts.json`.

## Town permit records

Seven municipalities (New Rochelle, North Castle, White Plains, Lewisboro, Mount Kisco, Dobbs Ferry, Bronxville) show each property's permit applications, permits and certificates of occupancy on their public CitySquared page. Project pages in those towns link to CitySquared with the address to search.

There is no automated lookup: citysquared.com blocks automated browsers, so permits are checked by hand. The page can still show permit data if `data/permits.json` is filled from an approved source (for example, a data export from a town or from Municity). The format is described at the top of the permit code in `src/script.js`. Each project then gets a stage tag (APPLIED TO TOWN, PERMIT ISSUED, CO ISSUED), a "Town permit record" table, and the town's applicant name. Survey of which towns publish what: `docs/westchester-permit-survey.md`.

## Automatic refresh

`.github/workflows/refresh.yml` runs three times a day, at 08:43, 11:43 and 14:43 UTC (about 3-4, 6-7 and 9-10 am New York; GitHub often starts scheduled runs late, so a later run just republishes with the latest data), on every push to `main`, and on demand from the Actions tab. It pulls fresh NYC filings (`pull_nyc.py`), Austin site plans and permits (`pull_austin.py`), San Francisco filings (`pull_sf.py`), Chicago permits (`pull_chicago.py`), Nashville permits (`pull_nashville.py`), Los Angeles submissions (`pull_la.py`), Seattle permits (`pull_seattle.py`), Miami-Dade permits (`pull_miami.py`), Orlando applications (`pull_orlando.py`), Raleigh permits (`pull_raleigh.py`), San Antonio (`pull_sanantonio.py`), Las Vegas (`pull_lasvegas.py`), Boston (`pull_boston.py`), Mesa and New Orleans permits (`pull_mesa.py`, `pull_neworleans.py`), Pittsburgh, Cincinnati and Baton Rouge permits (`pull_pittsburgh.py`, `pull_cincinnati.py`, `pull_batonrouge.py`), Denver permits (`pull_denver.py`), Fort Worth and Louisville permits (`pull_fortworth.py`, `pull_louisville.py`), Columbus and Minneapolis permits (`pull_columbus.py`, `pull_minneapolis.py`) and, unless Westchester is hidden, Westchester referrals (`pull_westchester.py`), uploads them to Supabase, rebuilds the pages and publishes them to GitHub Pages at https://rezcagroup.github.io/contract-connect/. Nothing is committed back; the fresh data goes only to the published site. If the county service is down, the Westchester page is published from the data already in the repo. Publishing to GitHub Pages sometimes fails on GitHub's side ("No artifacts named github-pages were found"); the workflow then tries again after 1 minute and after 3 more, and only a failed third try fails the run. If a run still fails, start a new run from the Actions tab rather than re-running the failed one: a re-run finds two copies of the site files and fails. Running the pull scripts by hand and committing is only needed to update the copies in the repo. The upload keeps a city's live rows, with a warning in the run, when the new pull comes back older than what is live or with fewer than 80% of the live projects (for cities with at least 50): a source that is half down can otherwise return a partial list, as NYC's did on December 5. If a city really did shrink, start a run from the Actions tab with **Allow shrink** ticked.

## Estimates

Referrals carry no construction cost. Value = floor area x hard cost per sq ft (default $450, adjustable on the Call list tab). A general contractor's figure is the full construction cost (it covers every other trade, so picking GC with other trades still shows the full cost). Each other trade is a rule-of-thumb share of hard cost (framing and carpentry 9%); site work has a floor of $12 per sq ft of disturbed land. Scope lines not stated in the filing are tagged "typical, not stated". These are for qualifying leads, not for bidding.

Where a referral gives housing units but no floor area, the project is tagged NO FLOOR AREA and gets no dollar estimate (it is left out of the dollar totals rather than guessed). It still qualifies on its unit count, and is cut as too big above 200 units. `src/script.js` also repairs words the county feed runs together ("ValerieMonastra", "orUse") when the data loads; words joined in all lower case ("isproposing") are left as they are.

## NYC

`nyc.html` is built from two NYC Open Data datasets (Socrata API, no key needed):

- `w9ak-ipjd` DOB NOW: Build – Job Application Filings: the lead. Owner, architect or engineer, filing representative, size, units, filed cost, description, live status.
- `rbx6-tga4` DOB NOW: Build – Approved Permits: names the general contractor once one holds a permit.
- `t8hj-ruu2` DOB License Info: the business phone and email that general contractors and filing representatives registered with DOB. Owners, architects and engineers have no published contact.

Refresh (needs network access to `data.cityofnewyork.us`):

```
python3 pull_nyc.py        # last 180 days; pass a number for a different window
python3 build.py
```

`pull_nyc.py` keeps initial filings (`-I1`) for New Building and Alteration-CO jobs, plus plain Alterations with a filed cost of $500,000 or more, and writes `data/nyc.json`. Set `NYC_APP_TOKEN` to avoid rate limits. The page computes "days ago" from the real date and warns when the pull is more than 3 days old.

How the NYC page differs from Westchester:

- **Stage is real.** Filed, in plan review, approved, permit issued, signed off, from the DOB status.
- **The owner is in the record.** Touch 1 goes to the owner; Touch 2 goes to the architect or engineer, or to the GC if one is on a permit.
- **Value.** Alterations use the cost filed with DOB (often understated). New buildings have no filed cost, so they use floor area x cost per sq ft (default $500).
- **Units.** A plain alteration reports the whole building's units, so only units a job adds are counted.
- **Cuts.** Private owner and not withdrawn; 5,000+ sq ft, 5+ new units or $500K+ filed cost; under 250,000 sq ft and $50M; filed in the chosen window and not signed off. Borough and stage filters sit on top.
- **Cost tiers.** The base cost per sq ft is scaled 75% for 1 to 3 family houses and 115% for 7+ stories.
- **Since last visit.** The browser remembers the last visit date and marks jobs filed since.
- **Repeat players tab.** Owners, design firms and GCs with more than one job on the call list.

Source files: `src/nyc_body.html`, `src/nyc_script.js` (placeholder `__NYC__`); head and styles are shared with Westchester.

### Daily refresh and hosting

`.github/workflows/refresh.yml` pulls the NYC data every morning, uploads it to Supabase, rebuilds the pages and publishes them with GitHub Pages. The published pages hold no data. Nothing is committed back to the repo, so `data/nyc.json` in git is only as fresh as the last manual pull.

## Approval guide

`docs/how-projects-get-approved.pdf` is a 10-page flowchart of how a private project gets approved and built, Westchester on pages 1-5 and NYC on pages 6-10. It was last checked against the law in November 2026; re-check it before publishing any of it to customers, since the rules change. It is the template for researching a new market: find that area's earliest public filing and the steps after it. The source is `docs/how-projects-get-approved.html`: edit the `PAGES` list in the script near the top of that file, then run `node docs/print_pdf.cjs` (needs Playwright) to reprint the PDF.

## Austin

`austin.html` is built from two City of Austin Open Data datasets (Socrata API, no key needed):

- `mavg-96ck` Site Plan Cases: the earliest public step. Every commercial or multifamily project that builds on a site files a site plan before it can get a building permit. It names the owner and the applicant (usually the civil engineer), each with a phone number. It states no size or cost.
- `3syk-w9eu` Issued Construction Permits: building permits (BP) with valuation, floor area, housing units and floors, the general contractor with phone, and the electrical, mechanical and plumbing permits (EP, MP, PP) with each trade contractor and phone. A trade permit has the building permit's number with a different suffix (`2026-012345 BP` / `2026-012345 EP`).

Refresh (needs network access to `data.austintexas.gov`):

```
python3 pull_austin.py     # building permits issued in the last 180 days; site plans filed in the last 365
python3 build.py
```

`pull_austin.py` writes `data/austin.json`, one project per property (Travis Central Appraisal District id):

- **Permitted projects.** Building permits for new buildings, additions, shells and remodels with $500,000+ valuation, 5,000+ sq ft or 5+ homes. Several permits on one property (buildings, phases) are added together. If the property had a site plan filed before the permit was applied for (up to 5 years back), the project keeps its owner and engineer.
- **Site plans with no building permit yet.** Site plans for buildings and site work (not extensions, boat docks or utility lines) filed in the last year. These are the early leads; they have no dollar figure until a permit states one.

Only projects inside the ten council districts are kept (the city's extraterritorial jurisdiction is left out). Set `AUSTIN_APP_TOKEN` to avoid rate limits.

How the Austin page differs from NYC:

- **Stage.** Site plan filed (intake and completeness check), in review, approved, building permit issued, finaled.
- **Contacts.** Phone numbers come with the records: owner and engineer from the site plan, GC and permit applicant from the building permit, each trade contractor from the trade permits. When the selected trade's permit is already pulled, the project page says so.
- **Value.** The permit's stated valuation; where there is none, floor area x cost per sq ft (default $300, scaled 75% for houses and 115% for 7+ stories).
- **Public work.** City, school district, county, state, university and other public owners are cut, as are site plans for public/civic land use.

Source files: `src/austin_body.html`, `src/austin_script.js` (placeholder `__AUSTIN__`).

## San Francisco

`sf.html` is built from two DataSF datasets (Socrata API on `data.sf.gov`, no key needed):

- `i98e-djp9` Building Permits: every permit application from the day it is filed, with status (filed, approved, issued, complete), estimated cost (or DBI's revised cost, if higher), existing and proposed units and stories, use, construction type, block and lot, and supervisor district. No floor area.
- `3pee-9qhc` Building Permits Contacts: the people and firms on each permit by role (architect, engineer, contractor, permit expediter, authorized agent, project contact), with the contractor's California license number. No phone numbers, emails or owners.

Refresh (needs network access to `data.sf.gov`):

```
python3 pull_sf.py         # last 180 days; pass a number for a different window
python3 build.py
```

`pull_sf.py` keeps new buildings, additions and alterations with $500,000+ cost or 5+ new homes, filed in the window, one row per permit, and writes `data/sf.json`. Follow-up filings on earlier permits (revisions, deferred MEP submittals, as-builts) are left out. Set `SF_APP_TOKEN` to avoid rate limits.

How the San Francisco page differs from NYC:

- **Contacts.** Names and firms only. A contractor's card links to the California license lookup (CSLB), which shows their business phone; the lookup sometimes asks for the license number, which the card shows. Touch 1 goes to the architect (or the agent or expediter); Touch 2 goes to the contractor, when one is named.
- **Value.** Always the cost estimated on the permit; there is no cost-per-square-foot setting.
- **Public work.** DBI doesn't publish owners, so public work is cut where the description or the firms name a public agency.

Source files: `src/sf_body.html`, `src/sf_script.js` (placeholder `__SF__`).

## Chicago

`chicago.html` is built from the City of Chicago Data Portal (Socrata API, no key needed):

- `ydr8-5enu` Building Permits: every permit the Department of Buildings issues, with the reported cost, the work description, community area, ward and property PIN, and up to 15 contacts (owner, architect, general contractor, electrical, plumbing, HVAC and masonry contractors, expediter), each with a city. No floor area, no phone numbers.
- `igwz-8jzy` Boundaries - Community Areas: the names and outlines of the 77 community areas, which users pick as their areas.

Refresh (needs network access to `data.cityofchicago.org`):

```
python3 pull_chicago.py    # last 180 days; pass a number for a different window
python3 build.py
```

`pull_chicago.py` keeps new construction, renovation/alteration and express permits issued in the window with $500,000+ reported cost or 5+ new homes, groups permits at one address into one project (taking the largest cost, since phases repeat it), reads stories and units from the description where stated, and writes `data/chicago.json`. Set `CHICAGO_APP_TOKEN` to avoid rate limits.

How the Chicago page differs from NYC:

- **Later stage.** Chicago publishes permits once issued, not while in review. Stage is permit issued, under inspection, complete.
- **The whole team is named.** Owner, architect, GC and the electrical, plumbing, HVAC and masonry contractors are usually on the permit. Each row shows whether the selected trade is still open (no contractor of that trade on the permit) or already named, and the project page warns when it's named. Trades the city doesn't list (concrete, framing, site work, roofing, windows, painting) are always open.
- **Areas.** 77 community areas; the app shows a dropdown instead of buttons when a user has more than six.

Source files: `src/chicago_body.html`, `src/chicago_script.js` (placeholder `__CHICAGO__`).

## Nashville

`nashville.html` is built from three Nashville Open Data ArcGIS feature services (public, no key needed):

- Building Permit Applications: building permits in plans review, not yet issued (the earliest public step).
- Building Permits Issued: the same permits once issued. Both give type and use, construction cost, a description, parcel, council district, location and one contact name. No phone numbers, no owner.
- Trade Permits: electrical, plumbing and gas/mechanical permits with the trade contractor's company, matched to a building permit by parcel (filed on or after the building permit).

Refresh (needs network access to `services2.arcgis.com`):

```
python3 pull_nashville.py  # last 180 days; pass a number for a different window
python3 build.py
```

`pull_nashville.py` keeps new buildings, additions, rehabs, shells and tenant finish-outs with $500,000+ construction cost, filed or issued in the window, reads floor area, units and stories from the description where stated, and writes `data/nashville.json`.

How the Nashville page differs from NYC:

- **Stage.** In plans review or permit issued.
- **Homes.** About half the jobs are $500K+ new houses, so the call list has a commercial / homes setting.
- **Contacts.** One permit contact (usually the builder) plus the trade contractors; the project page warns when the selected trade's permit is already pulled. Owners come from the parcel viewer link.

Source files: `src/nashville_body.html`, `src/nashville_script.js` (placeholder `__NASHVILLE__`).

## Los Angeles

`la.html` is built from LA Open Data (Socrata API, no key needed):

- `gwh9-jnip` Building and Safety - Building Permits Submitted from 2020 to Present: every permit from the day it's submitted to LADBS, through plan check, to issue, with valuation, floor area, dwelling units added, height, construction type, use, council district, community plan area, neighborhood council and APN. **No names** (owner, applicant, architect or contractor), and LADBS refreshes it **weekly**.
- `pxeu-7j74` LA Council Districts: the 15 district outlines.

Refresh (needs network access to `data.lacity.org`):

```
python3 pull_la.py         # last 180 days; pass a number for a different window
python3 build.py
```

`pull_la.py` keeps new buildings, additions and alterations with $500,000+ valuation or 5+ new homes, leaves out supplemental permits (rechecks and revisions), reads units and stories from the description where the record leaves them blank, tags 2025 wildfire rebuilds, and writes `data/la.json`. Set `LA_APP_TOKEN` to avoid rate limits.

How the Los Angeles page differs from NYC:

- **No names.** Each project links to the LA County Assessor (owner of record, by APN), the LADBS permit report (applicant and any contractor on file) and ZIMAS. The email is addressed to the owner, to fill in. The "Repeat players" tab is "Hot spots": community plan areas, neighborhood councils and ZIP codes with several jobs.
- **Wildfire rebuilds.** Tagged, with a call-list setting to show only rebuilds or leave them out.
- **Stage.** Submitted, plan check, ready to issue, permit issued, complete, from the LADBS status.

Source files: `src/la_body.html`, `src/la_script.js` (placeholder `__LA__`).

## Seattle

`seattle.html` is built from Seattle Open Data (Socrata API, no key needed):

- `76t5-zqzr` Building Permits (SDCI): every permit from the day the application is accepted, through review and corrections, to issue, with estimated cost, housing units added, description, permit class and type, related land use case, a link to the Seattle Services Portal record and the location. A contractor company is named on only a few.
- `ht3q-kdvx` Land Use Permits: Master Use Permits, filed before the building permit. Kept when no building permit on the list points to them, and when they're a building job (not a lot split, unit-lot subdivision, boundary adjustment or fee change).
- `m8qx-ubtq` (data.wa.gov) L&I Contractor License Data: the phone for a named contractor.

Refresh (needs network access to `data.seattle.gov` and `data.wa.gov`, and `data/shapes.json` with the Seattle districts):

```
python3 pull_seattle.py    # building permits from the last 180 days, land use from the last 365
python3 build.py
```

Seattle's permits don't name a council district, so `pull_seattle.py` places each one in a district by its location, using the outlines in `data/shapes.json` (made by `python3 pull_shapes.py sea`). Set `SEATTLE_APP_TOKEN` to avoid rate limits.

How the Seattle page differs from NYC:

- **Almost no names.** No owner, applicant or architect; a contractor on a few permits (with an L&I phone where it matches). Each project links to its Seattle Services Portal record (applicant and contacts on file) and the King County parcel viewer (owner of record). The "Repeat players" tab is "Hot spots": districts, ZIP codes and any repeat contractor.
- **Stage.** Land use review, building permit review, ready to issue, permit issued, complete.

Source files: `src/seattle_body.html`, `src/seattle_script.js` (placeholder `__SEATTLE__`).

## Florida (Miami-Dade and Orlando)

Both cities share one page: `src/fl_body.html` and `src/fl_script.js`. Each pull script writes the same row format (stage, kind, contacts with phones, trade contractors and record links are worked out in Python), and `FL_CITIES` in `build.py` sets the city name, districts, stage names and page text.

**Miami-Dade** (`pull_miami.py`), from Miami-Dade County's ArcGIS services:

- Building Permits Issued By Miami-Dade County: every building permit the county issues (mostly unincorporated Miami-Dade), with estimated value, use, square footage, units, floors, scope categories, owner, architect, and the contractor with Florida license number and phone. **Issued permits only.**
- Property Point View: each folio's location and the owner's mailing address. The permits carry no location, so each is placed in a commission district by its parcel point (outlines from `python3 pull_shapes.py mia`).

Permits under one master permit (a building's windows, roof and so on, each repeating the project's value) are one project: the value is counted once and the other permits' contractors are listed as trade contractors. A project whose only permit is for one trade is labeled as that trade's job, and its contractor as that trade's contractor, not the GC. Roof-only, fence, demolition and event permits are left out.

**Orlando** (`pull_orlando.py`), from `data.cityoforlando.net` (Socrata):

- `ryhf-m453` Permit Applications: every application from the day it's processed, through review cycles, to issue and certificate of occupancy, with estimated cost, square footage, project name, work type, commissioner district, property owner and contractor (company, qualifier, address, phone). Electrical, mechanical, plumbing and fire permits at the same parcel name the trade contractors.
- The portal's firewall refuses a `$where` that combines several quoted conditions with AND, so the application type is sent as a plain column filter.
- The records carry no coordinates; the US Census batch geocoder places each address (about two thirds match). Orange County's own address lookups (`ocgis4.ocfl.net`, `PUBLIC_SITUS_ADDRESS_LOC`, then `PublicCompositeLoc_AGO`) place most of the rest, mostly new streets around Lake Nona and the airport; a county point is kept only if it falls in the permit's commissioner district. About 7 of 274 jobs stay off the map, still on every list.

Refresh:

```
python3 pull_miami.py      # issued in the last 180 days
python3 pull_orlando.py    # processed in the last 180 days
python3 build.py
```

## Raleigh

`raleigh.html` uses the same shared page as Miami-Dade and Orlando (`FL_CITIES` in `build.py`, with `florida=False`, which leaves out the Florida trade notes). `pull_raleigh.py` reads the City of Raleigh's "Building Permits Issued Past 180 Days" ArcGIS service: every building permit issued in the last 180 days, with estimated cost, square footage, stories, housing units, project name and description, the parcel owner with mailing address, and the contractor with phone, email and NC license. **Issued permits only.**

The areas are Raleigh's 18 Citizen Advisory Council planning areas ("Five Points", "Midtown" ...): the council-district layer is on a server this project can't reach, and the permits don't name an area, so each permit is placed by its location (outlines from `python3 pull_shapes.py ral`). That layer also lists council chairs' personal contacts; they are not used.

```
python3 pull_raleigh.py
python3 build.py
```

## San Antonio, Las Vegas and Boston

All three use the shared page (`FL_CITIES` in `build.py`, `florida=False`).

- **San Antonio** (`pull_sanantonio.py`, CKAN on `data.sanantonio.gov`, dataset `building-permits`): Commercial Project Applications from the day they're submitted (declared valuation, floor area, project name, council district, location and the primary contact, a person and company), plus issued commercial permits. An issued permit at an application's address moves that project to "permit issued"; several applications at one address are one project. The city's review-track prefixes ("Complex Plans - ", "EXPRESS - ") are dropped from project names. No phones or owners; the Bexar Appraisal District link shows the owner. The city states no valuation on house applications, so this is commercial work only.
- **Las Vegas** (`pull_lasvegas.py`, City of Las Vegas ArcGIS): issued building permits (new buildings, multifamily, tenant improvements, over-the-counter; grading, fences, signs and pools left out) with declared valuation, the applicant (usually the contractor's company), the parcel owner with mailing address and the Nevada contractor license numbers. The city's parcel layer (`CLV_PARCELS_POLY`) gives each permit's ward and map location. City of Las Vegas only, not unincorporated Clark County.
- **Boston** (`pull_boston.py`, Analyze Boston): approved building permits with declared valuation, work type, description, square footage and applicant; the FY2026 property assessment (resource `ee73430d-...`) adds each parcel's owner and mailing address; electrical, plumbing and fire alarm permits at the same parcel are listed as trade contractors. Each permit is placed in one of 26 neighborhoods by location (outlines from `python3 pull_shapes.py bos`). Update the assessment resource id when the city publishes a new fiscal year.

```
python3 pull_sanantonio.py
python3 pull_lasvegas.py
python3 pull_boston.py
python3 build.py
```

## Mesa and New Orleans

Both use the shared page (`FL_CITIES` in `build.py`, `florida=False`).

- **Mesa, Arizona** (`pull_mesa.py`, Socrata on `data.mesaaz.gov`, dataset `dzpk-hxfb`): every building permit from the day it's opened, updated daily, with total valuation, type of work, project name and description, square footage, dwelling units, council district, location, the applicant, and the contractor with phone, email and Arizona ROC license. "Fees Due" and "Fees Paid" permits are shown as "Not yet issued", the earliest stage. No owners are published; the Maricopa County Assessor link covers that. Mesa adds the valuation days or weeks after a permit is opened, so new commercial and multifamily permits with no valuation yet are also kept when their name or description reads as a new building, a big addition or 5+ units; the page lists them on the call list as "value not stated yet" and leaves them out of the dollar totals.
- **New Orleans** (`pull_neworleans.py`, Socrata on `data.nola.gov`, dataset `rcm3-fn58`): issued new construction and renovation permits of $250K+ (the other cities use $500K; New Orleans has few large permits) with construction value, description, land use, owner, applicant and contractor. Electrical, HVAC, gas, generator, elevator, roofing and hood permits at the same parcel (PIN) are listed as trade contractors; their stated value repeats the whole project's, so they aren't rows of their own. Most permits don't name a council district, so each is placed in District A to E by location (outlines from `python3 pull_shapes.py nola`, dataset `d49t-wy6p`). Published once issued, not in review.

```
python3 pull_mesa.py
python3 pull_neworleans.py
python3 build.py
```

## Pittsburgh, Cincinnati and Baton Rouge

All three use the shared page (`FL_CITIES` in `build.py`, `florida=False`) and publish permits once issued.

- **Pittsburgh** (`pull_pittsburgh.py`, WPRDC CKAN, PLI Permits resource `f4d1177a-...`): building permits of $250K+ (lower than most cities' $500K, as Pittsburgh has few large permits) with total project value, work type, description, council district (1 to 9), neighborhood and location. Building permits name no owner or contractor, so the pull adds the owner's mailing address from the Allegheny County Property Assessments (resource `65855e14-...`; the county publishes no owner names, so the address stands in for the name) and lists the contractors on electrical, mechanical, sprinkler and fire alarm permits at the same parcel. Owners whose mailing address is the City-County Building, the County Courthouse or the Housing Authority are marked public.
- **Cincinnati** (`pull_cincinnati.py`, Socrata on `data.cincinnati-oh.gov`, dataset `uhjb-xac9`): building permits (new, addition, alteration, repair) with estimated cost, use group, square footage, units, the contractor's company and a link to the permit on CAGIS. HVAC, plumbing, fire protection and elevator permits at the same parcel are trade contractors. Placed in one of 50 statistical neighborhoods by location (`python3 pull_shapes.py cin`); the US Census geocoder places the few without a location. No owners; the Hamilton County Auditor link covers that.
- **Baton Rouge** (`pull_batonrouge.py`, Socrata on `data.brla.gov`, dataset `7fq7-8j7r`): East Baton Rouge Parish new building, addition, remodel and shell build-out permits of $250K+ (lower than most cities' $500K, as the parish has few large permits) with project value, description, owner, applicant and contractor (company, qualifying person, address). Trade permits at the same address are trade contractors, and a later occupancy permit there marks the job complete. Placed in one of 12 Metro Council districts by location (`python3 pull_shapes.py btr`).

```
python3 pull_pittsburgh.py
python3 pull_cincinnati.py
python3 pull_batonrouge.py
python3 build.py
```

## Denver

Uses the shared page (`FL_CITIES` in `build.py`, `florida=False`).

- **Denver** (`pull_denver.py`, Denver Open Data ArcGIS): the Residential (`ODC_DEV_RESIDENTIALCONSTPERMIT_P`) and Commercial (`ODC_DEV_COMMERCIALCONSTPERMIT_P`) Construction Permits, issued with $500K+ valuation: new buildings, additions, alterations and tenant finishes, repairs, foundations and other structures (change-of-contractor and special event permits left out). Each names the contractor; the parcel layer (`ODC_PROP_PARCELS_A`) adds the owner and mailing address by schedule number. A final or certificate of occupancy date marks the job finaled. Placed in one of 11 council districts by location (`python3 pull_shapes.py den`; the two at-large seats have no district and are skipped). Published once issued; no phones.

```
python3 pull_denver.py
python3 build.py
```

## Fort Worth and Louisville

Both use the shared page (`FL_CITIES` in `build.py`, `florida=False`).

- **Fort Worth** (`pull_fortworth.py`, City of Fort Worth ArcGIS `CIVIC/Permits` MapServer layer 0): residential and commercial building permit applications (new, addition, remodel) with $500K+ job value, from the day filed: in review, approved, issued, finaled (void and withdrawn left out). The owner is on most; no contractor or phone is published. Buildings filed under one project name at one address are one row with their values added up. Placed in council districts 2 to 11 by location (the mayor holds seat 1; `python3 pull_shapes.py ftw`). The US Census geocoder places the few the city didn't; new projects the city hasn't given an address ("FOR REVIEW ONLY WAY") are listed under the area "Not yet mapped", off the map. On new subdivision lots the city sometimes still shows itself as owner; those houses get no owner and aren't marked public.
- **Louisville** (`pull_louisville.py`, Louisville Metro ArcGIS `active_construction_permits`): new, addition, alteration and foundation permits with $250K+ project cost (lower than most cities' $500K, as Louisville has few large permits) and the contractor where named (about half). Electrical, HVAC and fire protection permits at the same address are trade contractors. 26 Metro Council districts from the permit (location as a fallback; `python3 pull_shapes.py lou`). The city lists only active permits, so completed ones drop off; no owners or phones.

```
python3 pull_fortworth.py
python3 pull_louisville.py
python3 build.py
```

## Columbus and Minneapolis

Both use the shared page (`FL_CITIES` in `build.py`, `florida=False`) and publish permits once issued; no phones.

- **Columbus, Ohio** (`pull_columbus.py`, City of Columbus ArcGIS `Building_Permits`): structural permits (new structures, additions, alterations, foundations, damage repair; roof, siding and window permits left out) with $500K+ value, the applicant (company and person, often the contractor, sometimes the architect) and a link to the permit record. Electrical, mechanical, plumbing and fire protection permits at the same parcel are trade contractors (their applicant). 9 council districts by location (`python3 pull_shapes.py cbus`). No owners; the Franklin County Auditor link covers that.
- **Minneapolis** (`pull_minneapolis.py`, City of Minneapolis ArcGIS `CCS_Permits`): commercial and residential new, addition and remodel permits with $500K+ value; the owner (`fullName`), the contractor (the applicant, with address), and the architect or engineer when the reviewer's notes name one. Mechanical and plumbing permits at the same parcel are trade contractors. Phones (and emails) come from the Minnesota Department of Labor and Industry license exports (`secure.doli.state.mn.us/ccld/data`, residential contractors, contractor registrations, electrical, plumbing and mechanical), matched on the exact business name after dropping LLC/Inc/Co and the like: about 101 of 105 jobs. 13 wards (2022 boundaries) from the permit, location as a fallback (`python3 pull_shapes.py mpls`).

```
python3 pull_columbus.py
python3 pull_minneapolis.py
python3 build.py
```
