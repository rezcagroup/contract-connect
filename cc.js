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
  document.body.innerHTML = `<main class="cc-center"><div class="cc-card">${CC.STACK}<h1>Almost ready</h1>
    <p>Accounts aren't switched on yet. Add the Supabase project URL and publishable key to <code>site_config.json</code> and rebuild.</p>
    <p><a href="index.html">← Back to the home page</a></p></div></main>`;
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

// Lead tracking ------------------------------------------------------------------------------------------------------
// Each job a user works gets a status (to call, called, bid sent, won, lost, passed), a follow-up date, their bid and a
// note. It is kept in this browser and, once the database has the profiles.leads column (supabase/schema.sql), in the
// account too, so it follows the user to another device. Records are merged by time: the newer edit wins.
CC.LEAD = {call:'To call', called:'Called', bid:'Bid sent', won:'Won', lost:'Lost', pass:'Passed'};
CC.LEAD_PILL = {call:'p-wait', called:'p-rev', bid:'p-rev', won:'p-go', lost:'p-obj', pass:'p-done'};
const LKEY = 'cc-leads';
// Read once and kept in memory (every list row asks); another tab's change clears the copy.
let leadCache = null;
CC.leads = () => { if(leadCache) return leadCache;
  try { const v = JSON.parse(localStorage.getItem(LKEY)||'{}'); return leadCache = v && typeof v === 'object' && !Array.isArray(v) ? v : {}; } catch(e){ return leadCache = {}; } };
const writeLeads = all => { leadCache = all; try { localStorage.setItem(LKEY, JSON.stringify(all)); } catch(e){} };
addEventListener('storage', e => { if(e.key === LKEY || e.key === null) leadCache = null; });
CC.lead = (id, region) => { const l = CC.leads()[(region||CC.here)+':'+id]; return l && (l.s || l.note || l.due || l.bid) ? l : null; };
CC.leadSyncs = false;  // true once the account has a leads column
const saveLeadsSoon = (now) => {
  if(!CC.leadSyncs || !CC.user) return;
  clearTimeout(CC._lt);
  const go = () => { CC._lt = null; CC.saveProfile(CC.user, {leads: CC.leads()}).catch(()=>{}); };
  now ? go() : (CC._lt = setTimeout(go, 800));
};
addEventListener('pagehide', () => { if(CC._lt) saveLeadsSoon(true); });
CC.setLead = (id, fields, region) => {
  const all = CC.leads(), k = (region||CC.here)+':'+id;
  all[k] = Object.assign({}, all[k], fields, {at: Date.now()});
  // Cleared records stay a while (so the clearing reaches other devices), then drop out.
  const old = Date.now() - 90*864e5;
  for(const [key, l] of Object.entries(all)) if(!(l.s||l.note||l.due||l.bid||l.f) && (l.at||0) < old) delete all[key];
  writeLeads(all); saveLeadsSoon();
  return all[k];
};
// Merge the account's copy with this browser's: the newer edit of each lead wins; send back what the account lacks.
CC.syncLeads = profile => {
  if(!profile || !('leads' in profile)) return;
  CC.leadSyncs = true;
  const remote = profile.leads && typeof profile.leads === 'object' ? profile.leads : {}, local = CC.leads();
  let pull = false, push = false;
  for(const [k, l] of Object.entries(remote)) if(!local[k] || (l.at||0) > (local[k].at||0)){ local[k] = l; pull = true; }
  for(const [k, l] of Object.entries(local)) if(!remote[k] || (l.at||0) > (remote[k].at||0)) push = true;
  if(pull) writeLeads(local);
  if(push) saveLeadsSoon();
};
// Followed companies are kept with the leads (so they sync the same way), under "region:@NAME".
CC.following = (name, region) => !!(name && (CC.leads()[(region||CC.here)+':@'+String(name).toUpperCase()]||{}).f);
CC.follow = (name, on, region) => { CC.setLead('@'+String(name).toUpperCase(), {f: !!on, n: name}, region); return !!on; };
const today = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset()*6e4).toISOString().slice(0,10); };
CC.today = today;
// Active leads (to call, called, bid sent) and those with a follow-up due today or earlier.
CC.leadCounts = () => { const L = Object.values(CC.leads()).filter(l=>l.s);
  return {active: L.filter(l=>['call','called','bid'].includes(l.s)).length, due: L.filter(l=>l.due && l.due <= today() && ['call','called','bid'].includes(l.s)).length}; };
const money = v => v>=1e6 ? '$'+(v/1e6).toFixed(v>=1e7?0:1)+'M' : v>=1e3 ? '$'+Math.round(v/1e3)+'K' : '$'+Math.round(v||0);
CC.money = money;

