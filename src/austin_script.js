const SRC = __AUSTIN__;
const PULLED = SRC.pulled, SINCE = SRC.since, SP_SINCE = SRC.spSince || SRC.since;
const NOW = new Date(), TODAY = Date.UTC(NOW.getFullYear(), NOW.getMonth(), NOW.getDate());
const gsearch = q => "https://www.google.com/search?q="+encodeURIComponent(q);
const TRADES = {
  gc:{n:'General contractor',s:1,need:'general contracting'},  // s:1 = the full construction cost
  frame:{n:'Framing & carpentry',s:.09,need:'framing, rough carpentry, sheathing and blocking'},
  concrete:{n:'Concrete',s:.09,need:'footings, slabs on grade, tilt-wall panels and site concrete'},
  site:{n:'Site work',s:.08,need:'clearing, grading, detention ponds, paving and utilities'},
  hvac:{n:'HVAC',s:.11,need:'heating, cooling and ventilation'},
  elec:{n:'Electrical',s:.09,need:'service, distribution, lighting and low voltage'},
  plumb:{n:'Plumbing',s:.07,need:'domestic water, sanitary, gas, sprinklers and fixtures'},
  roof:{n:'Roofing',s:.03,need:'roofing, flashing and waterproofing'},
  windows:{n:'Windows & doors',s:.05,need:'windows, storefront and exterior doors'},
  paint:{n:'Painting',s:.03,need:'interior and exterior painting, coatings and wall finishes'}
};
// Trades whose own permit Austin publishes: the permit's trade name as the pull writes it.
const SUBTRADE = {elec:'Electrical', hvac:'Mechanical (HVAC)', plumb:'Plumbing'};
const tname = k => { const n=TRADES[k].n; return /^(GC|HVAC)/.test(n)?n:n.toLowerCase(); };
const tlabel = () => { const n=A.trades.map(tname); return n.length<3 ? n.join(' and ') : n.slice(0,-1).join(', ')+' and '+n[n.length-1]; };
const TS = () => A.trades.length===1 ? TRADES[A.trades[0]] : {n:A.trades.map(k=>TRADES[k].n).join(' + '), s:A.trades.includes('gc')?1:A.trades.reduce((a,k)=>a+TRADES[k].s,0), need:A.trades.includes('gc')?TRADES.gc.need:A.trades.map(k=>TRADES[k].need).join('; ')};
const isGC = () => A.trades.includes('gc');
const tdo = () => isGC() ? 'construction' : tlabel();
const tcol = () => isGC() ? 'construction value' : tlabel();
const sideOf = j => { const N=tradeNeeds(j); return A.trades.flatMap(k=>N[k].slice(0,A.trades.length>1?1:2)); };

// The council districts this user picked, in number order.
const DISTS = ['District 1','District 2','District 3','District 4','District 5','District 6','District 7','District 8','District 9','District 10'].filter(d=>D.areas.includes(d));
const ALLD = () => DISTS.length===10 ? 'Austin' : DISTS.length===1 ? DISTS[0] : DISTS.slice(0,-1).join(', ')+' and '+DISTS[DISTS.length-1];
const WINDOWS = [7,14,30,60,90,180,365];
const A = {psf:300, trades:['concrete'], days:30, dist:'', stage:'open'};
try{const s=JSON.parse(localStorage.getItem('atx-assume')||'null'); if(s){A.psf=s.psf||A.psf; if(Array.isArray(s.trades)){const t=s.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t} if(WINDOWS.includes(s.days))A.days=s.days; if(DISTS.includes(s.dist))A.dist=s.dist; if(['open','pre','permit'].includes(s.stage))A.stage=s.stage;}}catch(e){}
if(D.trades&&D.trades.length){const t=D.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t;}  // the account's trades win over this browser's
let PREV='';
try{const today=new Date(TODAY).toISOString().slice(0,10), v=JSON.parse(localStorage.getItem('atx-visit')||'null')||{}; PREV=v.last===today?(v.prev||''):(v.last||''); localStorage.setItem('atx-visit',JSON.stringify({last:today,prev:PREV}));}catch(e){}
// Public owners and public works go to public bid.
const PUBLIC = /\b(City of Austin|Austin ISD|AISD|Austin Public Schools|Public Schools|Independent School|\bISD\b|Travis County|Williamson County|State of Texas|Texas Department|TxDOT|University of Texas|UT Austin|Austin Community College|Capital Metro|Austin Energy|Austin Water|Public Project|PULBLIC PROJECT|Housing Authority|Central Health)\b/i;  // PULBLIC: the city's own misspelling, on real filings
const fmt$ = v => v>=1e9? '$'+(v/1e9).toFixed(2)+'B' : v>=1e6? '$'+(v/1e6).toFixed(1)+'M' : v>=1e3? '$'+Math.round(v/1e3)+'K' : '$'+Math.round(v);
const fmtN = v => Math.round(v).toLocaleString('en-US');
const esc = s => String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const fdate = iso => { if(!iso) return ''; const [y,m,d]=iso.split('-').map(Number); return d+' '+MON[m-1]+' '+y; };
const daysAgo = iso => { if(!iso) return 9999; const [y,m,d]=iso.split('-').map(Number); return Math.max(0,Math.round((TODAY-Date.UTC(y,m-1,d))/864e5)); };
const STAGES = ['Site plan filed','Site plan in review','Site plan approved','Permit issued','Finaled'];
function stageOf(j){
  if(j.src==='bp') return /Final/i.test(j.status) ? 4 : /Expired|Void|Withdrawn|Cancel/i.test(j.status) ? -1 : 3;
  const s=j.status;
  if(/Withdrawn|Abort|Expired|Rejected|Inactive|Void|Denied|Closed/i.test(s)) return -1;
  if(/^CC |Intake/i.test(s)) return 0;   // intake and completeness check ("CC Approved" means complete, not approved)
  if(/Approved|Released/i.test(s)) return 2;
  return 1;
}
const KINDS = {
  sp:{k:'early',t:'Site plan, no permit yet',w:25},
  New:{k:'new',t:'New building',w:22},
  Shell:{k:'new',t:'New shell building',w:20},
  Addition:{k:'reno',t:'Addition',w:15},
  'Addition and Remodel':{k:'reno',t:'Addition and remodel',w:15},
  Remodel:{k:'amend',t:'Remodel or finish-out',w:10}
};
const kindOf = j => j.src==='sp' ? KINDS.sp : KINDS[j.work] || KINDS.Remodel;

