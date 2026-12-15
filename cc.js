// Contract Connect: shared sign-in, area and data code for every page after the landing page.
// build.py fills https://oalgkxghwxosmmjirzti.supabase.co and sb_publishable_D1Kdu9-RiZa8eXasvXWlCw_G2Dnq-uz from site_config.json. The publishable key is meant to be public:
// what a user can read is decided by the database rules in supabase/schema.sql, not by this file.
(function(){
const SB_URL = "https://oalgkxghwxosmmjirzti.supabase.co", SB_KEY = "sb_publishable_D1Kdu9-RiZa8eXasvXWlCw_G2Dnq-uz";
const CC = window.CC = {};
CC.configured = /^https:\/\//.test(SB_URL) && SB_KEY.length > 20;
// keepalive lets a save that starts as the user leaves the page still finish.
CC.sb = CC.configured && window.supabase ? window.supabase.createClient(SB_URL, SB_KEY, {global:{fetch:(u,o={})=>fetch(u, o.method==='PATCH' ? {...o, keepalive:true} : o)}}) : null;
const esc = s => String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
CC.esc = esc;
CC.STACK = '<a class="cc-mark stack" href="index.html"><img class="cc-ic" src="assets/icon.png" alt="" width="512" height="512"><span class="c1">Contract</span> <span class="c2">Connect</span><span class="cc-tag">FIND\nBID\nWIN</span></a>';
// Every region the site knows. build.py fills ["wc"] from "hidden_regions" in site_config.json: a hidden region keeps its
// code and data but drops out of the navigation, the area picker and sign-in routing (its page isn't published).
CC.ALL_REGIONS = {nyc:{name:'New York City', short:'NYC', page:'nyc.html', unit:'boroughs', one:'borough'},
  atx:{name:'Austin', short:'Austin', page:'austin.html', unit:'council districts', one:'council district'},
  sf:{name:'San Francisco', short:'SF', page:'sf.html', unit:'supervisor districts', one:'supervisor district'},
  chi:{name:'Chicago', short:'Chicago', page:'chicago.html', unit:'community areas', one:'community area'},
  nash:{name:'Nashville', short:'Nashville', page:'nashville.html', unit:'council districts', one:'council district'},
  la:{name:'Los Angeles', short:'LA', page:'la.html', unit:'council districts', one:'council district'},
  sea:{name:'Seattle', short:'Seattle', page:'seattle.html', unit:'council districts', one:'council district'},
  mia:{name:'Miami-Dade', short:'Miami', page:'miami.html', unit:'commission districts', one:'commission district'},
  orl:{name:'Orlando', short:'Orlando', page:'orlando.html', unit:'commissioner districts', one:'commissioner district'},
  ral:{name:'Raleigh', short:'Raleigh', page:'raleigh.html', unit:'planning areas', one:'planning area'},
  sa:{name:'San Antonio', short:'S.A.', page:'sanantonio.html', unit:'council districts', one:'council district'},
  lv:{name:'Las Vegas', short:'Vegas', page:'lasvegas.html', unit:'wards', one:'ward'},
  bos:{name:'Boston', short:'Boston', page:'boston.html', unit:'neighborhoods', one:'neighborhood'},
  mesa:{name:'Mesa', short:'Mesa', page:'mesa.html', unit:'council districts', one:'council district'},
  nola:{name:'New Orleans', short:'NOLA', page:'neworleans.html', unit:'council districts', one:'council district'},
  pgh:{name:'Pittsburgh', short:'Pgh', page:'pittsburgh.html', unit:'council districts', one:'council district'},
  cin:{name:'Cincinnati', short:'Cincy', page:'cincinnati.html', unit:'neighborhoods', one:'neighborhood'},
  btr:{name:'Baton Rouge', short:'BR', page:'batonrouge.html', unit:'council districts', one:'council district'},
  den:{name:'Denver', short:'Denver', page:'denver.html', unit:'council districts', one:'council district'},
  ftw:{name:'Fort Worth', short:'FTW', page:'fortworth.html', unit:'council districts', one:'council district'},
  lou:{name:'Louisville', short:'Lou', page:'louisville.html', unit:'council districts', one:'council district'},
  cbus:{name:'Columbus', short:'Cbus', page:'columbus.html', unit:'council districts', one:'council district'},
  mpls:{name:'Minneapolis', short:'Mpls', page:'minneapolis.html', unit:'wards', one:'ward'},
  wc:{name:'Westchester', short:'Westchester', page:'westchester.html', unit:'towns', one:'town'}};
CC.HIDDEN = ["wc"];
CC.REGIONS = Object.fromEntries(Object.entries(CC.ALL_REGIONS).filter(([k])=>!CC.HIDDEN.includes(k)));
CC.ASSUME_KEYS = ['wcl-assume','nyc-assume','atx-assume','sf-assume','chi-assume','nash-assume','la-assume','sea-assume','mia-assume','orl-assume','ral-assume','sa-assume','lv-assume','bos-assume','mesa-assume','nola-assume','pgh-assume','cin-assume','btr-assume','den-assume','ftw-assume','lou-assume','cbus-assume','mpls-assume'];  // each app's saved settings in this browser

function notReady(){
  document.body.className = 'cc-page';
  document.body.innerHTML = `<div class="cc-center"><div class="cc-card">${CC.STACK}<h1>Almost ready</h1>
    <p>Accounts aren't switched on yet. Add the Supabase project URL and publishable key to <code>site_config.json</code> and rebuild.</p>
    <p><a href="index.html">← Back to the home page</a></p></div></div>`;
}
CC.notReady = notReady;

CC.session = async () => { if(!CC.sb) return null; const {data} = await CC.sb.auth.getSession(); return data.session; };

// Send signed-out visitors to the log-in page, then bring them back here.
CC.requireUser = async () => {
  if(!CC.sb){ notReady(); throw new Error('not configured'); }
  const s = await CC.session();
  if(!s){ location.replace('login.html?next=' + encodeURIComponent(location.pathname.split('/').pop() + location.hash)); throw new Error('signed out'); }
  return s.user;
};

// The trades a user can sell. Keys match TRADES in both apps.
CC.TRADES = {gc:'General contractor', frame:'Framing & carpentry', concrete:'Concrete', site:'Site work', hvac:'HVAC', elec:'Electrical', plumb:'Plumbing', roof:'Roofing', windows:'Windows & doors', paint:'Painting'};

CC.profile = async () => {
  const {data, error} = await CC.sb.from('profiles').select('*').maybeSingle();
  if(error) throw error;
  const p = data || {areas:[], has_access:true};
  p.trades = (p.trades||[]).filter(k=>CC.TRADES[k]);
  return p;
};
// Save profile fields. If the trades column hasn't been added yet (supabase/schema.sql), save the rest without it.
CC.saveProfile = async (user, fields) => {
  let {error} = await CC.sb.from('profiles').update(fields).eq('id', user.id);
  if(error && 'trades' in fields && /trades/.test(error.message||'')){
    const {trades, ...rest} = fields;
    ({error} = Object.keys(rest).length ? await CC.sb.from('profiles').update(rest).eq('id', user.id) : {error:null});
  }
  if(error) throw error;
};
CC.saveAreas = (user, areas, trades) => CC.saveProfile(user, trades ? {areas, trades} : {areas});
// Called by the apps' trade picker. Both apps' local settings update at once; the account is saved after a short pause
// (several clicks in a row make one save), or right away if the user leaves the page first.
CC.saveTrades = trades => {
  for(const key of CC.ASSUME_KEYS){ try{ const a=JSON.parse(localStorage.getItem(key)||'null')||{}; a.trades=trades; delete a.trade; localStorage.setItem(key, JSON.stringify(a)); }catch(e){} }
  CC._pending = trades; clearTimeout(CC._tt); CC._tt = setTimeout(CC.flushTrades, 300);
};
// A failed save is kept and tried again (a newer pick replaces it), and the trade picker says it didn't reach the account.
CC.TP_FOOT = 'Pick every trade you sell. Estimates add them up.';
CC._tradeNote = msg => document.querySelectorAll('.cc-tp-foot').forEach(f => f.textContent = msg || CC.TP_FOOT);
CC.flushTrades = () => {
  clearTimeout(CC._tt); const t = CC._pending; CC._pending = null;
  if(!t || !CC.user) return;
  CC.saveProfile(CC.user, {trades:t}).then(() => { CC._tradeFails = 0; CC._tradeNote(''); }, () => {
    if(!CC._pending) CC._pending = t;
    CC._tradeFails = (CC._tradeFails||0) + 1;
    CC._tradeNote("Couldn't save your trades to your account. They're kept on this device" + (CC._tradeFails < 5 ? '; trying again.' : '.'));
    if(CC._tradeFails < 5) CC._tt = setTimeout(CC.flushTrades, 5000 * CC._tradeFails);
  });
};
addEventListener('pagehide', () => CC.flushTrades());
document.addEventListener('visibilitychange', () => { if(document.visibilityState==='hidden') CC.flushTrades(); });

// "Selling: Concrete + HVAC ▾" with a checklist of trades. onChange gets the new list (never empty, in the order picked).
CC.tradePicker = (el, TRADES, selected, onChange) => {
  let cur = [...selected];
  el.innerHTML = `<span class="lbl">Selling</span><div class="cc-tp">
    <button type="button" class="cc-tp-btn" aria-haspopup="true" aria-expanded="false"><span class="cc-tp-val"></span><i aria-hidden="true">▾</i></button>
    <div class="cc-tp-menu hide" role="group" aria-label="Trades you sell">
      ${Object.entries(TRADES).map(([k,t])=>`<label><input type="checkbox" value="${k}"><span>${esc(t.n)}</span></label>`).join('')}
      <div class="cc-tp-foot" aria-live="polite">${CC.TP_FOOT}</div></div></div>`;
  const btn = el.querySelector('.cc-tp-btn'), menu = el.querySelector('.cc-tp-menu'), boxes = [...menu.querySelectorAll('input')];
  const sync = () => { el.querySelector('.cc-tp-val').textContent = cur.map(k=>TRADES[k].n).join(' + '); boxes.forEach(b=>b.checked=cur.includes(b.value)); };
  const open = on => { menu.classList.toggle('hide', !on); btn.setAttribute('aria-expanded', on); };
  btn.onclick = e => { e.stopPropagation(); open(menu.classList.contains('hide')); };
  menu.onclick = e => e.stopPropagation();
  boxes.forEach(b => b.onchange = () => {
    const next = b.checked ? [...cur, b.value] : cur.filter(k=>k!==b.value);
    if(!next.length){ b.checked = true; el.querySelector('.cc-tp-foot').textContent = 'Keep at least one trade.'; return; }
    cur = next; sync(); onChange([...cur]);
  });
  if(!CC._tpDoc){ CC._tpDoc = true; document.addEventListener('click', () => document.querySelectorAll('.cc-tp-menu').forEach(m=>{m.classList.add('hide'); m.previousElementSibling.setAttribute('aria-expanded', false);})); 
    document.addEventListener('keydown', e => { if(e.key==='Escape') document.querySelectorAll('.cc-tp-menu').forEach(m=>m.classList.add('hide')); }); }
  sync();
};
CC.meta = async key => {
  const {data, error} = await CC.sb.from('meta').select('payload').eq('key', key).maybeSingle();
  if(error) throw error;
  return data ? data.payload : null;
};
// Where to go after signing in: the first region the user picked something in, else the area picker.
// A profile is set up once it has an area in a shown region and at least one trade. Until then (sign-up left after picking
// cities), every app page sends the user back to the area picker to finish.
CC.setUp = p => !!p && (p.trades||[]).length > 0 && (p.areas||[]).some(a=>CC.REGIONS[a.split(':')[0]]);
CC.home = p => { if(!CC.setUp(p)) return 'areas.html'; const r = Object.keys(CC.REGIONS).find(k=>p.areas.some(a=>a.startsWith(k+':'))); return CC.REGIONS[r].page; };

// All rows the database lets this user see, 1000 at a time.
async function all(table, cols, filter){
  const out = [];
  for(let from = 0; ; from += 1000){
    let q = CC.sb.from(table).select(cols).range(from, from + 999);
    if(filter) q = filter(q);
    const {data, error} = await q;
    if(error) throw error;
    out.push(...data);
    if(data.length < 1000) return out;
  }
}

CC.signOut = async () => { await CC.sb.auth.signOut(); location.href = 'index.html'; };

// More than 4 cities don't fit in the bar: one "Cities" menu instead, showing the city you're in and listing the rest.
function cityMenu(shown, current, n){
  const cur = shown.find(([k])=>k===current);
  const label = cur ? `<span class="lg">${cur[1].name}</span><span class="sm">${cur[1].short}</span><i>${n(cur[0])}</i>` : `<span>Cities</span><i>${shown.length}</i>`;
  const links = shown.map(([k,r])=>`<a href="${r.page}" class="${k===current?'on':''}"${k===current?' aria-current="page"':''}><span>${r.name}</span><i>${n(k)}</i></a>`).join('');
  return `<details class="cc-cities${cur?' on':''}"><summary>${label}<b aria-hidden="true">▾</b></summary><div class="cc-cities-menu" role="menu">${links}</div></details>`;
}

// The bar above every app page: brand, the user's cities (only those they picked), Trades & areas, Log out. Phones get the icon and short labels.
CC.accountBar = (current, profile) => {
  // A labeled region keeps the logo inside a landmark without adding a second banner (app pages have their own header).
  const bar = document.createElement('div');
  bar.className = 'cc-bar';
  bar.setAttribute('role', 'region');
  bar.setAttribute('aria-label', 'Site and account');
  const n = r => profile.areas.filter(a=>a.startsWith(r+':')).length;
  const shown = Object.entries(CC.REGIONS).filter(([k])=>n(k)>0||k===current);
  bar.innerHTML = `<div class="wrap cc-bar-in">
    <a class="cc-mark" href="${CC.home(profile)}"><img class="cc-ic" src="assets/icon.png" alt="" width="512" height="512"><span class="c1">Contract</span> <span class="c2">Connect</span></a>
    <nav aria-label="Your cities and account">${shown.length>4 ? cityMenu(shown, current, n) : shown.map(([k,r])=>`<a href="${r.page}" class="${k===current?'on':''}"><span class="lg">${r.name}</span><span class="sm">${r.short}</span><i>${n(k)}</i></a>`).join('')}
      <a href="areas.html" class="${current==='areas'?'on':''}"><span class="lg">Trades &amp; areas</span><span class="sm">Areas</span></a>
      <button type="button" id="cc-out">Log out</button>${CC.THEME_BTN}</nav></div>`;
  const skip = document.querySelector('.cc-skip');
  skip ? skip.after(bar) : document.body.prepend(bar);
  bar.querySelector('#cc-out').onclick = CC.signOut;
  const menu = bar.querySelector('.cc-cities');
  if(menu){
    document.addEventListener('click', e=>{ if(!menu.contains(e.target)) menu.open = false; });
    document.addEventListener('keydown', e=>{ if(e.key==='Escape' && menu.open){ menu.open = false; menu.querySelector('summary').focus(); } });
  }
  CC.themeButton(bar.querySelector('.cc-theme'));
};

// Light / dark. The <head> script sets data-theme before paint; this flips it, remembers it, and tells the map to redraw.
CC.THEME_BTN = `<button type="button" class="cc-theme" aria-label="Switch light or dark mode" title="Light / dark">
  <svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
  <svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/></svg></button>`;
CC.themeButton = btn => {
  if(!btn) return;
  btn.onclick = () => {
    const d = document.documentElement, next = d.dataset.theme === 'light' ? 'dark' : 'light';
    d.classList.add('cc-theming'); d.dataset.theme = next;
    try { localStorage.setItem('cc-theme', next); } catch(e){}
    dispatchEvent(new Event('cc-theme'));
    setTimeout(() => d.classList.remove('cc-theming'), 400);
  };
};

// Segmented tabs: one lit pill that slides to whichever tab has class "on" (the app scripts set it).
CC.segment = nav => {
  if(!nav || nav.querySelector('.ind')) return;
  const ind = document.createElement('span'); ind.className = 'ind'; ind.setAttribute('aria-hidden', 'true');
  nav.prepend(ind);
  const place = () => {
    const on = nav.querySelector('a.on');
    if(!on){ ind.style.width = '0'; return; }
    ind.style.width = on.offsetWidth + 'px'; ind.style.transform = `translateX(${on.offsetLeft}px)`;
    if(nav.scrollWidth > nav.clientWidth) on.scrollIntoView({block:'nearest', inline:'nearest'});
  };
  new MutationObserver(place).observe(nav, {subtree:true, attributes:true, attributeFilter:['class']});
  addEventListener('resize', place);
  if(document.fonts) document.fonts.ready.then(place);
  nav.classList.add('slide'); place();
};

// Preloader: a glass skeleton of the dashboard while sign-in and data load.
const preloader = () => {
  const el = document.createElement('div');
  el.className = 'cc-loading'; el.setAttribute('role', 'status');
  el.innerHTML = `<div class="cc-pl"><img src="assets/icon.png" alt="" width="512" height="512"><span>Loading your projects…</span></div>
    <div class="cc-sk h"></div><div class="cc-sk-row"><div class="cc-sk"></div><div class="cc-sk"></div></div>
    <div class="cc-sk-tiles"><div class="cc-sk"></div><div class="cc-sk"></div><div class="cc-sk"></div><div class="cc-sk"></div></div>`;
  return el;
};
const booted = () => document.documentElement.classList.remove('cc-booting');
CC.preloader = preloader; CC.booted = booted;

function message(title, html){
  const main = document.querySelector('main') || document.body;
  main.innerHTML = `<div class="cc-empty"><h2>${title}</h2>${html}</div>`;
  booted();
  document.querySelectorAll('header.top nav, #tradebar, #ticker').forEach(e=>e.remove());
}

// Start an app page: check the sign-in and the user's areas, load only their rows, then run the app.
CC.boot = async (region, start) => {
  const main = document.querySelector('main');
  const loading = preloader();
  main.prepend(loading);
  let user, profile;
  try { user = await CC.requireUser(); profile = await CC.profile(); }
  catch(e){ if(e.message!=='not configured' && e.message!=='signed out') message('Something went wrong', `<p>${esc(e.message)}</p>`); return; }
  CC.user = user;
  if(!CC.setUp(profile)) return location.replace('areas.html');
  CC.accountBar(region, profile);
  const R = CC.ALL_REGIONS[region];
  const mine = profile.areas.filter(a=>a.startsWith(region+':')).map(a=>a.slice(region.length+1));
  if(!profile.has_access) return message('Your access is paused', '<p>Contact us to turn your account back on.</p>');
  // A city the customer hasn't added: one button opens their settings with it added (all its areas on), ready to save.
  if(!mine.length) return message(`${R.name} isn't one of your cities yet`, `<p>Add ${R.name} to your cities to see its projects. All of its ${R.unit} start turned on, and you can narrow them down before you save.</p><p><a class="cc-btn" href="areas.html?add=${region}">Add ${R.name}</a></p>`);
  const scope = document.getElementById('cc-scope');
  if(scope) scope.textContent += ` · your ${mine.length} ${mine.length===1?R.one:R.unit}`;
  CC.segment(document.querySelector('nav.tabs'));
  try {
    const rows = await all('projects', 'payload', q => q.eq('region', region).order('id'));
    const D = {areas: mine, trades: profile.trades};
    if(region === 'wc'){
      D.RAW = []; D.EV = {}; D.ATT = {}; D.TEAM = {}; D.PERMITS = {}; D.CONTACTS = {};
      rows.forEach(({payload:p}) => {
        const id = p.r[0]; D.RAW.push(p.r);
        if(p.ev) D.EV[id] = p.ev; if(p.att) D.ATT[id] = p.att; if(p.team) D.TEAM[id] = p.team; if(p.permit) D.PERMITS[id] = p.permit;
      });
      (await all('area_info', 'area,payload', q => q.like('area', 'wc:%'))).forEach(r => D.CONTACTS[r.area.slice(3)] = r.payload);
    } else {
      // Every region but Westchester: the pull info lives in meta under the region's key, one row per project in projects.
      D.SRC = Object.assign({pulled:'', since:'', altMinCost:500000, minCost:500000}, await CC.meta(region), {rows: rows.map(r=>r.payload)});
      D.NYC = D.SRC;
    }
    loading.remove(); booted();
    if(!rows.length) return message('No projects yet', `<p>There are no current filings in your ${R.unit}. Add more ${R.unit} or check back after tomorrow morning's update.</p><p><a class="cc-btn" href="areas.html">Change ${R.unit}</a></p>`);
    start(D);
    CC.segment(document.querySelector('nav.tabs'));
  } catch(e){
    loading.remove();
    message('Could not load projects', `<p>${esc(e.message||e)}</p><p><a href="">Try again</a></p>`);
  }
};
})();