// When a trade is usually bought ---------------------------------------------------------------------------------------
// Rule of thumb for a new building, in months after the building permit is issued: [from, to]. Before the permit, the
// owner is still picking the builder: the general contractor and the first trades on site bid then. Renovations move
// faster (the windows are cut to 40%). It is a rough guide, so the page says so and shows the reasoning.
CC.TRADE_WINDOW = {gc:[-99,0], site:[-99,1], concrete:[-99,2], frame:[0,4], plumb:[0,5], elec:[0,5], hvac:[0,5], roof:[1,7], windows:[1,7], paint:[3,12]};
const daysSince = d => { const t = Date.parse(d); return isNaN(t) ? null : Math.max(0, (Date.now() - t) / 864e5); };
CC.timing = j => {
  const app = CC.app; if(!app || !j || j.stage < 0) return null;
  const S = app.STAGES, issuedAt = S.findIndex(s => /permit (issued|approved)|^issued/i.test(s)), done = S.length - 1;
  if(issuedAt < 0 || (j.stage >= done && done > issuedAt)) return null;
  const pre = j.stage < issuedAt, isNew = !j.kind || j.kind.k === 'new' || j.kind.k === 'early', f = isNew ? 1 : 0.4;
  const days = pre ? null : daysSince(j.issued || j.permitDate || j.date);
  const m = days == null ? null : days / 30.4;
  const trades = (app.trades() || []).filter(k => CC.TRADE_WINDOW[k]);
  const rank = {now:0, early:1, late:2};
  const each = trades.map(k => {
    const [a0, b0] = CC.TRADE_WINDOW[k], a = a0 < 0 ? a0 : a0 * f, b = Math.max(b0 * f, a0 < 0 ? b0 * f : 1);
    let st;
    if(pre) st = a0 < 0 ? 'now' : 'early';
    else st = m < a ? 'early' : m <= b ? 'now' : 'late';
    const span = a0 < 0 ? (b0 <= 0 ? 'before the permit is issued' : `before the permit and up to ${Math.round(b)} month${Math.round(b)===1?'':'s'} after it`)
                        : `about ${Math.max(0,Math.round(a))} to ${Math.max(1,Math.round(b))} months after the permit is issued`;
    return {k, st, span};
  }).sort((x, y) => rank[x.st] - rank[y.st]);
  if(!each.length) return null;
  return {best: each[0].st, each, pre, months: m, isNew};
};
CC.TIMING_TEXT = {now:'Bidding window: now', early:'Early: get on the bid list', late:'Probably bought already'};