const jobs = SRC.rows.map(r=>{
  const j = Object.assign({}, r);
  const who = p => p&&(p[0]||p[1]) ? p : null;
  j.gc = who(r.gc); j.app = who(r.app); j.owner = who(r.owner); j.eng = who(r.eng); j.sp = r.sp||null; j.subs = r.subs||[];
  j.kind = kindOf(j); j.stage = stageOf(j);
  j.title = j.name || j.addr;
  j.house = /Single Family|Two Family|Duplex/i.test(j.use);
  j.pub = PUBLIC.test([j.owner&&j.owner[0], j.owner&&j.owner[1], j.name, j.desc].join(' ')) || /Public\/Civic|Horizontal Infrastructure/.test(j.sp?j.sp.use:'') || /School|Educational/i.test(j.use)&&PUBLIC.test(j.desc);
  return j;
});
const byId = new Map(jobs.map(j=>[j.id,j]));
// cc.js adds lead tracking, bid timing and company profiles (#pro-NAME) using these: every job, the stages, the trades
// picked, who is named on a job ([role, name, phone]), and this page's own row and table code.
CC.app = {byId, STAGES, trades: () => A.trades, people: j => [['Owner', j.owner&&(j.owner[0]||j.owner[1])], ['Engineering firm', j.eng&&j.eng[0]], ['Contractor', j.gc&&j.gc[0]]], row: j => row(j), bind, allJobs: () => allJobs()};
const ownerName = j => j.owner&&(j.owner[0]||j.owner[1]) || 'Owner not stated';
const hasOwner = j => !!(j.owner&&(j.owner[0]||j.owner[1]));
const engName = j => j.eng&&(j.eng[0]||j.eng[1]) || '';

