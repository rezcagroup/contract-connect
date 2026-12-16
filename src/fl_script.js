// Shared app for cities whose pull scripts write the common row format (pull_miami.py, pull_orlando.py, pull_raleigh.py):
//   {id, addr, dist, lat, lng, city, date, applied, issued, stage, status, res, kind:[k,label,weight], use, name, desc,
//    cost, sqft, units, stories, scope:[...], contacts:[[role, name, phone, detail]], subs:[[trade, company, phone]],
//    pub, links:[[title, what, url]]}
// CFG (filled by build.py per city): {key, city, agency, areaWord, nAreas or areas:[...], stages:[...], issuedAt, early,
//   florida, proRole}. florida: true adds the Florida notes (block construction, wind code, impact windows) to the trade
//   cards. proRole: the contact role for the second Repeat players table ("Architect"...); none hides that table.
const CFG = __CFG__;
const SRC = __FL__;
const PULLED = SRC.pulled, SINCE = SRC.since;
const NOW = new Date(), TODAY = Date.UTC(NOW.getFullYear(), NOW.getMonth(), NOW.getDate());
const gsearch = q => "https://www.google.com/search?q="+encodeURIComponent(q);
const FL = !!CFG.florida;
const TRADES = {
  gc:{n:'General contractor',s:1,need:'general contracting'},  // s:1 = the full construction cost
  frame:{n:'Framing & carpentry',s:FL?.08:.09,need:'framing, trusses, sheathing and blocking'},
  concrete:{n:'Concrete',s:FL?.10:.08,need:FL?'foundations, block walls, tie beams, slabs and site concrete':'footings, slabs and site concrete'},
  site:{n:'Site work',s:.07,need:'clearing, fill, drainage and utilities'},
  hvac:{n:'HVAC',s:FL?.11:.10,need:'cooling, heating and ventilation'},
  elec:{n:'Electrical',s:.09,need:'service, distribution, lighting and low voltage'},
  plumb:{n:'Plumbing',s:.07,need:'domestic water, sanitary, gas, sprinklers and fixtures'},
  roof:{n:'Roofing',s:FL?.04:.03,need:FL?'roofing, flashing and waterproofing to the wind code':'roofing, flashing and waterproofing'},
  windows:{n:'Windows & doors',s:FL?.06:.05,need:FL?'impact windows, storefront and exterior doors':'windows, storefront and exterior doors'},
  paint:{n:'Painting',s:.03,need:FL?'stucco coatings, interior and exterior painting':'interior and exterior painting, coatings and wall finishes'}
};
// Trades with their own permit where the city names the contractor (Orlando): the trade name the pull writes.
const SUBTRADE = {elec:'Electrical', plumb:'Plumbing', hvac:'Mechanical (HVAC)'};
const tname = k => { const n=TRADES[k].n; return /^(GC|HVAC)/.test(n)?n:n.toLowerCase(); };
const tlabel = () => { const n=A.trades.map(tname); return n.length<3 ? n.join(' and ') : n.slice(0,-1).join(', ')+' and '+n[n.length-1]; };
const TS = () => A.trades.length===1 ? TRADES[A.trades[0]] : {n:A.trades.map(k=>TRADES[k].n).join(' + '), s:A.trades.includes('gc')?1:A.trades.reduce((a,k)=>a+TRADES[k].s,0), need:A.trades.includes('gc')?TRADES.gc.need:A.trades.map(k=>TRADES[k].need).join('; ')};
const isGC = () => A.trades.includes('gc');
const tdo = () => isGC() ? 'construction' : tlabel();
const tcol = () => isGC() ? 'construction value' : tlabel();
const sideOf = j => { const N=tradeNeeds(j); return A.trades.flatMap(k=>N[k].filter(x=>!/already holds|is the contractor|Permit issued:|still in review/.test(x)).slice(0,A.trades.length>1?1:2)); };

const ALL_AREAS = CFG.areas || [...Array(CFG.nAreas)].map((_,i)=>'District '+(i+1));
CFG.nAreas = ALL_AREAS.length;
const AREAS = ALL_AREAS.filter(a=>D.areas.includes(a));
const AREA_LBL = /district/.test(CFG.areaWord) ? 'District' : 'Area';
const ALLA = () => AREAS.length===CFG.nAreas ? CFG.city : AREAS.length===1 ? AREAS[0] : AREAS.length<=3 ? AREAS.slice(0,-1).join(', ')+' and '+AREAS[AREAS.length-1] : `your ${AREAS.length} ${CFG.areaWord}s`;
const WINDOWS = [7,14,30,60,90,180];
const A = {trades:['concrete'], days:30, area:'', stage:'open', res:'all'};
try{const s=JSON.parse(localStorage.getItem(CFG.key+'-assume')||'null'); if(s){ if(Array.isArray(s.trades)){const t=s.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t} if(WINDOWS.includes(s.days))A.days=s.days; if(AREAS.includes(s.area))A.area=s.area; if(['open','pre','permit'].includes(s.stage))A.stage=s.stage; if(['all','com','res'].includes(s.res))A.res=s.res;}}catch(e){}
if(D.trades&&D.trades.length){const t=D.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t;}  // the account's trades win over this browser's
let PREV='';
try{const today=new Date(TODAY).toISOString().slice(0,10), v=JSON.parse(localStorage.getItem(CFG.key+'-visit')||'null')||{}; PREV=v.last===today?(v.prev||''):(v.last||''); localStorage.setItem(CFG.key+'-visit',JSON.stringify({last:today,prev:PREV}));}catch(e){}
const fmt$ = v => v>=1e9? '$'+(v/1e9).toFixed(2)+'B' : v>=1e6? '$'+(v/1e6).toFixed(1)+'M' : v>=1e3? '$'+Math.round(v/1e3)+'K' : '$'+Math.round(v);
const fmtN = v => Math.round(v).toLocaleString('en-US');
const esc = s => String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const fdate = iso => { if(!iso) return ''; const [y,m,d]=iso.split('-').map(Number); return d+' '+MON[m-1]+' '+y; };
const daysAgo = iso => { if(!iso) return 9999; const [y,m,d]=iso.split('-').map(Number); return Math.max(0,Math.round((TODAY-Date.UTC(y,m-1,d))/864e5)); };
const STAGES = CFG.stages, DONE = STAGES.length-1;