// Pills on list rows and the two panels on a job page. Each app sets CC.app = {byId, STAGES, trades} and this code adds
// them wherever a row or job page appears, so no app's own layout changes.
// In the usual buying window for the user's trades, and not already won, lost or passed.
CC.inBidWindow = j => { const t = CC.timing(j), l = CC.lead(j.id); return !!(t && t.best === 'now' && !(l && ['won','lost','pass'].includes(l.s))); };
// What the call list's own export should include: with "Only jobs in my bid window" on, only those.
CC.listFilter = j => !document.getElementById('v-call-list')?.classList.contains('cc-bnonly') || CC.inBidWindow(j);
const rowPills = j => {
  let h = '';
  const l = CC.lead(j.id);
  if(l && l.s) h += `<span class="pill ${CC.LEAD_PILL[l.s]||'p-wait'}" style="margin-left:6px">${esc(CC.LEAD[l.s].toUpperCase())}</span>`;
  if(l && l.due && l.due <= today() && ['call','called','bid'].includes(l.s)) h += '<span class="pill p-obj" style="margin-left:6px">FOLLOW UP</span>';
  if(CC.app.people && (CC.app.people(j)||[]).some(p => p[1] && CC.following(String(p[1]).trim()))) h += '<span class="pill p-rev" style="margin-left:6px">FOLLOWING</span>';
  if(CC.inBidWindow(j)) h += '<span class="pill p-go cc-bidnow" style="margin-left:6px" title="Your trade is usually bought at this stage">BID WINDOW</span>';
  return h;
};
const timingPanel = j => {
  const t = CC.timing(j); if(!t) return '';
  const when = t.pre ? 'The permit isn\'t issued yet.' : `The permit was issued ${t.months < 1 ? 'less than a month' : 'about ' + Math.round(t.months) + ' month' + (Math.round(t.months)===1?'':'s')} ago.`;
  const line = e => `<li><b>${esc(CC.TRADES[e.k])}</b>: <span class="cc-tw cc-tw-${e.st}">${CC.TIMING_TEXT[e.st]}</span>. Usually bought ${e.span}.</li>`;
  return `<section class="panel pad cc-timing" aria-label="When your trades are usually bought"><h3>Is it time to bid?</h3>
    <p class="note" style="margin:0 0 8px">${when}${t.isNew ? '' : ' Renovations move faster than new buildings, so the windows are shorter.'}</p>
    <ul class="cc-tw-list">${t.each.map(line).join('')}</ul>
    <p class="note" style="margin:8px 0 0">A rule of thumb from typical schedules, not from this job. Ask the contractor where they are in buying out the trades.</p></section>`;
};
const leadPanel = (j, id) => {
  const l = CC.lead(id) || {};
  return `<section class="panel pad cc-lead" aria-label="Track this lead">
    <div class="cc-lead-h"><h3>Track this lead</h3><span class="cc-lead-ok" aria-live="polite"></span></div>
    <div class="cc-lead-st" role="group" aria-label="Status">${Object.entries(CC.LEAD).map(([k,n])=>`<button type="button" data-s="${k}" aria-pressed="${l.s===k}">${n}</button>`).join('')}</div>
    <div class="cc-lead-f">
      <label>Follow up on<input type="date" data-f="due" value="${esc(l.due||'')}"></label>
      <label>Your bid ($)<input type="text" inputmode="numeric" data-f="bid" placeholder="0" value="${l.bid?esc(Math.round(l.bid).toLocaleString('en-US')):''}"></label>
    </div>
    <label class="cc-lead-n">Notes<textarea rows="2" data-f="note" maxlength="2000" placeholder="Who you spoke to, what they said">${esc(l.note||'')}</textarea></label>
    <p class="note" style="margin:8px 0 0">${CC.leadSyncs?'Saved to your account.':'Saved on this device.'} <button type="button" class="cc-lead-cal"${l.due&&['call','called','bid'].includes(l.s)?'':' hidden'}>Add this follow-up to my calendar</button> <a href="leads.html">All your leads →</a></p></section>`;
};
// Calendar file (.ics): one all-day event, with a reminder that morning, per open lead with a
// follow-up date, so follow-ups land in Google, Apple or Outlook calendar without any email.
// Each lead: {key, id, city, page, t, a, s, due, bid, note}.
const icsText = v => String(v||'').replace(/\\/g,'\\\\').replace(/[,;]/g,m=>'\\'+m).replace(/\r?\n/g,'\\n');
const fold = line => { const out = []; let s = line; while(s.length > 73){ out.push(s.slice(0,73)); s = ' '+s.slice(73); } out.push(s); return out.join('\r\n'); };
CC.ics = L => {
  const stamp = new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d+/,'');
  const ev = L.filter(l => l.due && ['call','called','bid'].includes(l.s) && /^\d{4}-\d{2}-\d{2}$/.test(l.due)).map(l => {
    const d = l.due.replace(/-/g,''), n = new Date(l.due+'T12:00:00Z'); n.setUTCDate(n.getUTCDate()+1);
    const url = new URL(l.page+'#job-'+encodeURIComponent(l.id), location.href).href;
    return ['BEGIN:VEVENT', 'UID:'+icsText(l.key).replace(/[^A-Za-z0-9:._-]/g,'_')+'@contract-connect', 'DTSTAMP:'+stamp,
      'DTSTART;VALUE=DATE:'+d, 'DTEND;VALUE=DATE:'+n.toISOString().slice(0,10).replace(/-/g,''),
      'SUMMARY:'+icsText('Follow up: '+(l.t||l.a||l.id)+' ('+l.city+')'),
      'DESCRIPTION:'+icsText([l.s?'Status: '+CC.LEAD[l.s]:'', l.bid?'Your bid: '+CC.money(l.bid):'', l.note?'Notes: '+l.note:'', url].filter(Boolean).join('\n')),
      'URL:'+url, 'BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:'+icsText('Follow up: '+(l.t||l.a||l.id)), 'TRIGGER:PT9H', 'END:VALARM', 'END:VEVENT'].map(fold).join('\r\n');
  });
  return {n: ev.length, text: ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Contract Connect//Leads//EN','CALSCALE:GREGORIAN','X-WR-CALNAME:Lead follow-ups',...ev,'END:VCALENDAR'].join('\r\n')+'\r\n'};
};
CC.downloadIcs = (L, file) => {
  const c = CC.ics(L); if(!c.n) return 0;
  const a = document.createElement('a');
  a.href = 'data:text/calendar;charset=utf-8,' + encodeURIComponent(c.text);
  a.download = file; document.body.append(a); a.click(); a.remove();
  return c.n;
};
// Company profiles (#pro-NAME) ---------------------------------------------------------------------------------------
// Everyone the app names on a job (CC.app.people: [role, name, phone]) gets a page: all their jobs here, where they work,
// the trade contractors on the jobs they build or own, and a Follow button that tags their jobs on the lists.
function proIndex(){
  const app = CC.app; if(app._pro) return app._pro;
  const g = new Map();
  for(const j of app.byId.values()) for(const [role, name, phone] of (app.people ? app.people(j) : []) || []){
    if(!name || typeof name !== 'string') continue;
    const nm = name.trim(), k = nm.toUpperCase(); if(nm.length < 3) continue;
    const e = g.get(k) || {name: nm, roles: new Map(), phones: new Set(), jobs: []};
    e.roles.set(role, (e.roles.get(role)||0) + 1); if(phone) e.phones.add(phone);
    if(e.jobs[e.jobs.length-1] !== j) e.jobs.push(j);
    g.set(k, e);
  }
  return app._pro = g;
}
CC.proHref = name => '#pro-' + encodeURIComponent(name);
const isSub = role => /\bcontractor$/i.test(role) && !/^(general )?contractor$/i.test(role);
const BUILDER = /^(contractor|general contractor|owner|permit contact|applicant|builder)/i;
const fmtD = d => { const t = new Date(String(d).slice(0,10)+'T12:00:00'); return isNaN(t) ? '' : t.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'}); };
function renderPro(v, name){
  const e = proIndex().get(String(name).toUpperCase());
  if(!e){
    // A bookmark or a followed company whose permits have since left this city's data.
    const fol = CC.following(name), R = CC.ALL_REGIONS[CC.here] || {};
    v.innerHTML = `<section><div class="crumb"><a href="#people">Repeat players</a> / ${esc(name)}</div>
      <h2>No current jobs for ${esc(name)}</h2>
      <p class="lede">Nobody by this name is on a permit in ${esc(R.name || 'this city')}'s data right now. Their jobs may have closed or aged out of the data, or the name may be spelled differently on newer permits.</p>
      ${fol ? '<p><button type="button" class="btn ghost cc-follow">Unfollow</button> <span class="sub">You follow this company. If they file new permits here, their jobs will be tagged FOLLOWING again.</span></p>' : ''}
      <p><a href="#people">Back to repeat players</a></p></section>`;
    const b = v.querySelector('.cc-follow');
    if(b) b.onclick = () => { CC.follow(name, false); b.disabled = true; b.textContent = 'Unfollowed'; b.nextElementSibling.textContent = 'Removed from the companies you follow.'; };
    return;
  }
  const app = CC.app, js = e.jobs.slice().sort((a,b) => String(b.date).localeCompare(String(a.date)));
  const done = app.STAGES.length - 1, open = js.filter(j => j.stage >= 0 && j.stage < done);
  const roles = [...e.roles.entries()].sort((a,b) => b[1]-a[1]).map(([r,n]) => r + (n>1 ? ` (${n})` : '')).join(' · ');
  const builds = [...e.roles.keys()].some(r => BUILDER.test(r)) ? js : [];
  const subs = new Map();
  builds.forEach(j => (app.people(j)||[]).forEach(([r, n]) => { if(!n || !isSub(r) || n.toUpperCase() === e.name.toUpperCase()) return;
    const t = r.replace(/ contractor$/i,''), m = subs.get(t) || new Map(); m.set(n, (m.get(n)||0) + 1); subs.set(t, m); }));
  const where = new Map(); js.forEach(j => { const w = j.dist || j.boro || j.area; if(w) where.set(w, (where.get(w)||0) + 1); });
  const val = js.reduce((s,j) => s + (j.noval ? 0 : (+j.value || 0)), 0), f = CC.following(e.name);
  if(!document.querySelector('#alltable thead') && app.allJobs) try { app.allJobs(); } catch(err){}
  const head = (document.querySelector('#alltable thead') || {outerHTML: ''}).outerHTML.replace(/ (tabindex|aria-sort|data-k)="[^"]*"/g, '').replace(/ [↑↓]/g, '');
  const gs = 'https://www.google.com/search?q=' + encodeURIComponent(e.name + ' ' + (CC.ALL_REGIONS[CC.here]||{}).name);
  v.innerHTML = `<section>
    <div class="crumb"><a href="#people">Repeat players</a> / ${esc(e.name)}</div>
    <div class="job-hero"><div><h2>${esc(e.name)}</h2><div class="sub" style="margin:-4px 0 8px">${esc(roles)}</div>
      <div>${[...e.phones].map(p => `<a class="chip" href="tel:${esc(String(p).replace(/[^\d+]/g,''))}">${esc(p)}</a>`).join('')}<a class="chip" href="${esc(gs)}" target="_blank" rel="noopener">Look up ↗</a>
      <button type="button" class="chip cc-follow" aria-pressed="${f}">${f ? 'Following ✓' : 'Follow'}</button></div></div>
      <div style="text-align:right"><div class="eyebrow">Jobs here since ${fmtD(js[js.length-1].date)}</div><div class="big">${js.length}</div><div class="sub">${open.length} still open${val ? ' · ' + money(val) + ' est. value' : ''}</div></div></div>
  </section>
  <p class="note cc-fnote" style="margin:-6px 0 18px"></p>
  <div class="grid2" style="margin-bottom:20px">
    <div class="panel pad"><h3>Where they work</h3>${[...where.entries()].sort((a,b) => b[1]-a[1]).map(([d,n]) => `<span class="chip">${esc(d)} · ${n}</span>`).join('') || '<p class="note" style="margin:0">No area on their jobs.</p>'}</div>
    <div class="panel pad"><h3>Trade contractors on their jobs</h3>${subs.size ? `<table class="mini"><tbody>${[...subs.entries()].map(([t,m]) => `<tr><td>${esc(t)}</td><td>${[...m.entries()].sort((a,b) => b[1]-a[1]).slice(0,4).map(([n,c]) => `<a href="${CC.proHref(n)}">${esc(n)}</a>${c>1 ? ` <span class="sub">×${c}</span>` : ''}`).join(', ')}</td></tr>`).join('')}</tbody></table><p class="note">The subs already working for them: the ones to beat, or to supply.</p>`
      : `<p class="note" style="margin:0">${builds.length ? 'No trade permits on their jobs in this data.' : 'They are not the builder or owner on these jobs.'}</p>`}</div>
  </div>
  <div class="panel"><div class="maphead"><h3 style="margin:0">Their jobs${js.length > 100 ? ' (latest 100)' : ''}</h3></div><div class="tablewrap"><table id="cc-protbl">${head}<tbody>${js.slice(0,100).map(j => app.row(j)).join('')}</tbody></table></div></div>`;
  app.bind('#cc-protbl');
  const btn = v.querySelector('.cc-follow'), note = v.querySelector('.cc-fnote');
  const say = on => { btn.setAttribute('aria-pressed', on); btn.textContent = on ? 'Following ✓' : 'Follow';
    note.textContent = on ? 'Their jobs get a FOLLOWING tag on your lists.' : 'Follow to tag their jobs on your lists.'; };
  say(f); btn.onclick = () => { say(CC.follow(e.name, !CC.following(e.name))); };
}
function proRoute(){
  const m = /^#pro-(.+)$/.exec(location.hash || ''), box = document.getElementById('v-ccpro');
  if(!m){ if(box) box.classList.add('hide'); return; }
  if(!CC.app) return;
  let name = m[1]; try { name = decodeURIComponent(name); } catch(e){}
  document.querySelectorAll('.view').forEach(e => e.classList.add('hide'));
  let v = box;
  if(!v){ v = document.createElement('div'); v.id = 'v-ccpro'; v.className = 'view'; const after = document.getElementById('v-job'); after ? after.after(v) : document.querySelector('main').append(v); }
  v.classList.remove('hide');
  document.querySelectorAll('#tabs a').forEach(a => { const on = a.dataset.v === 'people'; a.classList.toggle('on', on); on ? a.setAttribute('aria-current','page') : a.removeAttribute('aria-current'); });
  renderPro(v, name);
  scrollTo(0, 0);
}
addEventListener('hashchange', () => setTimeout(proRoute, 0));
// On a job page: the people on it who have other jobs here.
const othersLine = j => {
  if(!CC.app.people) return '';
  const idx = proIndex(), seen = new Set();
  const o = (CC.app.people(j)||[]).map(([, n]) => n && idx.get(String(n).trim().toUpperCase())).filter(e => e && e.jobs.length > 1 && !seen.has(e) && seen.add(e));
  return o.length ? `<p class="note cc-others" style="margin:-8px 0 20px">Also on other jobs here: ${o.map(e => `<a href="${CC.proHref(e.name)}">${esc(e.name)} (${e.jobs.length-1} more)</a>`).join(' · ')}</p>` : '';
};
function mountJob(v){
  let id = (location.hash||'').replace(/^#job-/, '');
  try { id = decodeURIComponent(id); } catch(e){}
  const j = CC.app.byId.get(id), hero = v.querySelector('.job-hero');
  if(!j || !hero) return;
  const sec = hero.closest('section') || hero;
  sec.insertAdjacentHTML('afterend', timingPanel(j) + leadPanel(j, id) + othersLine(j));
  const box = v.querySelector('.cc-lead'), ok = box.querySelector('.cc-lead-ok');
  const keep = { t: j.title || j.addr || '', a: j.addr || '', v: Math.round(j.value || j.cost || 0) || 0, d: j.date || '', p: location.pathname.split('/').pop() };
  const save = f => { CC.setLead(id, Object.assign({}, keep, f)); ok.textContent = 'Saved'; clearTimeout(box._t); box._t = setTimeout(()=>ok.textContent='', 1500); };
  box.querySelectorAll('[data-s]').forEach(b => b.onclick = () => {
    const on = b.getAttribute('aria-pressed') !== 'true';
    box.querySelectorAll('[data-s]').forEach(x => x.setAttribute('aria-pressed', 'false'));
    b.setAttribute('aria-pressed', on); save({s: on ? b.dataset.s : ''});
  });
  box.querySelector('[data-f=due]').onchange = e => save({due: e.target.value});
  box.querySelector('[data-f=bid]').onchange = e => { const n = Math.round(parseFloat(String(e.target.value).replace(/[^\d.]/g,''))||0); e.target.value = n ? n.toLocaleString('en-US') : ''; save({bid: n}); };
  box.querySelector('[data-f=note]').oninput = e => { clearTimeout(box._n); box._n = setTimeout(()=>save({note: e.target.value.slice(0,2000)}), 500); };
  const cal = box.querySelector('.cc-lead-cal'), R = CC.ALL_REGIONS[CC.here] || {};
  const calShow = () => { const l = CC.lead(id) || {}; cal.hidden = !(l.due && ['call','called','bid'].includes(l.s)); };
  box.addEventListener('change', calShow); box.addEventListener('click', e => { if(e.target.dataset.s !== undefined) calShow(); });
  cal.onclick = () => {
    const l = CC.lead(id) || {};
    const n = CC.downloadIcs([Object.assign({key: CC.here+':'+id, id, city: R.name || CC.here, page: keep.p}, l)], 'follow-up-' + String(id).replace(/[^A-Za-z0-9-]/g,'_') + '.ics');
    ok.textContent = n ? 'Calendar file downloaded' : 'Set a follow-up date first';
  };
}
// "Since your last visit", by job ID: once a day the browser remembers which jobs were on this
// city's page. Jobs not in the earlier list are new to this user however late the city
// published them, which a date check misses. The apps mark a job fresh if it is new by date
// or by this list (j.fresh), so the "SINCE LAST VISIT" tag and the "Since last visit only"
// choice cover both. The first visit only records the list.
function seenInit(){
  if(CC._seen !== undefined) return CC._seen;
  if(!CC.app || !CC.here) return null;
  const key = 'cc-seen:' + CC.here, today = CC.today(), ids = [...CC.app.byId.keys()];
  let st = null; try { st = JSON.parse(localStorage.getItem(key) || 'null'); } catch(e){}
  let base = null, baseDay = null;
  if(st && st.day === today){ base = st.base; baseDay = st.baseDay; }
  else if(st && st.ids){ base = st.ids; baseDay = st.day; }
  try { localStorage.setItem(key, JSON.stringify({day: today, ids: ids.join('\n'), base, baseDay})); } catch(e){}
  if(!base) return CC._seen = null;
  const old = new Set(base.split('\n'));
  return CC._seen = {day: baseDay, ids: new Set(ids.filter(id => !old.has(id)))};
}
CC.isFresh = id => { const S = seenInit(); return !!(S && S.ids.has(id)); };

// "Only jobs in my bid window" toggle on the call list. Rows stay rendered by the app;
// this only hides the ones that are not in the window for the user's trades.
const BNKEY = 'cc-bn-only';
try { localStorage.removeItem('cc-nv-only'); } catch(e){}  // a filter that briefly existed; its job is now done by the apps' own "Since last visit only"
function bidFilter(){
  const tbl = document.getElementById('calltable'), view = document.getElementById('v-call-list');
  if(!tbl || !view) return;
  let bar = document.getElementById('cc-bnbar');
  if(!bar){
    const wrap = tbl.closest('.tablewrap'); if(!wrap) return;
    bar = document.createElement('div'); bar.id = 'cc-bnbar'; bar.className = 'cc-bnbar';
    bar.innerHTML = '<button type="button" class="btn ghost" aria-pressed="false">Only jobs in my bid window</button><span class="sub" aria-live="polite"></span>';
    wrap.before(bar);
    const btn = bar.querySelector('button');
    const set = on => { view.classList.toggle('cc-bnonly', on); btn.setAttribute('aria-pressed', on); try { localStorage.setItem(BNKEY, on ? '1' : ''); } catch(e){} bidCount(); };
    btn.onclick = () => set(!view.classList.contains('cc-bnonly'));
    let on = false; try { on = localStorage.getItem(BNKEY) === '1'; } catch(e){}
    set(on);
  }
  bidCount();
}
function bidCount(){
  const tbl = document.getElementById('calltable'), bar = document.getElementById('cc-bnbar'); if(!tbl || !bar) return;
  const n = tbl.querySelectorAll('tr.row.cc-bn').length, all = tbl.querySelectorAll('tr.row').length;
  const on = document.getElementById('v-call-list').classList.contains('cc-bnonly');
  bar.querySelector('.sub').textContent = !all ? '' : on
    ? (n ? `Showing ${n} of ${all} jobs listed. Show more below to find others.` : `None of the ${all} jobs listed are in the window for your trades yet. Show more, or look further back.`)
    : `${n} of ${all} jobs listed are in the usual buying window for your trades.`;
}

// Summary at the top of the call list: what changed in this city since the last visit.
function seenBanner(){
  const S = CC._seen, view = document.getElementById('v-call-list');
  if(!S || !view || document.getElementById('cc-since')) return;
  const sec = view.querySelector('section'); if(!sec) return;
  const jobs = [...CC.app.byId.values()].filter(j => j.fresh);
  const open = j => { const t = CC.timing(j); return t && t.best === 'now'; };
  const fol = jobs.filter(j => CC.app.people && (CC.app.people(j)||[]).some(p => p[1] && CC.following(String(p[1]).trim())));
  const nowN = jobs.filter(open).length, val = jobs.reduce((s,j) => s + (+j.tv||0), 0);
  const d = document.createElement('div'); d.id = 'cc-since'; d.className = 'cc-since';
  const when = S.day ? fmtD(S.day) : 'your last visit';
  d.innerHTML = jobs.length
    ? `<b>Since ${S.day ? 'your visit on ' + esc(when) : esc(when)}:</b> ${jobs.length} new job${jobs.length>1?'s':''} here`
      + (val ? ` worth about ${esc(CC.money(val))} to your trades` : '')
      + (nowN ? ` · ${nowN} in your bid window now` : '')
      + (fol.length ? ` · ${fol.length} from companies you follow` : '')
      + `. To list the ones on your call list, set <b>Show</b> to “Since last visit only”.`
    : `<b>Since ${S.day ? 'your visit on ' + esc(when) : esc(when)}:</b> no new jobs here yet. The data refreshes three times a day.`;
  sec.after(d);
}
// Tables that scroll sideways on small screens must be reachable by keyboard to be scrolled.
// Where a table holds nothing focusable, its scroller gets tabindex=0 and a name from its panel's heading.
function scrollers(){
  document.querySelectorAll('.tablewrap:not([data-cc])').forEach(w => {
    if(!w.querySelector('table tbody tr')) return;
    w.dataset.cc = '1';
    if(w.querySelector('a[href], button, input, select, textarea, [tabindex]')) return;
    const h = w.closest('.panel, section')?.querySelector('h2, h3');
    w.tabIndex = 0; w.setAttribute('role', 'region'); w.setAttribute('aria-label', (h ? h.textContent.trim() : 'Table') + ' (scrolls sideways)');
  });
}
// A person's card on a job page is one link to a web search, so a phone number or email in it searched instead of
// dialling or writing. A card showing one becomes a box of links: the name (the same search), each number (tap to
// call) and each email address.
const PHONE = /^\+?1?[\s.-]*\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{4}$/;
const EMAIL = /^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/i;
function contactLink(text, who){
  const l = document.createElement('a'); l.textContent = text;
  if(EMAIL.test(text)){ l.href = 'mailto:' + text; l.className = 'cc-mail'; l.setAttribute('aria-label', `Email ${who} at ${text}`); }
  else { l.href = 'tel:+1' + text.replace(/\D/g, '').replace(/^1(?=\d{10}$)/, ''); l.className = 'cc-tel'; l.setAttribute('aria-label', `Call ${who} at ${text}`); }
  return l;
}
function phoneCards(){
  document.querySelectorAll('#v-job a.card:not([data-cc])').forEach(a => {
    a.dataset.cc = '1';
    const name = a.querySelector('b'), who = name ? name.textContent.replace(/\s*↗\s*$/, '') : 'this contact';
    let found = 0;
    if(name && PHONE.test(who)){ name.textContent = ''; name.appendChild(contactLink(who, 'this contact')); found++; }
    for(const span of [...a.children].filter(e => e.tagName === 'SPAN'))
      for(const t of [...span.childNodes].filter(n => n.nodeType === 3)){
        const text = t.textContent.trim();
        if(PHONE.test(text) || EMAIL.test(text)){ t.replaceWith(contactLink(text, who)); found++; continue; }
        const parts = t.textContent.split(/(\(\d{3}\) ?\d{3}-\d{4}|\b\d{3}[.-]\d{3}[.-]\d{4}\b)/);
        if(parts.length < 2) continue;
        t.replaceWith(...parts.map((x, i) => i % 2 ? contactLink(x, who) : document.createTextNode(x))); found++;
      }
    if(!found) return;
    const d = document.createElement('div');
    for(const at of a.attributes) if(!['href', 'target', 'rel'].includes(at.name)) d.setAttribute(at.name, at.value);
    if(name && !name.querySelector('a')){ const l = document.createElement('a'); l.href = a.href; l.target = '_blank'; l.rel = 'noopener'; l.className = 'cc-search';
      l.setAttribute('aria-label', `Search the web for ${who}`); name.replaceWith(l); l.appendChild(name); }
    while(a.firstChild) d.appendChild(a.firstChild);
    a.replaceWith(d);
  });
}
function decorate(){
  if(!CC.app) return;
  setTimeout(scrollers, 0);  // after this pass, so the profile links it adds count as focusable
  phoneCards();
  seenInit();
  document.querySelectorAll('tr.row[data-id]:not([data-cc])').forEach(tr => {
    tr.dataset.cc = '1';
    const j = CC.app.byId.get(tr.dataset.id), box = tr.querySelector('.addr');
    if(j && box){ const h = rowPills(j); if(h) box.insertAdjacentHTML('beforeend', h); if(h.includes('cc-bidnow')) tr.classList.add('cc-bn'); }
  });
  bidFilter(); seenBanner();
  const v = document.getElementById('v-job');
  if(v && v.querySelector('.job-hero') && !v.querySelector('.cc-lead')) mountJob(v);
  if(CC.app.people) document.querySelectorAll('#ownertable td.addr:not([data-cc]), #protable td.addr:not([data-cc]), #gctable td.addr:not([data-cc])').forEach(td => {
    td.dataset.cc = '1';
    const t = td.firstChild; if(!t || t.nodeType !== 3) return;
    const e = proIndex().get(t.textContent.trim().toUpperCase()); if(!e) return;
    const a = document.createElement('a'); a.href = CC.proHref(e.name); a.textContent = t.textContent; td.replaceChild(a, t);
  });
  if(!CC._proInit){ CC._proInit = true; if(/^#pro-/.test(location.hash)) setTimeout(proRoute, 0); }
}
CC.decorate = decorate;
new MutationObserver(() => { cancelAnimationFrame(CC._raf); CC._raf = requestAnimationFrame(decorate); })
  .observe(document.documentElement, {childList: true, subtree: true});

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
  const lc = CC.leadCounts();
  bar.innerHTML = `<div class="wrap cc-bar-in">
    <a class="cc-mark" href="${CC.home(profile)}" aria-label="Contract Connect home"><img class="cc-ic" src="assets/icon.png" alt="" width="512" height="512"><span class="c1">Contract</span> <span class="c2">Connect</span></a>
    <nav aria-label="Your cities and account">${shown.length>4 ? cityMenu(shown, current, n) : shown.map(([k,r])=>`<a href="${r.page}" class="${k===current?'on':''}"><span class="lg">${r.name}</span><span class="sm">${r.short}</span><i>${n(k)}</i></a>`).join('')}
      <a href="leads.html" class="${current==='leads'?'on':''}"${current==='leads'?' aria-current="page"':''}><span class="lg">My leads</span><span class="sm">Leads</span>${lc.due?`<i class="due" title="Follow-ups due">${lc.due}</i>`:lc.active?`<i>${lc.active}</i>`:''}</a>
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
// Print in the light theme: paper is white and printers drop background colours, so dark-theme text would print pale.
addEventListener('beforeprint', () => { const d = document.documentElement; CC._printTheme = d.dataset.theme;
  if(d.dataset.theme !== 'light'){ d.dataset.theme = 'light'; dispatchEvent(new Event('cc-theme')); } });
addEventListener('afterprint', () => { const d = document.documentElement;
  if(CC._printTheme && d.dataset.theme !== CC._printTheme){ d.dataset.theme = CC._printTheme; dispatchEvent(new Event('cc-theme')); } });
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
  CC.user = user; CC.here = region; CC.syncLeads(profile);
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