function psfTier(j){return j.house?[.75,'house']:j.floors>=7?[1.15,'7+ stories']:[1,'low or mid-rise']}
function tradeValue(j,k){ return j.value*TRADES[k].s; }
function compute(){
  jobs.forEach(j=>{
    j.age = daysAgo(j.date);
    j.fresh = (!!PREV && j.date>=PREV) || CC.isFresh(j.id);  // by date, or (cc.js) not on the page at the last visit
    j.fromCost = j.cost>0;
    j.psf = Math.round(A.psf*psfTier(j)[0]);
    j.value = j.fromCost ? j.cost : j.sqft*j.psf;
    j.noSize = !j.value;
    j.tv = isGC() ? tradeValue(j,'gc') : A.trades.reduce((a,k)=>a+tradeValue(j,k),0);
    j.c1 = !j.pub && j.stage>=0;
    j.c2 = j.c1 && (j.src==='sp' || j.sqft>=5000 || j.units>=5 || j.cost>=SRC.minCost);
    j.c3 = j.c2 && j.sqft<=250000 && j.cost<=50e6;
    j.inWin = j.age<A.days;  // "last 7 days" is today and the 6 before it
    j.c4 = j.c3 && j.inWin && j.stage<4 && (!A.dist||j.dist===A.dist) && (A.stage==='open' || (A.stage==='pre'?j.stage<3:j.stage===3));
    // A site plan has no size yet: score it as a mid-size job ($2M) so it ranks with the permitted ones.
    const sv = j.noSize ? 2e6 : j.value;
    j.score = j.c4 ? Math.round(Math.max(0,35-j.age/A.days*35) + Math.min(35,Math.max(0,(Math.log10(Math.max(sv,1e5))-5.5)*14)) + j.kind.w + (j.units>0?5:0)) : 0;
  });
}
const valTxt = j => j.noSize ? '<span class="sub">no size yet</span>' : fmt$(j.tv);
function ago(j){return j.age===0?'today':j.age===1?'yesterday':j.age+' days ago'}
const what = j => j.src==='sp' ? 'site plan filed' : 'permit issued';
function newPill(j){return j.age<=14?'<span class="pill p-go" style="margin-left:6px">NEW</span>':''}
function kindPill(j){return `<span class="pill p-${j.kind.k==='early'||j.kind.k==='new'?'go':j.kind.k==='reno'?'rev':'wait'}">${esc(j.kind.t)}</span>`}
function stagePill(j){return j.stage<0?`<span class="pill p-obj">${esc(j.status||'Closed')}</span>`:`<span class="pill p-${j.stage>=3?'rev':'wait'}">${STAGES[j.stage]}</span>`}
const hasPhone = j => [j.owner,j.eng,j.gc,j.app].some(p=>p&&p[2]) || j.subs.some(s=>s[3]);
function gcPill(j){return (j.fresh?'<span class="pill p-go" style="margin-left:6px">SINCE LAST VISIT</span>':'')+(j.gc?'<span class="pill p-rev" style="margin-left:6px">GC ON PERMIT</span>':'')+(hasPhone(j)?'<span class="pill p-wait" style="margin-left:6px">PHONE</span>':'')}
// Contractors already holding the permit for one of the selected trades.
const takenBy = j => A.trades.map(k=>SUBTRADE[k]&&j.subs.find(s=>s[0]===SUBTRADE[k])).filter(Boolean);
function linksOf(j){
  const L=[];
  if(j.bpLink) L.push({t:'Building permit in Austin Build + Connect',s:`Permit ${j.id}${j.nbp>1?' and '+(j.nbp-1)+' more on this property':''}: status, inspections and contacts`,u:j.bpLink,hot:1});
  if(j.sp&&j.sp.link) L.push({t:'Site plan in Austin Build + Connect',s:`Case ${j.sp.num}: plans, review comments and reviewers`,u:j.sp.link,hot:!j.bpLink});
  L.push({t:'Look up the owner',s:'Search for '+ownerName(j)+' and this address',u:gsearch('"'+ownerName(j)+'" '+j.addr+' Austin TX')});
  if(j.tcad) L.push({t:'Travis County property record',s:'Owner of record, lot size and value for property '+j.tcad,u:gsearch('Travis Central Appraisal District '+j.tcad)});
  return L;
}
const cell = v => '"'+(typeof v==='string'&&/^[=+\-@\t\r]/.test(v)?"'"+v:String(v==null?'':v)).replace(/"/g,'""')+'"';  // a leading = + - @ would run as a spreadsheet formula
const P = (p,i) => p?p[i]:'';
function sheetRow(j){return [j.date,what(j),j.id,j.sp?j.sp.num:'',j.title,j.addr,j.dist,j.kind.t,j.status,j.sqft||'',j.units||'',j.floors||'',j.noSize?'':Math.round(j.value),j.noSize?'no size yet':j.fromCost?'stated valuation':'floor area estimate',P(j.owner,0),P(j.owner,1),P(j.owner,2),P(j.eng,0),P(j.eng,1),P(j.eng,2),P(j.gc,0),P(j.gc,1),P(j.gc,2),j.subs.map(s=>s[0]+': '+s[1]+(s[3]?' '+s[3]:'')).join('; '),j.desc,j.bpLink||(j.sp?j.sp.link:'')].map(cell).join(',')}
function sheet(list){return ['Date,Latest step,Permit or case,Site plan case,Project,Address,District,Type,Status,Sq ft,Units,Stories,Est. value,Value source,Owner,Owner contact,Owner phone,Engineer firm,Engineer,Engineer phone,General contractor,GC contact,GC phone,Trade contractors,Description,City record'].concat(list.map(sheetRow)).join('\n')}

const KEYS={
  gc:/(\bstor(y|ies)\b|\bunits?\b|construct|build|erect|addition|renovat|demoli|finish.?out|shell|multi.?family|podium)/i,
  frame:/(fram|wood|timber|carpent|\bstuds?\b|partition|sheath|truss|joist|rafter|\bstor(y|ies)\b)/i,
  concrete:/(foundation|slab|concrete|garage|parking|retaining|\bwalls?\b|tilt|podium|sidewalk|curb|footing|masonry)/i,
  site:/(clear|grading|cut|fill|detention|pond|drainage|storm|parking|paving|driveway|utilit|water|wastewater|site improvements)/i,
  hvac:/(hvac|heat|cool|mechanical|ventilat|\bac\b|air condition|duct|exhaust|rtu|vrf|kitchen hood)/i,
  elec:/(electric|solar|\bev\b|charg|lighting|generator|battery|elevator|fire alarm|service)/i,
  plumb:/(plumb|bath|kitchen|laundry|sprinkler|\bwater\b|wastewater|\bgas\b|fixture|restaurant|grease)/i,
  roof:/(\broofs?\b|rooftop|solar|canopy|waterproof)/i,
  windows:/(window|storefront|fa[cç]ade|glass|glazing|\bdoors?\b|curtain wall)/i,
  paint:/(fa[cç]ade|finish|interior|renovat|remodel|exterior|partition|ceiling)/i
};
function sentences(t){return (t.match(/[^.!?]+(?:\.\d+[^.!?]*)*[.!?]*(\s|$)/g)||[]).map(x=>x.trim()).filter(x=>x.length>12)}
function evidence(j,k){const re=KEYS[k];return sentences(j.desc.replace(/\s\/\s/g,'. ')).filter(x=>re.test(x)).slice(0,3)}
const TYPICAL=/(usually|likely|typical|common|est\.|often|Low voltage|New drywall|plan for)/;

const paintArea = a => a*3<10000 ? Math.max(100,Math.round(a*3/100)*100) : Math.round(a*3/1000)*1000;  // walls and ceilings, about 3x floor area
function tradeNeeds(j){
  const d=j.desc.toLowerCase(), has=re=>re.test(d), n=fmtN;
  const st=Math.max(1,j.floors||1), foot=j.sqft?Math.round(j.sqft/st):0;
  const early=j.src==='sp', isNew=j.kind.k==='new'||early&&/new|construct|propos/i.test(d), multi=j.units>=4, tall=st>=4&&!j.house;
  const what=j.house?`a ${st}-story house`:j.units>=4?`a ${st}-story, ${j.units}-unit building`:`a ${st}-story building`;
  const size=j.sqft?`${n(j.sqft)} sq ft`:'size not stated';
  const sub=t=>j.subs.find(s=>s[0]===t);
  const subLine=t=>{const s=sub(t);return s?`${s[1]} already holds the ${t.toLowerCase().replace(/ \(hvac\)/,'')} permit${s[3]?', '+s[3]:''}.`:null};
  const out={};
  out.gc=[ early?`Site plan for ${j.sp&&j.sp.use?j.sp.use.toLowerCase()+' ':''}development${j.sp&&j.sp.acres?` on ${j.sp.acres} acres`:''}; the building permit comes after site plan approval.`
      :isNew?`Ground-up build of ${what}${j.sqft?', about '+n(j.sqft)+' sq ft':''}.`:`${j.kind.t} in ${what} (${size} of work area).`,
    j.gc?`${j.gc[0]} holds the building permit (issued ${fdate(j.issued)}).`:'No general contractor is on a building permit yet.',
    tall?'4+ stories usually means an elevator, sprinklers and a fire-rated stair core.':null,
    j.nbp>1?`${j.nbp} building permits on this property (buildings or phases).`:null ];
  out.frame=[ early?'Building type not known until the building permit; low-rise commercial in Austin is often steel or tilt-wall, multifamily often wood frame over a podium.'
      :isNew?(tall?`${j.floors||'Several'} stories: likely wood frame over a concrete podium, or a steel or concrete frame with metal-stud partitions.`:`Low-rise new building: often wood frame, or light-gauge steel for commercial.`)
      :`${j.kind.t}: new partitions, soffits, blocking and backing in ${size} of work area.`,
    j.units>=3?`${j.units} units: repetitive unit and corridor partitions, plus blocking for cabinets and fixtures.`:null ];
  out.concrete=[ early?'Site concrete: curbs, sidewalks, drives and parking, plus foundations once the buildings are permitted.'
      :isNew?(foot?`Slab and foundation under a footprint of roughly ${n(foot)} sq ft (floor area ÷ stories). Austin's expansive clay usually means piers or a post-tensioned slab.`:'Foundation and slab; footprint not stated.'):'Alteration: plan for limited concrete, mostly pads, openings and slab patching.',
    has(/tilt/)?'Tilt-wall construction is mentioned in the description.':null,
    has(/parking|garage|podium/)?'Parking or a podium is mentioned in the description.':null ];
  out.site=[ early?`Site plan scope: clearing, grading, drainage and detention, utilities, paving and parking${j.sp&&j.sp.acres?` on ${j.sp.acres} acres`:''}.`:isNew?'Excavation and site work for the new building, usually under the site plan.':'Little or no site work expected for an interior job.',
    has(/detention|pond|rain garden|water quality/)?'Detention or water-quality ponds are mentioned in the description.':null,
    has(/demoli/)?'Demolition is part of the job.':null ];
  out.hvac=[ subLine('Mechanical (HVAC)'),
    multi?`${j.units} apartments: usually one split system or heat pump per unit, plus corridors and amenity space.`:j.house?'Whole-house heating and cooling.':`Heating and cooling for ${j.sqft?n(j.sqft)+' sq ft of ':''}space. Austin heat means cooling drives the design.`,
    has(/restaurant|kitchen/)?'Kitchen hood and make-up air.':null ];
  out.elec=[ subLine('Electrical'),
    multi?`New service with ${j.units} unit meters plus a house panel.`:j.house?'Residential service, likely 200A or more.':`Service and distribution for ${j.sqft?n(j.sqft)+' sq ft':'the site'}.`,
    has(/\bev\b|charg/)?'EV charging is mentioned in the description.':null,
    has(/solar/)?'Solar is mentioned in the description.':null,
    early?'Site lighting and the service from Austin Energy.':'Low voltage: fire alarm, access control, data.' ];
  out.plumb=[ subLine('Plumbing'),
    multi?`${j.units} kitchens and roughly ${Math.round(j.units*1.3)} bathrooms (est.), plus laundry.`:j.house?'Full house plumbing: kitchen, baths, laundry.':'Restrooms and fixtures for the space.',
    has(/restaurant|kitchen/)?'Restaurant: grease interceptor, gas and kitchen fixtures.':null,
    multi||tall?'A sprinkler system is likely required at this size.':null ];
  out.roof=[ early?'Roof area unknown until the building permit.':isNew?(foot?`Roughly ${n(foot)} sq ft of roof (about the footprint).`:'Roof area not stated.'):(has(/roof/)?'Roof work is mentioned in the description.':'No roof work stated; plan for patching at new penetrations.'),
    j.house||early?null:'Flat membrane roof (TPO) with mechanical curbs is typical for this building type.' ];
  out.windows=[ multi?`Windows for ${j.units} apartments across ${st} floors (often 5 to 8 openings per unit).`:j.house?'Full window and exterior door package.':(has(/window|storefront|fa[cç]ade|glass/)?'Window, storefront or facade work is mentioned in the description.':'Exterior openings not stated.'),
    has(/retail|store|restaurant|commercial|shell/)?'Storefront glazing at street level.':null ];
  out.paint=[ j.sqft?`Roughly ${n(paintArea(j.sqft))} sq ft of walls and ceilings to paint (about 3× the ${n(j.sqft)} sq ft floor area).`:'Interior walls and ceilings; floor area not stated yet.',
    multi?`${j.units} apartment interiors plus corridors, stairwells and amenity space.`:null,
    isNew?'New drywall: prime, two finish coats, and touch-up at turnover.':'Alteration: patch, prep and repaint after demo and new partitions.' ];
  for(const k in out) out[k]=out[k].filter(Boolean);
  return out;
}

function emailOwner(j){
  const T=TS(), first=(j.owner&&j.owner[1]||'').split(' ')[0]||'there';
  const scope=[j.sqft?`${fmtN(j.sqft)} sq ft`:'', j.units?`${j.units} units`:'', j.floors>1?`${j.floors} stories`:''].filter(Boolean).join(', ');
  const ref = j.src==='sp' ? `site plan ${j.sp.num}` : `building permit ${j.id}`;
  return `Subject: ${j.title}: ${tdo()} pricing

Hi ${first},

I saw your ${j.src==='sp'?'site plan':'building permit'} for ${j.title===j.addr?j.addr:j.title+' at '+j.addr} (${ref}${scope?', '+scope:''}).

From the filing, the ${isGC()?'job':tlabel()+' side'} looks like: ${sideOf(j).map(x=>x.replace(/\.$/,'')).join('; ').replace(/^./,c=>c.toLowerCase())}.

We do ${T.need} on projects like this around Austin, including [two local jobs].${j.noSize?'':` By our rough math the ${isGC()?'construction cost':tlabel()+' package'} here is in the ${fmt$(j.tv*0.8)} to ${fmt$(j.tv*1.2)} range.`} We'd be glad to give you early pricing while the ${j.stage<3?'site plan is in review':'job is being bought out'}.

${j.gc?`I see ${j.gc[0]} is on the permit. If they are buying out the trades, I'm happy to send our number to them directly.`:'Can we get on the bid list?'} I'll call [Thursday] in case that's easier.

[Your name]
[Company] · [Phone]`;
}
function emailPro(j){
  const toGC=!!j.gc, who=toGC?j.gc[1]:(j.eng&&j.eng[1]), first=(who||'').split(' ')[0]||'there';
  return `Subject: ${j.title}: ${tdo()} sub

Hi ${first},

${toGC?`I saw ${j.gc[0]} pulled the building permit for ${j.addr} (permit ${j.id}).`:`I saw your site plan ${j.owner?'for '+ownerName(j)+' ':''}at ${j.addr} (case ${j.sp?j.sp.num:j.id}).`} We're a ${isGC()?'[general contractor]':`[${tlabel()}] contractor`} working around Austin.

${toGC?`Are you still taking ${tdo()} numbers on this one? We can turn a price around in [3 days] from the drawings.`:`When the owner is ready to price ${isGC()?'the building':tlabel()}, could you pass along our name, or tell me who is running the bid? We can also give budget pricing now if it helps the design.`}

Thanks,
[Your name]
[Company] · [Phone]`;
}

const $ = s=>document.querySelector(s);
function save(){try{localStorage.setItem('atx-assume',JSON.stringify(A))}catch(e){}}
function tradebar(){
  CC.tradePicker($('#tradebar'), TRADES, A.trades, t=>{A.trades=t;save();refresh();CC.saveTrades(t);});
}
function distbar(){
  $('#borobar').classList.toggle('hide', DISTS.length<2);
  $('#borobar').innerHTML='<span class="lbl">District</span>'+[''].concat(DISTS).map(b=>`<button class="tbtn ${b===A.dist?'on':''}" data-b="${b}" aria-pressed="${b===A.dist}">${b?b.replace('District ','D'):(DISTS.length===10?'All ten':'All')}</button>`).join('');
  document.querySelectorAll('#borobar .tbtn').forEach(b=>b.onclick=()=>{A.dist=b.dataset.b;save();distbar();refresh()});
}
const callJobs = () => jobs.filter(j=>j.c4);
const stageLabel = () => A.stage==='pre'?'still at the site plan stage':A.stage==='permit'?'with a building permit issued':'still open';
function ticker(){
  const stale=daysAgo(PULLED);
  $('#ticker').innerHTML=`Pulled ${fdate(PULLED)}${stale>3?` <b class="warn">(${stale} days ago; the daily update is behind)</b>`:''} · <b>${fmtN(jobs.length)}</b> site plans and permitted projects read ·${PREV?` <b>${callJobs().filter(j=>j.fresh).length}</b> on the list since your last visit (${fdate(PREV)}) ·`:''} <b>${callJobs().length}</b> on the call list (${A.dist||ALLD()}, last ${A.days} days) · $${A.psf}/sq ft where no value is stated · ${TS().n} at ${Math.round(TS().s*100)}% of cost`;
}
const sum=(l,k)=>l.reduce((a,j)=>a+(j[k]||0),0);
function home(){
  const scope=jobs.filter(j=>(!A.dist||j.dist===A.dist)&&j.inWin);
  const c=callJobs();
  $('#h-big').textContent=fmt$(sum(c,'value'));
  const early=c.filter(j=>j.src==='sp');
  $('#h-lede').innerHTML=`<b>${fmtN(scope.length)}</b> site plans were filed or building permits issued in ${esc(A.dist||ALLD())} in the last ${A.days} days. <b>${c.length}</b> are private, local-builder size and ${stageLabel()}. <b>${early.length}</b> of them are site plans with no building permit yet: the owner and engineer are named, and no contractor is on record. The ${c.length-early.length} permitted ones add up to about <b>${fmt$(sum(c,'tv'))}</b> of ${esc(tdo())} work. Site plans carry no dollar figure until the building permit states one.`;
  const s1=scope.filter(j=>j.c1),s2=scope.filter(j=>j.c2),s3=scope.filter(j=>j.c3);
  const steps=[['Read',`Site plans filed and permits issued, last ${A.days} days`,scope],['Cut 1','Private owner, still active',s1],['Cut 2',`A real job: buildings and site work, or 5,000+ sq ft, 5+ homes or ${fmt$(SRC.minCost)}+ value`,s2],['Cut 3','Local-builder size: permits under 250,000 sq ft and $50M (site plans give no size)',s3],['Call list',A.stage==='open'?'Not yet finaled':A.stage==='pre'?'Site plan, no permit yet':'Building permit issued',c]];
  $('#funnel').innerHTML=`<div class="pad" style="padding-bottom:4px"><h3 style="margin:2px 0 8px">From every record to the first call</h3></div>`+
    steps.map((s,i)=>`<div class="step ${i>=4?'hot':''}"><div class="k">${s[0]}</div><div class="n">${fmtN(s[2].length)}</div><div class="t">${s[1]}</div><div class="m">${fmt$(sum(s[2],'value'))} est. value · ${fmt$(sum(s[2],'tv'))} ${esc(tdo())}<div class="bar"><span style="width:${(scope.length?s[2].length/scope.length*100:0).toFixed(1)}%"></span></div></div></div>`).join('');
  const dists={};c.forEach(j=>{dists[j.dist]=(dists[j.dist]||0)+1});
  const topD=Object.entries(dists).sort((a,b)=>b[1]-a[1])[0];
  $('#tiles').innerHTML=[
    ['Site plans',early.length,'call-list projects before any building permit'],
    ['New housing units',fmtN(sum(c,'units')),'homes in call-list building permits'],
    ['With a phone number',c.filter(hasPhone).length,'call-list projects with a number to call'],
    ['Busiest district',topD?topD[1]:0,topD?esc(topD[0])+' projects on the list':'']
  ].map(t=>`<div class="panel tile"><div class="eyebrow">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
  const top=c.slice().sort((a,b)=>b.score-a.score).slice(0,8);
  $('#top5').innerHTML=head(true)+top.map((j,i)=>row(j,i+1)).join('');
  bind('#top5'); drawMap();
}
function head(rank){return `<thead><tr>${rank?'<th>#</th>':''}<th>Date</th><th>Project</th><th>Type and stage</th><th class="num">Sq ft</th><th class="num">Units</th><th class="num">Est. ${esc(tcol())}</th><th class="num">Score</th></tr></thead>`}
function row(j,rank){
  const sub=[j.title!==j.addr?j.addr:'', j.dist, ownerName(j)!=='Owner not stated'?ownerName(j):j.gc?j.gc[0]:''].filter(Boolean).join(' · ');
  return `<tr class="row" data-id="${esc(j.id)}">${rank!==undefined?`<td class="rank">${rank}</td>`:''}<td class="num" style="text-align:left;white-space:nowrap">${fdate(j.date)}<div class="sub">${what(j)}, ${ago(j)}</div></td><td><div class="addr">${esc(j.title)}${newPill(j)}${gcPill(j)}</div><div class="sub">${esc(sub)}</div><div class="sub" style="max-width:52ch;margin-top:2px">${esc(j.desc.length>150?j.desc.slice(0,150).replace(/\s+\S*$/,'')+'…':j.desc)}</div></td><td>${kindPill(j)}<div style="margin-top:4px">${stagePill(j)}</div></td><td class="num">${j.sqft?fmtN(j.sqft):'·'}</td><td class="num">${j.units||'·'}</td><td class="num">${valTxt(j)}</td><td class="num">${j.score||'·'}</td></tr>`;
}
function bind(sel){document.querySelectorAll(sel+' tr.row').forEach(tr=>{tr.tabIndex=0;tr.setAttribute('aria-label','Open '+(tr.querySelector('.addr')||tr).textContent.trim().slice(0,90));tr.onclick=()=>{location.hash='job-'+tr.dataset.id};tr.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tr.onclick()}}})}
function assumeControls(){
  $('#assume1').innerHTML=`<div class="ctl"><label for="a-days">Latest step within</label><select id="a-days">${WINDOWS.map(d=>`<option value="${d}" ${d===A.days?'selected':''}>Last ${d} days</option>`).join('')}</select></div>
  <div class="ctl"><label for="a-stage">Stage</label><select id="a-stage"><option value="open">Any open project</option><option value="pre">Site plan, no permit yet (earliest)</option><option value="permit">Building permit issued (GC named)</option></select></div>
  ${PREV?`<div class="ctl"><label for="a-fresh">Show</label><select id="a-fresh"><option value="">Whole list</option><option value="1">Since last visit only</option></select></div>`:''}
  <div class="ctl"><label for="a-psf">Cost per sq ft (no value stated)</label><input type="range" id="a-psf" min="150" max="800" step="25" value="${A.psf}"><output id="o-psf">$${A.psf}</output></div>
  <button class="btn ghost" id="sheetbtn" style="margin-left:auto">Copy contact sheet (CSV)</button>`;
  $('#a-stage').value=A.stage;
  $('#sheetbtn').onclick=async()=>{const c=callJobs().filter(j=>(!freshOnly||j.fresh)&&CC.listFilter(j)).sort((a,b)=>b.score-a.score);  /* what the list shows: "Since last visit only" and cc.js's bid-window filter */try{await navigator.clipboard.writeText(sheet(c));$('#sheetbtn').textContent='Copied '+c.length+' rows'}catch(e){$('#sheetbtn').textContent='Copy blocked by browser'}};
  $('#a-days').onchange=e=>{A.days=+e.target.value;save();refresh()};
  if($('#a-fresh')){$('#a-fresh').value=freshOnly?'1':'';$('#a-fresh').onchange=e=>{freshOnly=!!e.target.value;callShown=PAGE;callList()};}
  $('#a-stage').onchange=e=>{A.stage=e.target.value;save();refresh()};
  $('#a-psf').oninput=e=>{A.psf=+e.target.value;$('#o-psf').textContent='$'+A.psf;save();refresh()};
}
const PAGE=150;
let callShown=PAGE, allShown=PAGE, freshOnly=false;
function more(id,shown,total){return total>shown?`<div class="pad" style="text-align:center"><button class="btn ghost" id="${id}">Show ${Math.min(PAGE,total-shown)} more (${fmtN(total-shown)} hidden)</button></div>`:''}
function callList(){
  const c=callJobs().filter(j=>!freshOnly||j.fresh).sort((a,b)=>b.score-a.score);
  $('#call-count').textContent=`${c.length} projects · ${fmt$(sum(c,'tv'))} of ${tdo()} work in permitted projects · sorted by score`;
  $('#calltable').innerHTML=head(true)+'<tbody>'+c.slice(0,callShown).map((j,i)=>row(j,i+1)).join('')+'</tbody>';
  $('#callmore').innerHTML=more('callmorebtn',callShown,c.length);
  if($('#callmorebtn')) $('#callmorebtn').onclick=()=>{callShown+=PAGE;callList()};
  bind('#calltable');
}
let sortK='age',sortDir=1;
const sortVal={kind:j=>j.kind.t+j.stage,name:j=>j.title};
function allJobs(){
  const q=$('#f-q').value.toLowerCase(),b=$('#f-b').value,s=$('#f-s').value,st=$('#f-st').value,c=$('#f-c').value;
  let list=jobs.filter(j=>(!b||j.dist===b)&&(!s||j.kind.t===s)&&(st===''||j.stage===+st)&&(!c||j.c4)&&(!q||[j.title,j.addr,j.id,j.sp&&j.sp.num,ownerName(j),engName(j),j.gc&&j.gc[0],j.subs.map(x=>x[1]).join(' '),j.desc].join(' ').toLowerCase().includes(q)));
  const val=sortVal[sortK]||(j=>j[sortK]);
  list.sort((x,y)=>{const a=val(x),bb=val(y);return (a>bb?1:a<bb?-1:0)*sortDir});
  $('#f-count').textContent=fmtN(list.length)+' projects';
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
  const group=(keyFn,roleFn)=>{const g=new Map();c.forEach(j=>{const k=keyFn(j);if(!k)return;const e=g.get(k)||{name:k,role:roleFn(j),jobs:[]};e.jobs.push(j);g.set(k,e)});return [...g.values()].filter(e=>e.jobs.length>1).sort((a,b)=>b.jobs.length-a.jobs.length||sum(b.jobs,'tv')-sum(a.jobs,'tv')).slice(0,40)};
  const table=(rows,label)=>'<thead><tr><th>'+label+'</th><th class="num">Projects on list</th><th class="num">Est. '+esc(tcol())+'</th><th>Projects</th></tr></thead><tbody>'+(rows.map(e=>`<tr><td class="addr">${esc(e.name)}<div class="sub">${esc(e.role)}</div><a class="sub" href="${esc(gsearch(e.name+' Austin TX'))}" target="_blank" rel="noopener">Look up ↗</a></td><td class="num">${e.jobs.length}</td><td class="num">${fmt$(sum(e.jobs,'tv'))}</td><td>${e.jobs.slice(0,12).map(j=>`<a class="chip" href="#job-${esc(j.id)}">${esc(j.title)}</a>`).join('')}${e.jobs.length>12?`<span class="sub"> +${e.jobs.length-12} more</span>`:''}</td></tr>`).join('')||'<tr><td colspan="4" class="sub">Nobody has more than one project on the current call list. Widen the window.</td></tr>')+'</tbody>';
  $('#ownertable').innerHTML=table(group(j=>j.owner&&(j.owner[0]||j.owner[1]),j=>'Owner'+(j.owner[2]?' · '+j.owner[2]:'')),'Owner or developer');
  $('#protable').innerHTML=table(group(j=>j.eng&&j.eng[0],j=>'Site plan applicant'+(j.eng[2]?' · '+j.eng[2]:'')),'Engineering firm');
  $('#gctable').innerHTML=table(group(j=>j.gc&&j.gc[0],j=>'Contractor on permit'+(j.gc[2]?' · '+j.gc[2]:'')),'General contractor');
}
function shareTable(){
  $('#sharetable').innerHTML='<thead><tr><th>Trade</th><th class="num">Share of cost</th><th>What it covers</th></tr></thead><tbody>'+Object.values(TRADES).map(t=>`<tr><td>${t.n}</td><td class="num">${Math.round(t.s*100)}%</td><td>${esc(t.need)}</td></tr>`).join('')+'</tbody>';
  $('#how-pull').textContent=`This page holds ${fmtN(jobs.filter(j=>j.src==='bp').length)} permitted projects with a building permit issued ${fdate(SINCE)} to ${fdate(PULLED)}, and ${fmtN(jobs.filter(j=>j.src==='sp').length)} site plans filed since ${fdate(SP_SINCE)} that have no building permit yet.`;
}
function person(role, p, note){
  if(!p||!(p[0]||p[1])) return null;
  return [role, p[0]||p[1], [p[0]?p[1]:'', note].filter(Boolean).join(' · '), p[2]];
}
function jobView(id){
  const j=byId.get(id);
  if(!j){$('#v-job').innerHTML='<section><h2>Project not found</h2><p><a href="#jobs">Back to all projects</a></p></section>';return}
  const why=j.stage<0?`The ${j.src==='sp'?'site plan':'permit'} is ${j.status.toLowerCase()}.`:j.pub?'Public owner or public work: goes to public bid.':!j.c2?'Under 5,000 sq ft, under 5 homes and under '+fmt$(SRC.minCost)+'.':!j.c3?'Over 250,000 sq ft or $50M: a major-GC job.':!j.inWin?`Latest step ${j.age} days ago, outside the last ${A.days} days.`:j.stage>=4?'Already finaled.':A.dist&&j.dist!==A.dist?'Outside the selected district.':'Filtered out by the stage setting.';
  const sameOwner=j.owner&&(j.owner[0]||j.owner[1])?jobs.filter(x=>x!==j&&x.owner&&ownerName(x)===ownerName(j)).slice(0,10):[];
  const dates=[j.sp&&j.sp.filed, '', j.sp&&j.sp.approved, j.issued, ''];
  const steps=STAGES.map((s,i)=>`<div class="${i<=j.stage?'on':''}">${s}${dates[i]?' · '+fdate(dates[i]):''}</div>`).join('');
  const N=tradeNeeds(j);
  const keys=[...A.trades,...Object.keys(TRADES).filter(k=>!A.trades.includes(k))];
  const team=[person('Owner',j.owner,'from the site plan'), person('Civil engineer / site plan applicant',j.eng,''),
    person('General contractor on permit',j.gc,'building permit issued '+fdate(j.issued)),
    j.app&&j.gc&&j.app[0]!==j.gc[0]?person('Permit applicant',j.app,''):null,
    ...j.subs.map(s=>person(s[0]+' contractor',[s[1],s[2],s[3]],'holds the '+s[0].toLowerCase().replace(/ \(hvac\)/,'')+' permit'))].filter(Boolean);
  const taken=takenBy(j);
  $('#v-job').innerHTML=`<section>
    <div class="crumb"><a href="#call-list">Call list</a> / ${esc(j.dist)} / ${esc(j.id)}</div>
    <div class="job-hero"><div><h2>${esc(j.title)}</h2><div class="sub" style="margin:-4px 0 8px">${j.title!==j.addr?esc(j.addr)+' · ':''}${esc(j.dist)} · ${esc(j.zip)} · <b style="color:var(--ink)">${what(j).replace(/^./,c=>c.toUpperCase())} ${fdate(j.date)}</b> (${ago(j)})${newPill(j)}</div><div>${kindPill(j)} ${stagePill(j)} ${j.c4?`<span class="chip">Call list · score ${j.score}</span>`:`<span class="chip">Not on the call list. ${esc(why)}</span>`}</div></div>
    <div style="text-align:right"><div class="eyebrow">Est. ${esc(tcol())}</div><div class="big">${j.noSize?'Not yet':fmt$(j.tv)}</div><div class="sub">${j.noSize?'Site plans state no size; the building permit will':j.fromCost?`of ${fmt$(j.value)} valuation stated on the permit`:`of ${fmt$(j.value)} at $${j.psf}/sq ft for a ${psfTier(j)[1]} (no value stated)`}</div></div></div>
  </section>
  ${taken.length?`<div class="panel pad" style="margin-bottom:20px;border-color:var(--bad)"><h3 style="margin:0 0 4px">Your trade's permit is already pulled</h3><p class="note" style="margin:0">${taken.map(s=>`${esc(s[1])} holds the ${esc(s[0].toLowerCase())} permit${s[3]?', '+esc(s[3]):''}.`).join(' ')} That contractor is likely on the job; this one is better for supplying them or the next phase.</p></div>`:''}
  <div class="panel pad" style="margin-bottom:20px">
    <h3>Where it stands</h3>
    <div class="steps">${steps}</div>
    <p class="note" style="margin:0">${j.src==='bp'?`Building permit status: <b style="color:var(--ink)">${esc(j.status)}</b>.`:''} ${j.sp?`Site plan ${esc(j.sp.num)}: <b style="color:var(--ink)">${esc(j.sp.status)}</b>${j.sp.statusDate?' as of '+fdate(j.sp.statusDate):''}${j.sp.manager?', case manager '+esc(j.sp.manager):''}.`:''} ${j.gc?`${esc(j.gc[0])} holds the building permit.`:'No contractor is on a building permit yet.'}</p>
  </div>
  <div class="grid2">
    <div class="panel pad">
      <h3>What the records say</h3>
      <dl class="facts">
        ${j.sp?`<dt>Site plan</dt><dd>${esc(j.sp.num)} · ${esc(j.sp.type)}<div class="sub">Filed ${fdate(j.sp.filed)}${j.sp.approved?', approved '+fdate(j.sp.approved):''}</div></dd>`:''}
        ${j.src==='bp'?`<dt>Building permit</dt><dd>${esc(j.id)}${j.nbp>1?` <span class="sub">and ${j.nbp-1} more on this property</span>`:''}<div class="sub">Applied ${fdate(j.applied)}, issued ${fdate(j.issued)}</div></dd>`:''}
        <dt>Use</dt><dd>${esc(j.use||'Not stated')}${j.sp&&j.sp.zoning?` <span class="sub">zoned ${esc(j.sp.zoning)}</span>`:''}</dd>
        <dt>Description (as filed)</dt><dd>${esc(j.desc||'None')}</dd>
        <dt>Floor area</dt><dd>${j.sqft?fmtN(j.sqft)+' sq ft':'Not stated yet'}</dd>
        <dt>Valuation</dt><dd>${j.cost?'$'+fmtN(j.cost):j.src==='sp'?'Not stated on site plans':'Not stated'}</dd>
        <dt>Stories</dt><dd>${j.floors||'Not stated'}</dd>
        <dt>Housing units</dt><dd>${j.units||'None stated'}${j.sp&&j.sp.smart?' <span class="sub">S.M.A.R.T. Housing (includes affordable units)</span>':''}</dd>
        ${j.sp&&j.sp.acres?`<dt>Site area</dt><dd>${j.sp.acres} acres</dd>`:''}
        <dt>Property id</dt><dd>${esc(j.tcad||'Not stated')} <span class="sub">Travis Central Appraisal District</span></dd>
      </dl>
    </div>
    <div style="display:grid;gap:20px">
      <div class="panel pad"><h3>Every trade on this job</h3>${j.noSize?'<p class="note">No dollar figures until the building permit states a size or value.</p>':`<table class="mini"><tbody>${Object.entries(TRADES).map(([k,t])=>`<tr${A.trades.includes(k)?' style="color:var(--accent)"':''}><td>${t.n}</td><td class="num">${fmt$(tradeValue(j,k))}</td></tr>`).join('')}</tbody></table><p class="note">Rule-of-thumb shares of ${j.fromCost?'the valuation stated on the permit, which is often low':'an estimate from floor area'}.</p>`}</div>
      ${sameOwner.length?`<div class="panel pad"><h3>Same owner, other projects</h3>${sameOwner.map(s=>`<a class="chip" href="#job-${esc(s.id)}">${esc(s.title)}</a>`).join('')}<p class="note">One relationship, several jobs.</p></div>`:''}
    </div>
  </div>
  <section style="padding-bottom:0"><div class="panel pad" style="border-color:var(--accent)">
    <h3>Who's on the project</h3>
    <div class="cards">${team.length?team.map(p=>`<a class="card" href="${esc(gsearch(p[1]+' Austin TX'))}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit"><span>${esc(p[0])}</span><b>${esc(p[1])} ↗</b>${p[2]?`<span>${esc(p[2])}</span>`:''}${p[3]?`<span style="display:block;margin-top:6px;color:var(--ink);font-family:var(--mono);font-size:var(--t-s)">${esc(p[3])}</span>`:''}</a>`).join(''):'<p class="note">No names on the records yet.</p>'}</div>
    <p class="note">Names and phone numbers are as the city publishes them with the site plan and permits. Tap a name to look up the firm.</p>
  </div></section>
  <section style="padding-bottom:0"><div class="panel pad">
    <h3>What they need from each trade</h3>
    <p class="note" style="margin-top:-4px">Each card quotes the records where they mention the trade, then what the numbers mean. Your trade is first.</p>
    <div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr))">${keys.map(k=>{const E=evidence(j,k);return `<div class="card" style="${A.trades.includes(k)?'border-color:var(--accent)':''}"><b style="display:flex;justify-content:space-between;gap:8px"><span${A.trades.includes(k)?' style="color:var(--accent)"':''}>${TRADES[k].n}</span><span class="sub" style="font-family:var(--mono)">${j.noSize?'':'~'+fmt$(tradeValue(j,k))}</span></b>${E.length?`<div style="margin:8px 0 6px;font-size:var(--t-s)"><div class="eyebrow" style="margin-bottom:4px">The records say</div>${E.map(e=>`<div style="border-left:2px solid var(--accent);padding:2px 0 2px 8px;margin-bottom:6px;color:var(--ink)">&ldquo;${esc(e)}&rdquo;</div>`).join('')}</div>`:`<div class="sub" style="margin:8px 0 6px;font-size:var(--t-s)">The description doesn't mention this trade directly.</div>`}<div class="eyebrow" style="margin:8px 0 2px">What that means for you</div><ul style="margin:4px 0 0;padding-left:18px;font-size:var(--t-s);color:var(--mute)">${N[k].map(x=>`<li style="margin-bottom:4px">${esc(x)}${TYPICAL.test(x)?' <span class="chip" style="font-size:var(--t-s)">typical, not stated</span>':''}</li>`).join('')}</ul></div>`}).join('')}</div>
  </div></section>
  <section>
    <div class="panel pad">
      <h3>Open the records</h3>
      <div class="cards">${linksOf(j).filter(l=>/^https:\/\//i.test(l.u)).map(l=>`<a class="card" href="${esc(l.u)}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit;${l.hot?'border-color:var(--accent)':''}"><b>${esc(l.t)} ↗</b><span>${esc(l.s)}</span></a>`).join('')}</div>
    </div>
  </section>
  <section style="padding-top:0">
    <div class="panel pad">
      <div class="row-actions" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Touch 1 · the owner${j.owner&&j.owner[2]?' <span class="sub" style="font-family:var(--mono)">'+esc(j.owner[2])+'</span>':''}</h3><button class="btn" id="copy1">Copy email</button></div>
      <div class="email">${esc(emailOwner(j))}</div>
      <p class="note">Fill in the bracketed parts first.${j.noSize?'':' The range is your trade\'s rough share of the job; adjust it once you\'ve seen the plans.'}${j.owner?'':' The records name no owner for this project; look the property up first.'}</p>
    </div>
  </section>
  <section style="padding-top:0">
    <div class="panel pad">
      <div class="row-actions" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Touch 2 · ${j.gc?'the general contractor':'the civil engineer'}${(j.gc||j.eng)&&(j.gc||j.eng)[2]?' <span class="sub" style="font-family:var(--mono)">'+esc((j.gc||j.eng)[2])+'</span>':''}</h3><button class="btn" id="copy2">Copy email</button></div>
      <div class="email">${esc(emailPro(j))}</div>
    </div>
  </section>`;
  const cp=(sel,fn)=>{$(sel).onclick=async()=>{try{await navigator.clipboard.writeText(fn(j));$(sel).textContent='Copied'}catch(e){$(sel).textContent='Select and copy the text'}}};
  cp('#copy1',emailOwner); cp('#copy2',emailPro);
  window.scrollTo(0,0);
}

// The outline map (src/ccmap.js): projects in the window that pass the size cuts, sized by the estimate for the selected trades.
let MAP=null, MAPDIST=null;
function drawMap(){
  const box=$('#map'); if(!box||box.offsetParent===null||!window.CCMap) return;
  if(!MAP) MAP=new CCMap(box,{shapes:window.CC_SHAPES||{}, mine:D.areas, hint:$('#map-hint'), unit:'district', onOpen:id=>{location.hash='job-'+id}});
  MAP.setItems(jobs.filter(j=>j.lat&&j.lng&&j.inWin&&j.c3&&(!A.dist||j.dist===A.dist)).map(j=>({id:j.id, lat:j.lat, lng:j.lng, v:j.noSize?2e6*TS().s:j.tv, hot:!!j.c4,
    title:j.title, sub:`${j.dist} · ${j.kind.t} · ${what(j)} ${ago(j)}`,
    val:`${j.noSize?'No size yet':fmt$(j.tv)+' est. '+tcol()}${j.c4?'':' · not on your call list'}`})));
  if(A.dist!==MAPDIST){ MAPDIST=A.dist; A.dist ? MAP.fitArea(A.dist) : MAP.fitMine(); }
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
  DISTS.forEach(b=>$('#f-b').insertAdjacentHTML('beforeend',`<option>${esc(b)}</option>`));
  [...new Set(Object.values(KINDS).map(k=>k.t))].forEach(t=>$('#f-s').insertAdjacentHTML('beforeend',`<option>${esc(t)}</option>`));
  STAGES.forEach((s,i)=>$('#f-st').insertAdjacentHTML('beforeend',`<option value="${i}">${esc(s)}</option>`));
  ['#f-q','#f-b','#f-s','#f-st','#f-c'].forEach(s=>$(s).addEventListener('input',()=>{allShown=PAGE;allJobs()}));
  tradebar();distbar();assumeControls();
  window.addEventListener('resize',()=>{if(!$('#v-home').classList.contains('hide'))drawMap()});
  window.addEventListener('hashchange',route);
  refresh();
}
init();