const jobs = SRC.rows.map(r=>{
  const j = Object.assign({}, r);
  j.kind = {k:r.kind[0], t:r.kind[1], w:r.kind[2]};
  j.title = j.name || j.addr || 'Permit '+j.id;
  j.owner = j.contacts.find(c=>c[0]==='Owner') || null;
  j.gc = j.contacts.find(c=>c[0]==='Contractor') || null;
  j.arch = j.contacts.find(c=>c[0]==='Architect') || null;
  j.house = j.res && j.units<=1;
  return j;
});
const byId = new Map(jobs.map(j=>[j.id,j]));
// cc.js adds lead tracking, bid timing and company profiles (#pro-NAME) using these: every job, the stages, the trades
// picked, who is named on a job ([role, name, phone]), and this page's own row and table code.
CC.app = {byId, STAGES, trades: () => A.trades, people: j => [...j.contacts.map(c=>[c[0], c[1], c[2]]), ...j.subs.map(s=>[s[0]+' contractor', s[1], s[2]])], row: j => row(j), bind, allJobs: () => allJobs()};
const hasPhone = j => j.contacts.some(c=>c[2]) || j.subs.some(s=>s[2]);

function tradeValue(j,k){ return j.value*TRADES[k].s; }
function compute(){
  jobs.forEach(j=>{
    j.age = daysAgo(j.date);
    j.fresh = (!!PREV && j.date>=PREV) || CC.isFresh(j.id);  // by date, or (cc.js) not on the page at the last visit
    j.value = j.cost;
    j.tv = isGC() ? tradeValue(j,'gc') : A.trades.reduce((a,k)=>a+tradeValue(j,k),0);
    j.c1 = !j.pub && j.stage>=0;
    j.c2 = j.c1 && (j.cost>=SRC.minCost || (j.units>=5 && j.cost>0) || !!j.noval);  // no cost means no estimate to show, except a new building whose value the city adds later (noval)
    j.c3 = j.c2 && j.cost<=50e6;
    j.inWin = j.age<A.days;  // "last 7 days" is today and the 6 before it
    j.c4 = j.c3 && j.inWin && j.stage<DONE && (!A.area||j.dist===A.area) && (A.stage==='open' || (A.stage==='pre'?j.stage<CFG.issuedAt:j.stage>=CFG.issuedAt)) && (A.res==='all' || (A.res==='res')===j.res);
    j.score = j.c4 ? Math.round(Math.max(0,35-j.age/A.days*35) + Math.min(35,Math.max(0,(Math.log10(Math.max(j.value,j.noval?2e6:1e5))-5.5)*14)) + j.kind.w + (j.units>1?5:0)) : 0;
  });
}
function ago(j){return j.age===0?'today':j.age===1?'yesterday':j.age+' days ago'}
function newPill(j){return j.age<=14?'<span class="pill p-go" style="margin-left:6px">NEW</span>':''}
function kindPill(j){return `<span class="pill p-${j.kind.k==='new'?'go':j.kind.k==='reno'?'rev':'wait'}">${esc(j.kind.t)}</span>`}
function stagePill(j){return j.stage<0?`<span class="pill p-obj">${esc(j.status)}</span>`:`<span class="pill p-${j.stage>=CFG.issuedAt?'rev':'wait'}">${STAGES[j.stage]}</span>`}
const takenBy = j => A.trades.map(k=>SUBTRADE[k]&&j.subs.find(s=>s[0]===SUBTRADE[k])).filter(Boolean);
function gcPill(j){return (j.fresh?'<span class="pill p-go" style="margin-left:6px">SINCE LAST VISIT</span>':'')+(hasPhone(j)?'<span class="pill p-wait" style="margin-left:6px">PHONE</span>':'')+(takenBy(j).length?'<span class="pill p-wait" style="margin-left:6px">YOUR TRADE NAMED</span>':'')}
function linksOf(j){
  return j.links.map(l=>({t:l[0],s:l[1],u:l[2]})).concat([
    {t:CFG.agency+' permit search',s:`Look up permit ${j.id} for its status, plans review and inspections`,u:CFG.permitSearch},
    {t:'Look up the project',s:'Search the address for the developer, architect or news',u:gsearch('"'+j.addr+'" '+CFG.city+(j.kind.k==='new'?' development':''))}]).map((l,i)=>Object.assign(l,{hot:i===0}));
}
const cell = v => '"'+(typeof v==='string'&&/^[=+\-@\t\r]/.test(v)?"'"+v:String(v==null?'':v)).replace(/"/g,'""')+'"';  // a leading = + - @ would run as a spreadsheet formula
const C = (c,i) => c?c[i]:'';
function sheetRow(j){return [j.date,j.stage<0?j.status:STAGES[j.stage],j.id,j.title,j.addr,j.dist,j.city,j.kind.t,j.use,j.sqft||'',j.units||'',j.stories||'',j.noval?'':Math.round(j.value),C(j.owner,1),C(j.owner,3).replace(/^Mailing address: /,''),C(j.arch,1),C(j.gc,1),C(j.gc,2),C(j.gc,3),j.subs.map(s=>s[0]+': '+s[1]+(s[2]?' '+s[2]:'')).join('; '),j.desc].map(cell).join(',')}
function sheet(list){return ['Date,Stage,Permit,Project,Address,District,Area,Type,Use,Sq ft,Units,Floors,Est. value,Owner,Owner mailing address,Architect,Contractor,Contractor phone,Contractor details,Trade contractors,Description'].concat(list.map(sheetRow)).join('\n')}

const KEYS={
  gc:/(\bstor(y|ies)\b|\bfloors?\b|\bunits?\b|construct|build|new|addition|renovat|remodel|demoli|shell|interior|build.?out)/i,
  frame:/(fram|wood|truss|carpent|\bstuds?\b|partition|sheath|joist|rafter)/i,
  concrete:/(foundation|slab|concrete|masonry|\bcbs\b|block|tie beam|pile|caisson|garage|parking|retaining)/i,
  site:/(clear|fill|grading|drainage|utilit|water|sewer|paving|parking|site)/i,
  hvac:/(hvac|\bac\b|a\/c|air condition|mechanical|ventilat|duct|exhaust|chiller|rtu)/i,
  elec:/(electric|solar|\bev\b|lighting|generator|battery|elevator|fire alarm|service)/i,
  plumb:/(plumb|bath|kitchen|laundry|sprinkler|\bwater\b|sewer|\bgas\b|fixture|restaurant|pool)/i,
  roof:/(\broofs?\b|rooftop|solar|truss|shingle|tile)/i,
  windows:/(window|storefront|fa[cç]ade|glass|glazing|\bdoors?\b|impact|shutter|curtain wall)/i,
  paint:/(stucco|paint|finish|interior|renovat|remodel|exterior|partition|ceiling)/i
};
function sentences(t){return (t.match(/[^.!?]+(?:\.\d+[^.!?]*)*[.!?]*(\s|$)/g)||[]).map(x=>x.trim()).filter(x=>x.length>8)}
function evidence(j,k){const re=KEYS[k];return sentences([j.desc,...j.scope].filter(Boolean).join('. ')).filter(x=>re.test(x)).slice(0,3)}
const TYPICAL=/(usually|likely|typical|common|est\.|often|plan for)/;

function tradeNeeds(j){
  const d=(j.desc+' '+j.scope.join(' ')+' '+j.use).toLowerCase(), has=re=>re.test(d), n=fmtN;
  const st=Math.max(1,j.stories||1), isNew=j.kind.k==='new', multi=j.units>=4, tall=st>=4&&!j.house, house=j.house;
  const foot=j.sqft?Math.round(j.sqft/st):0, size=j.sqft?`${n(j.sqft)} sq ft`:'size not stated';
  const what=house?`a ${st}-story house`:multi?`a ${st}-story, ${j.units}-unit building`:j.use?`${j.stories?'a '+st+'-story ':''}${j.use.toLowerCase()}`:'the building';
  const on=t=>{const s=j.subs.find(x=>x[0]===t);return s?`${s[1]} already holds the ${t.toLowerCase().replace(/ \(hvac\)/,'')} permit${s[2]?', '+s[2]:''}.`:null};
  const out={};
  out.gc=[ isNew?`New construction of ${what}${j.sqft?', '+size:''}.`:`${j.kind.t}: ${what} (${size}).`,
    j.gc?`${j.gc[1]} is the contractor on the permit${j.gc[2]?', '+j.gc[2]:''}.`:'No contractor is named yet.',
    j.stage<CFG.issuedAt?'The permit is still in review: the owner may not have bought out the trades.':'Permit issued: the contractor is buying out the trades now.',
    tall?'4+ floors usually means an elevator, sprinklers and a fire-rated stair core.':null ];
  out.frame=[ isNew&&house?(FL?'Florida houses are mostly concrete block with wood roof trusses: roof framing, interior partitions and blocking.':'Wood-frame house: walls, floor and roof framing, sheathing and blocking.'):isNew&&j.units>=4&&!tall?'Multifamily of this size is usually wood frame: walls, floors, roof trusses and sheathing.':isNew?'Usually a concrete or steel frame: metal-stud partitions, blocking and backing.':`${j.kind.t}: new partitions, soffits, blocking and backing.` ];
  out.concrete=[ isNew?(foot?`Foundation and slab under a footprint of roughly ${n(foot)} sq ft${FL?', plus block walls and tie beams':''}.`:FL?'Foundation, slab, block walls and tie beams.':'Footings and slab; footprint not stated.'):'Plan for limited concrete, mostly pads, openings and slab patching.',
    has(/pile|caisson/)?'Piles or caissons are mentioned.':null,
    has(/garage|parking|pool/)?'A garage, parking or pool is mentioned.':null ];
  out.site=[ isNew?(FL?'Clearing, fill, drainage and utility connections.':'Clearing, grading, erosion control and utility connections.'):'Little or no site work expected.',
    has(/demoli/)?'Demolition is part of the job.':null ];
  out.hvac=[ on('Mechanical (HVAC)'),
    multi?`${j.units} units: usually a split system or heat pump per unit, plus corridors and common areas.`:house?(FL?'Whole-house cooling and dehumidification.':'Whole-house heat pump or furnace and AC.'):`Heating, cooling and ventilation for ${j.sqft?n(j.sqft)+' sq ft of ':''}space${FL?'; Florida loads are cooling-driven':''}.` ];
  out.elec=[ on('Electrical'),
    multi?`New service with ${j.units} unit meters plus a house panel.`:house?'Residential service, likely 200A or more.':`Service and distribution for ${j.sqft?n(j.sqft)+' sq ft':'the space'}.`,
    has(/generator|solar|\bev\b|battery/)?'A generator, solar, EV charging or batteries are mentioned.':null ];
  out.plumb=[ on('Plumbing'),
    multi?`${j.units} kitchens and roughly ${Math.round(j.units*1.3)} bathrooms (est.), plus laundry.`:house?'Full house plumbing: kitchen, baths, laundry.':'Restrooms and fixtures for the space.',
    on('Fire protection'), multi||tall||has(/sprinkler/)?'A sprinkler system is likely required.':null ];
  out.roof=[ isNew?(foot?`Roughly ${n(foot)} sq ft of roof (about the footprint)${FL?', built to the Florida wind code':''}.`:FL?'New roof built to the Florida wind code.':'New roof; area not stated.'):(has(/roof/)?'Roof work is mentioned.':'No roof work stated.') ];
  out.windows=[ FL&&(isNew||has(/window|door|impact|storefront|glass/))?'Impact-rated windows and doors (or shutters) are required in this wind zone.':multi?`Windows for ${j.units} units.`:house&&isNew?'Full window and exterior door package.':has(/window|door|storefront|glass/)?'Window, door or storefront work is mentioned.':'Exterior openings not stated.',
    has(/storefront|retail|restaurant|commercial/)?'Storefront glazing at street level.':null ];
  out.paint=[ isNew?(FL?'Exterior stucco coatings, plus interior drywall: prime, two finish coats, touch-up.':'New drywall: prime, two finish coats, and touch-up at turnover.'):'Patch, prep and repaint after demo and new partitions.' ];
  for(const k in out) out[k]=out[k].filter(Boolean);
  return out;
}

function emailOwner(j){
  const scope=[j.sqft?`${fmtN(j.sqft)} sq ft`:'', j.units>1?`${j.units} units`:'', j.stories>1?`${j.stories} floors`:''].filter(Boolean).join(', ');
  return `Subject: ${j.title}: ${tdo()} pricing

Hi [name],

I saw the ${j.kind.t.toLowerCase()} permit${j.stage<CFG.issuedAt?' application':''} for ${j.addr} (${CFG.agency} ${j.id}${scope?', '+scope:''}).

From the permit, the ${isGC()?'job':tlabel()+' side'} looks like: ${sideOf(j).map(x=>x.replace(/\.$/,'')).join('; ').replace(/^./,c=>c.toLowerCase())}.

We do ${TS().need} on projects like this around ${CFG.short||CFG.city}, including [two local jobs]. ${j.noval?`Could you share the plans or scope so we can price the ${isGC()?'job':tlabel()+' package'}?`:`By our rough math the ${isGC()?'construction cost':tlabel()+' package'} here is in the ${fmt$(j.tv*0.8)} to ${fmt$(j.tv*1.2)} range.`}

${j.gc?`I see ${j.gc[1]} is on the permit. If they're still buying out the trades, I'm happy to send our number to them directly.`:'Can we get on the bid list?'} I'll call [Thursday] in case that's easier.

[Your name]
[Company] · [Phone]`;
}
function emailGC(j){
  return `Subject: ${j.title}: ${tdo()} sub

Hi [name],

I saw ${j.gc[1]} is the contractor on the permit for ${j.addr} (${CFG.agency} ${j.id}). We're a ${isGC()?'[general contractor]':`[${tlabel()}] contractor`} working around ${CFG.short||CFG.city}.

Are you still taking ${tdo()} numbers on this one? We can turn a price around in [3 days] from the drawings.

Thanks,
[Your name]
[Company] · [Phone]`;
}

const $ = s=>document.querySelector(s);
function save(){try{localStorage.setItem(CFG.key+'-assume',JSON.stringify(A))}catch(e){}}
function tradebar(){ CC.tradePicker($('#tradebar'), TRADES, A.trades, t=>{A.trades=t;save();refresh();CC.saveTrades(t);}); }
function areabar(){
  const bar=$('#borobar');
  bar.classList.toggle('hide', AREAS.length<2);
  if(AREAS.length<=6){
    bar.innerHTML='<span class="lbl">'+AREA_LBL+'</span>'+[''].concat(AREAS).map(b=>`<button class="tbtn ${b===A.area?'on':''}" data-b="${esc(b)}" aria-pressed="${b===A.area}">${esc(b?b.replace(/^District (\d+)$/,'D$1').replace(/^District ([A-Z])$/,'$1'):'All')}</button>`).join('');
    bar.querySelectorAll('.tbtn').forEach(b=>b.onclick=()=>{A.area=b.dataset.b;save();areabar();refresh()});
  } else {
    bar.innerHTML=`<label class="lbl" for="area-sel">${AREA_LBL}</label><span class="ctl" style="--r:20px;--gap:8px"><select id="area-sel">${[''].concat(AREAS).map(a=>`<option value="${esc(a)}" ${a===A.area?'selected':''}>${esc(a||`All ${AREAS.length} ${CFG.areaWord}s`)}</option>`).join('')}</select></span>`;
    $('#area-sel').onchange=e=>{A.area=e.target.value;save();refresh()};
  }
}
const callJobs = () => jobs.filter(j=>j.c4);
const stageLabel = () => A.stage==='pre'?STAGES[0].toLowerCase():A.stage==='permit'?'with a permit issued':'not yet complete';
function ticker(){
  const stale=daysAgo(PULLED);
  $('#ticker').innerHTML=`Pulled ${fdate(PULLED)}${stale>3?` <b class="warn">(${stale} days ago; the daily update is behind)</b>`:''} · <b>${fmtN(jobs.length)}</b> permits read ·${PREV?` <b>${callJobs().filter(j=>j.fresh).length}</b> on the list since your last visit (${fdate(PREV)}) ·`:''} <b>${callJobs().length}</b> on the call list (${esc(A.area||ALLA())}, last ${A.days} days) · ${TS().n} at ${Math.round(TS().s*100)}% of cost`;
}
const sum=(l,k)=>l.reduce((a,j)=>a+(j[k]||0),0);
function home(){
  const scope=jobs.filter(j=>(!A.area||j.dist===A.area)&&j.inWin);
  const c=callJobs();
  $('#h-big').textContent=fmt$(sum(c,'value'));
  const early=c.filter(j=>j.stage<CFG.issuedAt), phones=c.filter(hasPhone);
  const PHONES = jobs.some(hasPhone);  // cities that publish no phone numbers skip the phone count
  $('#h-lede').innerHTML=`<b>${fmtN(scope.length)}</b> permits of ${fmt$(SRC.minCost)} or more${scope.some(j=>j.noval)?' (or not yet valued)':''} ${CFG.early?'were filed':'were issued'} in ${esc(A.area||ALLA())} in the last ${A.days} days. <b>${c.length}</b> are private, local-builder size and ${stageLabel()}. That's about <b>${fmt$(sum(c,'tv'))}</b> of ${esc(tdo())} work${PHONES?`, and <b>${phones.length}</b> of them come with a phone number`:''}${CFG.early?`; <b>${early.length}</b> are still in review`:''}${c.some(j=>j.noval)?`. <b>${c.filter(j=>j.noval).length}</b> are new buildings with no value on the permit yet (the city adds it later), so they aren't in that total`:''}.`;
  const s1=scope.filter(j=>j.c1),s2=scope.filter(j=>j.c2),s3=scope.filter(j=>j.c3);
  const steps=[[CFG.early?'Filed':'Issued',`Permits, last ${A.days} days`,scope],['Cut 1','Private owner, still active',s1],['Cut 2',`A real job: ${fmt$(SRC.minCost)}+ value or 5+ units`,s2],['Cut 3','Local-builder size: under $50M',s3],['Call list',A.stage==='open'?'Not yet complete':A.stage==='pre'?STAGES[0]:'Permit issued',c]];
  $('#funnel').innerHTML=`<div class="pad" style="padding-bottom:4px"><h3 style="margin:2px 0 8px">From every permit to the first call</h3></div>`+
    steps.map((s,i)=>`<div class="step ${i>=4?'hot':''}"><div class="k">${s[0]}</div><div class="n">${fmtN(s[2].length)}</div><div class="t">${s[1]}</div><div class="m">${fmt$(sum(s[2],'value'))} est. value · ${fmt$(sum(s[2],'tv'))} ${esc(tdo())}<div class="bar"><span style="width:${(scope.length?s[2].length/scope.length*100:0).toFixed(1)}%"></span></div></div></div>`).join('');
  const ds={};c.forEach(j=>{ds[j.dist]=(ds[j.dist]||0)+1});
  const topD=Object.entries(ds).sort((a,b)=>b[1]-a[1])[0];
  $('#tiles').innerHTML=[
    PHONES?['With a phone number',phones.length,'call-list jobs with a number to call']:['With a named contact',c.filter(j=>j.contacts.length).length,'call-list jobs naming who to reach'],
    [CFG.early?'Still in review':'New construction',CFG.early?early.length:c.filter(j=>j.kind.k==='new').length,CFG.early?'call-list jobs with no permit issued yet':'ground-up projects on the call list'],
    ['Commercial',c.filter(j=>!j.res).length,'call-list jobs that aren\'t houses'],
    ['Busiest district',topD?topD[1]:0,topD?esc(topD[0])+' jobs on the list':'']
  ].map(t=>`<div class="panel tile"><div class="eyebrow">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
  const top=c.slice().sort((a,b)=>b.score-a.score).slice(0,8);
  $('#top5').innerHTML=head(true)+top.map((j,i)=>row(j,i+1)).join('');
  bind('#top5'); drawMap();
}
function head(rank){return `<thead><tr>${rank?'<th>#</th>':''}<th>Date</th><th>Project</th><th>Type and stage</th><th class="num">Sq ft</th><th class="num">Units</th><th class="num">Est. ${esc(tcol())}</th><th class="num">Score</th></tr></thead>`}
function row(j,rank){
  const who=j.owner?j.owner[1]:j.gc?'GC '+j.gc[1]:j.contacts.length?j.contacts[0][1]:'';
  const sub=[j.title!==j.addr?j.addr:'', j.city||j.dist, who, j.owner&&j.gc?'GC '+j.gc[1]:''].filter(Boolean).join(' · ');
  const d=j.desc||j.scope.join(', ')||(j.use!=='Commercial'?j.use:'');
  return `<tr class="row" data-id="${esc(j.id)}">${rank!==undefined?`<td class="rank">${rank}</td>`:''}<td class="num" style="text-align:left;white-space:nowrap">${fdate(j.date)}<div class="sub">${ago(j)}</div></td><td><div class="addr">${esc(j.title)}${newPill(j)}${gcPill(j)}</div><div class="sub">${esc(sub)}</div><div class="sub" style="max-width:52ch;margin-top:2px">${esc(d.length>150?d.slice(0,150).replace(/\s+\S*$/,'')+'…':d)}</div></td><td>${kindPill(j)}<div style="margin-top:4px">${stagePill(j)}</div></td><td class="num">${j.sqft?fmtN(j.sqft):'·'}</td><td class="num">${j.units>1?j.units:'·'}</td><td class="num">${j.noval?'<span class="sub">not stated yet</span>':fmt$(j.tv)}</td><td class="num">${j.score||'·'}</td></tr>`;
}
function bind(sel){document.querySelectorAll(sel+' tr.row').forEach(tr=>{tr.tabIndex=0;tr.setAttribute('aria-label','Open '+(tr.querySelector('.addr')||tr).textContent.trim().slice(0,90));tr.onclick=()=>{location.hash='job-'+tr.dataset.id};tr.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tr.onclick()}}})}
function assumeControls(){
  $('#assume1').innerHTML=`<div class="ctl"><label for="a-days">${CFG.early?'Filed':'Issued'} within</label><select id="a-days">${WINDOWS.map(d=>`<option value="${d}" ${d===A.days?'selected':''}>Last ${d} days</option>`).join('')}</select></div>
  <div class="ctl"><label for="a-stage">Stage</label><select id="a-stage"><option value="open">Any open job</option><option value="pre">${esc(STAGES[0])}${CFG.early?' (earliest)':''}</option><option value="permit">${CFG.early?'Permit issued':'Under inspection'}</option></select></div>
  <div class="ctl"><label for="a-res">Show</label><select id="a-res"><option value="all">Commercial and homes</option><option value="com">Commercial only</option><option value="res">Homes only</option></select></div>
  ${PREV?`<div class="ctl"><label for="a-fresh">Show</label><select id="a-fresh"><option value="">Whole list</option><option value="1">Since last visit only</option></select></div>`:''}
  <button class="btn ghost" id="sheetbtn" style="margin-left:auto">Copy contact sheet (CSV)</button>`;
  $('#a-stage').value=A.stage; $('#a-res').value=A.res;
  $('#sheetbtn').onclick=async()=>{const c=callJobs().filter(j=>(!freshOnly||j.fresh)&&CC.listFilter(j)).sort((a,b)=>b.score-a.score);  /* what the list shows: "Since last visit only" and cc.js's bid-window filter */try{await navigator.clipboard.writeText(sheet(c));$('#sheetbtn').textContent='Copied '+c.length+' rows'}catch(e){$('#sheetbtn').textContent='Copy blocked by browser'}};
  $('#a-days').onchange=e=>{A.days=+e.target.value;save();refresh()};
  if($('#a-fresh')){$('#a-fresh').value=freshOnly?'1':'';$('#a-fresh').onchange=e=>{freshOnly=!!e.target.value;callShown=PAGE;callList()};}
  $('#a-stage').onchange=e=>{A.stage=e.target.value;save();refresh()};
  $('#a-res').onchange=e=>{A.res=e.target.value;save();refresh()};
}
const PAGE=150;
let callShown=PAGE, allShown=PAGE, freshOnly=false;
function more(id,shown,total){return total>shown?`<div class="pad" style="text-align:center"><button class="btn ghost" id="${id}">Show ${Math.min(PAGE,total-shown)} more (${fmtN(total-shown)} hidden)</button></div>`:''}
function callList(){
  const c=callJobs().filter(j=>!freshOnly||j.fresh).sort((a,b)=>b.score-a.score);
  $('#call-count').textContent=`${c.length} projects · ${fmt$(sum(c,'tv'))} of ${tdo()} work · sorted by score`;
  $('#calltable').innerHTML=head(true)+'<tbody>'+c.slice(0,callShown).map((j,i)=>row(j,i+1)).join('')+'</tbody>';
  $('#callmore').innerHTML=more('callmorebtn',callShown,c.length);
  if($('#callmorebtn')) $('#callmorebtn').onclick=()=>{callShown+=PAGE;callList()};
  bind('#calltable');
}
let sortK='age',sortDir=1;
const sortVal={kind:j=>j.kind.t+j.stage,name:j=>j.title};
function allJobs(){
  const q=$('#f-q').value.toLowerCase(),b=$('#f-b').value,s=$('#f-s').value,st=$('#f-st').value,c=$('#f-c').value;
  let list=jobs.filter(j=>(!b||j.dist===b)&&(!s||j.kind.t===s)&&(st===''||j.stage===+st)&&(!c||j.c4)&&(!q||[j.title,j.addr,j.id,j.city,j.desc,j.use,...j.contacts.map(x=>x[1]),...j.subs.map(x=>x[1])].join(' ').toLowerCase().includes(q)));
  const val=sortVal[sortK]||(j=>j[sortK]);
  list.sort((x,y)=>{const a=val(x),bb=val(y);return (a>bb?1:a<bb?-1:0)*sortDir});
  $('#f-count').textContent=fmtN(list.length)+' permits';
  const cols=[['age','Date'],['name','Project'],['kind','Type and stage'],['sqft','Sq ft','num'],['units','Units','num'],['tv','Est. '+tcol(),'num'],['score','Score','num']];
  $('#alltable').innerHTML='<thead><tr>'+cols.map(k=>`<th class="${k[2]||''}" data-k="${k[0]}" tabindex="0" aria-sort="${sortK===k[0]?(sortDir>0?'ascending':'descending'):'none'}">${esc(k[1])}${sortK===k[0]?(sortDir>0?' ↑':' ↓'):''}</th>`).join('')+'</tr></thead><tbody>'+list.slice(0,allShown).map(j=>row(j)).join('')+'</tbody>';
  $('#allmore').innerHTML=more('allmorebtn',allShown,list.length);
  if($('#allmorebtn')) $('#allmorebtn').onclick=()=>{allShown+=PAGE;allJobs()};
  document.querySelectorAll('#alltable th').forEach(th=>th.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();th.click()}});
  document.querySelectorAll('#alltable th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(sortK===k)sortDir*=-1;else{sortK=k;sortDir=(k==='name'||k==='age'||k==='kind')?1:-1}allJobs()});
  bind('#alltable');
}
function people(){
  const c=callJobs();
  const group=role=>{const g=new Map();c.forEach(j=>{new Set(j.contacts.filter(x=>x[0]===role).map(x=>x[1])).forEach(k=>{const p=j.contacts.find(x=>x[1]===k);const e=g.get(k)||{name:k,role:role+(p[2]?' · '+p[2]:''),jobs:[]};e.jobs.push(j);g.set(k,e)})});return [...g.values()].filter(e=>e.jobs.length>1).sort((a,b)=>b.jobs.length-a.jobs.length||sum(b.jobs,'tv')-sum(a.jobs,'tv')).slice(0,40)};
  const table=(rows,label)=>'<thead><tr><th>'+label+'</th><th class="num">Jobs on list</th><th class="num">Est. '+esc(tcol())+'</th><th>Projects</th></tr></thead><tbody>'+(rows.map(e=>`<tr><td class="addr">${esc(e.name)}<div class="sub">${esc(e.role)}</div><a class="sub" href="${esc(gsearch(e.name+' '+CFG.city))}" target="_blank" rel="noopener">Look up ↗</a></td><td class="num">${e.jobs.length}</td><td class="num">${fmt$(sum(e.jobs,'tv'))}</td><td>${e.jobs.slice(0,12).map(j=>`<a class="chip" href="#job-${esc(j.id)}">${esc(j.title)}</a>`).join('')}${e.jobs.length>12?`<span class="sub"> +${e.jobs.length-12} more</span>`:''}</td></tr>`).join('')||'<tr><td colspan="4" class="sub">Nobody has more than one job on the current call list. Widen the window.</td></tr>')+'</tbody>';
  $('#ownertable').innerHTML=table(group('Owner'),'Owner or developer');
  if(CFG.proRole) $('#protable').innerHTML=table(group(CFG.proRole),CFG.proRole);
  else $('#protable').closest('.panel').classList.add('hide');
  $('#gctable').innerHTML=table(group('Contractor'),'Contractor');
}
function shareTable(){
  $('#sharetable').innerHTML='<thead><tr><th>Trade</th><th class="num">Share of cost</th><th>What it covers</th></tr></thead><tbody>'+Object.values(TRADES).map(t=>`<tr><td>${t.n}</td><td class="num">${Math.round(t.s*100)}%</td><td>${esc(t.need)}</td></tr>`).join('')+'</tbody>';
  $('#how-min').textContent=fmt$(SRC.minCost);
  $('#how-pull').textContent=`This page holds ${fmtN(jobs.filter(j=>!j.noval).length)} permits ${CFG.early?'filed':'issued'} ${fdate(SINCE)} to ${fdate(PULLED)} with an estimated value of ${fmt$(SRC.minCost)} or more${jobs.some(j=>j.noval)?`, plus ${fmtN(jobs.filter(j=>j.noval).length)} new buildings and large projects whose value the city has not added to the permit yet`:''}: ${fmtN(jobs.filter(hasPhone).length)} of them with a contractor phone number.`;
}
function jobView(id){
  const j=byId.get(id);
  if(!j){$('#v-job').innerHTML='<section><h2>Project not found</h2><p><a href="#jobs">Back to all permits</a></p></section>';return}
  const why=j.stage<0?`The application is ${j.status.toLowerCase()}.`:j.pub?'Public owner: goes to public bid.':!j.c2?'Under '+fmt$(SRC.minCost)+'.':!j.c3?'Over $50M: a major-GC job.':!j.inWin?`${j.age} days ago, outside the last ${A.days} days.`:j.stage>=DONE?'Already complete.':A.area&&j.dist!==A.area?'Outside the selected district.':A.res!=='all'?'Filtered out by the commercial / homes setting.':'Filtered out by the stage setting.';
  const same=j.owner?jobs.filter(x=>x!==j&&x.owner&&x.owner[1]===j.owner[1]).slice(0,10):[];
  const dates=STAGES.map((_,i)=>CFG.early&&i===0?j.applied:i===CFG.issuedAt?j.issued:'');  // filed date on the first stage, issue date on the permit stage
  const steps=STAGES.map((s,i)=>`<div class="${i<=j.stage?'on':''}">${s}${dates[i]?' · '+fdate(dates[i]):''}</div>`).join('');
  const N=tradeNeeds(j), keys=[...A.trades,...Object.keys(TRADES).filter(k=>!A.trades.includes(k))];
  const taken=takenBy(j);
  const people=[...j.contacts, ...j.subs.map(s=>[s[0]+' contractor', s[1], s[2], 'Holds the '+s[0].toLowerCase().replace(/ \(hvac\)/,'')+' permit on this project'])];
  $('#v-job').innerHTML=`<section>
    <div class="crumb"><a href="#call-list">Call list</a> / ${esc(j.dist)} / ${esc(j.id)}</div>
    <div class="job-hero"><div><h2>${esc(j.title)}</h2><div class="sub" style="margin:-4px 0 8px">${j.addr&&j.title!==j.addr?esc(j.addr)+' · ':''}${esc(j.city?j.city+' · ':'')}${esc(j.dist)} · <b style="color:var(--ink)">${CFG.early?'Filed':'Issued'} ${fdate(j.date)}</b> (${ago(j)})${newPill(j)}</div><div>${kindPill(j)} ${stagePill(j)} ${j.c4?`<span class="chip">Call list · score ${j.score}</span>`:`<span class="chip">Not on the call list. ${esc(why)}</span>`}</div></div>
    <div style="text-align:right"><div class="eyebrow">Est. ${esc(tcol())}</div>${j.noval?`<div class="big">Not stated yet</div><div class="sub">The city adds the value to the permit later</div>`:`<div class="big">${fmt$(j.tv)}</div><div class="sub">of ${fmt$(j.value)} estimated value on the permit</div>`}</div></div>
  </section>
  ${taken.length?`<div class="panel pad" style="margin-bottom:20px;border-color:var(--bad)"><h3 style="margin:0 0 4px">Your trade's permit is already pulled</h3><p class="note" style="margin:0">${taken.map(s=>`${esc(s[1])} holds the ${esc(s[0].toLowerCase())} permit${s[2]?', '+esc(s[2]):''}.`).join(' ')} That contractor is likely on the job; this one is better for supplying them.</p></div>`:''}
  <div class="panel pad" style="margin-bottom:20px">
    <h3>Where it stands</h3>
    <div class="steps">${steps}</div>
    <p class="note" style="margin:0">Status: <b style="color:var(--ink)">${esc(j.status)}</b>.${j.applied&&j.issued?` Applied ${fdate(j.applied)}, issued ${fdate(j.issued)} (${daysAgo(j.applied)-daysAgo(j.issued)} days in review).`:''}</p>
  </div>
  <div class="grid2">
    <div class="panel pad">
      <h3>What the permit says</h3>
      <dl class="facts">
        <dt>Permit</dt><dd>${esc(j.id)}${j.master?` <span class="sub">master permit ${esc(j.master)}</span>`:''}${j.permits>1?` <span class="sub">and ${j.permits-1} more under it</span>`:''}</dd>
        <dt>Type</dt><dd>${esc(j.kind.t)} <span class="sub">${j.res?'Residential':'Commercial'}</span></dd>
        ${j.use?`<dt>Use</dt><dd>${esc(j.use)}</dd>`:''}
        ${j.desc?`<dt>Description (as filed)</dt><dd>${esc(j.desc)}</dd>`:''}
        ${j.scope.length?`<dt>Scope on the permit</dt><dd>${j.scope.map(esc).join('<br>')}</dd>`:''}
        <dt>Estimated value</dt><dd>$${fmtN(j.cost)}</dd>
        <dt>Floor area</dt><dd>${j.sqft?fmtN(j.sqft)+' sq ft':'Not stated'}</dd>
        ${j.stories?`<dt>Floors</dt><dd>${j.stories}</dd>`:''}
        ${j.units>1?`<dt>Units</dt><dd>${j.units}</dd>`:''}
      </dl>
    </div>
    <div style="display:grid;gap:20px">
      <div class="panel pad"><h3>Every trade on this job</h3><table class="mini"><tbody>${Object.entries(TRADES).map(([k,t])=>`<tr${A.trades.includes(k)?' style="color:var(--accent)"':''}><td>${t.n}</td><td class="num">${j.noval?'·':fmt$(tradeValue(j,k))}</td></tr>`).join('')}</tbody></table><p class="note">Rule-of-thumb shares${FL?' for Florida construction':''} of the estimated value on the permit, which is often stated low.</p></div>
      ${same.length?`<div class="panel pad"><h3>Same owner, other jobs</h3>${same.map(s=>`<a class="chip" href="#job-${esc(s.id)}">${esc(s.title)}</a>`).join('')}<p class="note">One relationship, several jobs.</p></div>`:''}
    </div>
  </div>
  <section style="padding-bottom:0"><div class="panel pad" style="border-color:var(--accent)">
    <h3>Who's on the project</h3>
    <div class="cards">${people.map(c=>`<a class="card" href="${esc(gsearch(c[1]+' '+CFG.city))}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit"><span>${esc(c[0])}</span><b>${esc(c[1])} ↗</b>${c[2]?`<span style="display:block;margin-top:6px;color:var(--ink);font-family:var(--mono);font-size:var(--t-s)">${esc(c[2])}</span>`:''}${c[3]?`<span>${esc(c[3])}</span>`:''}</a>`).join('')||'<p class="note">No names on the permit.</p>'}</div>
    <p class="note">${esc(CFG.contactsNote)}</p>
  </div></section>
  <section style="padding-bottom:0"><div class="panel pad">
    <h3>What they need from each trade</h3>
    <p class="note" style="margin-top:-4px">Each card quotes the permit where it mentions the trade, then what the numbers mean. Your trade is first.</p>
    <div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr))">${keys.map(k=>{const E=evidence(j,k);return `<div class="card" style="${A.trades.includes(k)?'border-color:var(--accent)':''}"><b style="display:flex;justify-content:space-between;gap:8px"><span${A.trades.includes(k)?' style="color:var(--accent)"':''}>${TRADES[k].n}</span>${j.noval?'':`<span class="sub" style="font-family:var(--mono)">~${fmt$(tradeValue(j,k))}</span>`}</b>${E.length?`<div style="margin:8px 0 6px;font-size:var(--t-s)"><div class="eyebrow" style="margin-bottom:4px">The permit says</div>${E.map(e=>`<div style="border-left:2px solid var(--accent);padding:2px 0 2px 8px;margin-bottom:6px;color:var(--ink)">&ldquo;${esc(e)}&rdquo;</div>`).join('')}</div>`:`<div class="sub" style="margin:8px 0 6px;font-size:var(--t-s)">The permit doesn't mention this trade directly.</div>`}<div class="eyebrow" style="margin:8px 0 2px">What that means for you</div><ul style="margin:4px 0 0;padding-left:18px;font-size:var(--t-s);color:var(--mute)">${N[k].map(x=>`<li style="margin-bottom:4px">${esc(x)}${TYPICAL.test(x)?' <span class="chip" style="font-size:var(--t-s)">typical, not stated</span>':''}</li>`).join('')}</ul></div>`}).join('')}</div>
  </div></section>
  <section>
    <div class="panel pad">
      <h3>Open the records</h3>
      <div class="cards">${linksOf(j).filter(l=>/^https:\/\//i.test(l.u)).map(l=>`<a class="card" href="${esc(l.u)}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit;${l.hot?'border-color:var(--accent)':''}"><b>${esc(l.t)} ↗</b><span>${esc(l.s)}</span></a>`).join('')}</div>
    </div>
  </section>
  <section style="padding-top:0">
    <div class="panel pad">
      <div class="row-actions" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Touch 1 · the owner${j.owner?', '+esc(j.owner[1]):''}</h3><button class="btn" id="copy1">Copy email</button></div>
      <div class="email">${esc(emailOwner(j))}</div>
      <p class="note">Fill in the bracketed parts first.${j.owner&&j.owner[3]&&/Mailing/.test(j.owner[3])?' '+esc(j.owner[3])+' — a letter there reaches the owner.':''}</p>
    </div>
  </section>
  ${j.gc?`<section style="padding-top:0">
    <div class="panel pad">
      <div class="row-actions" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Touch 2 · the contractor, ${esc(j.gc[1])}${j.gc[2]?' <span class="sub" style="font-family:var(--mono)">'+esc(j.gc[2])+'</span>':''}</h3><button class="btn" id="copy2">Copy email</button></div>
      <div class="email">${esc(emailGC(j))}</div>
    </div>
  </section>`:''}`;
  const cp=(sel,fn)=>{if(!$(sel))return;$(sel).onclick=async()=>{try{await navigator.clipboard.writeText(fn(j));$(sel).textContent='Copied'}catch(e){$(sel).textContent='Select and copy the text'}}};
  cp('#copy1',emailOwner); cp('#copy2',emailGC);
  window.scrollTo(0,0);
}

let MAP=null, MAPAREA=null;
function drawMap(){
  const box=$('#map'); if(!box||box.offsetParent===null||!window.CCMap) return;
  if(!MAP) MAP=new CCMap(box,{shapes:window.CC_SHAPES||{}, mine:D.areas, hint:$('#map-hint'), unit:'district', onOpen:id=>{location.hash='job-'+id}});
  MAP.setItems(jobs.filter(j=>j.lat&&j.lng&&j.inWin&&j.c3&&(!A.area||j.dist===A.area)).map(j=>({id:j.id, lat:j.lat, lng:j.lng, v:j.tv, hot:!!j.c4,
    title:j.title, sub:`${j.city||j.dist} · ${j.kind.t} · ${ago(j)}`,
    val:`${j.noval?'Value not stated yet':fmt$(j.tv)+' est. '+tcol()}${j.c4?'':' · not on your call list'}`})));
  if(A.area!==MAPAREA){ MAPAREA=A.area; A.area ? MAP.fitArea(A.area) : MAP.fitMine(); }
}

function refresh(){compute();callShown=PAGE;allShown=PAGE;ticker();route()}
function route(){
  const h=(location.hash||'#home').slice(1);
  const v=h.startsWith('job-')?'job':(['home','call-list','jobs','people','how'].includes(h)?h:'home');
  document.querySelectorAll('.view').forEach(e=>e.classList.add('hide'));
  $('#v-'+v).classList.remove('hide');
  document.querySelectorAll('#tabs a').forEach(a=>{a.classList.toggle('on',a.dataset.v===v);a.dataset.v===v?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current')});
  if(v==='home')home();if(v==='call-list')callList();if(v==='jobs')allJobs();if(v==='people')people();if(v==='how')shareTable();if(v==='job')jobView((()=>{try{return decodeURIComponent(h.slice(4))}catch(e){return h.slice(4)}})());
}
function init(){
  AREAS.forEach(b=>$('#f-b').insertAdjacentHTML('beforeend',`<option>${esc(b)}</option>`));
  [...new Set(jobs.map(j=>j.kind.t))].sort().forEach(t=>$('#f-s').insertAdjacentHTML('beforeend',`<option>${esc(t)}</option>`));
  STAGES.forEach((s,i)=>$('#f-st').insertAdjacentHTML('beforeend',`<option value="${i}">${esc(s)}</option>`));
  ['#f-q','#f-b','#f-s','#f-st','#f-c'].forEach(s=>$(s).addEventListener('input',()=>{allShown=PAGE;allJobs()}));
  tradebar();areabar();assumeControls();
  window.addEventListener('resize',()=>{if(!$('#v-home').classList.contains('hide'))drawMap()});
  window.addEventListener('hashchange',route);
  refresh();
}
init();
