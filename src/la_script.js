const SRC = __LA__;
const PULLED = SRC.pulled, SINCE = SRC.since;
const NOW = new Date(), TODAY = Date.UTC(NOW.getFullYear(), NOW.getMonth(), NOW.getDate());
const gsearch = q => "https://www.google.com/search?q="+encodeURIComponent(q);
const TRADES = {
  gc:{n:'General contractor',s:1,need:'general contracting'},  // s:1 = the full construction cost
  frame:{n:'Framing & carpentry',s:.09,need:'framing, rough carpentry, sheathing and blocking'},
  concrete:{n:'Concrete',s:.08,need:'caissons, foundations, podium decks and site concrete'},
  site:{n:'Site work',s:.07,need:'demolition, grading, shoring and utilities'},
  hvac:{n:'HVAC',s:.10,need:'heating, ventilation and cooling'},
  elec:{n:'Electrical',s:.09,need:'service, distribution, lighting and low voltage'},
  plumb:{n:'Plumbing',s:.07,need:'domestic water, sanitary, gas, sprinklers and fixtures'},
  roof:{n:'Roofing',s:.03,need:'roofing, flashing and waterproofing'},
  windows:{n:'Windows & doors',s:.05,need:'windows, storefront and exterior doors'},
  paint:{n:'Painting',s:.03,need:'interior and exterior painting, coatings and wall finishes'}
};
const tname = k => { const n=TRADES[k].n; return /^(GC|HVAC)/.test(n)?n:n.toLowerCase(); };
const tlabel = () => { const n=A.trades.map(tname); return n.length<3 ? n.join(' and ') : n.slice(0,-1).join(', ')+' and '+n[n.length-1]; };
const TS = () => A.trades.length===1 ? TRADES[A.trades[0]] : {n:A.trades.map(k=>TRADES[k].n).join(' + '), s:A.trades.includes('gc')?1:A.trades.reduce((a,k)=>a+TRADES[k].s,0), need:A.trades.includes('gc')?TRADES.gc.need:A.trades.map(k=>TRADES[k].need).join('; ')};
const isGC = () => A.trades.includes('gc');
const tdo = () => isGC() ? 'construction' : tlabel();
const tcol = () => isGC() ? 'construction value' : tlabel();
// The scope lines for the email: what the job needs, not who is already on the permit.
const sideOf = j => { const N=tradeNeeds(j); return A.trades.flatMap(k=>N[k].filter(x=>!/Plans are still|Permit issued:|wildfire rebuild:|Type [IV]|^Debris/.test(x)).slice(0,A.trades.length>1?1:2)); };

// The council districts this user picked, in number order.
const AREAS = [...Array(15)].map((_,i)=>'District '+(i+1)).filter(a=>D.areas.includes(a));
const ALLA = () => AREAS.length===15 ? 'Los Angeles' : AREAS.length===1 ? AREAS[0] : AREAS.length<=3 ? AREAS.slice(0,-1).join(', ')+' and '+AREAS[AREAS.length-1] : `your ${AREAS.length} council districts`;
const WINDOWS = [7,14,30,60,90,180];
const A = {trades:['concrete'], days:30, area:'', stage:'open', res:'all', fire:'all'};
try{const s=JSON.parse(localStorage.getItem('la-assume')||'null'); if(s){ if(Array.isArray(s.trades)){const t=s.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t} if(WINDOWS.includes(s.days))A.days=s.days; if(AREAS.includes(s.area))A.area=s.area; if(['open','pre','permit'].includes(s.stage))A.stage=s.stage; if(['all','com','res'].includes(s.res))A.res=s.res; if(['all','only','no'].includes(s.fire))A.fire=s.fire;}}catch(e){}
if(D.trades&&D.trades.length){const t=D.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t;}  // the account's trades win over this browser's
let PREV='';
try{const today=new Date(TODAY).toISOString().slice(0,10), v=JSON.parse(localStorage.getItem('la-visit')||'null')||{}; PREV=v.last===today?(v.prev||''):(v.last||''); localStorage.setItem('la-visit',JSON.stringify({last:today,prev:PREV}));}catch(e){}
// Public work goes to public bid. LADBS doesn't publish the owner, so this reads the description.
const PUBLIC = /\b(LAUSD|Unified School District|City of Los Angeles|County of Los Angeles|LA County|LADWP|Department of Water and Power|Port of Los Angeles|LAWA|Los Angeles World Airports|LA Metro|Metropolitan Transportation Authority|HACLA|Housing Authority|Bureau of Engineering|Recreation and Parks|State of California|\bUCLA\b|\bCSUN\b|Cal State)\b/i;
const fmt$ = v => v>=1e9? '$'+(v/1e9).toFixed(2)+'B' : v>=1e6? '$'+(v/1e6).toFixed(1)+'M' : v>=1e3? '$'+Math.round(v/1e3)+'K' : '$'+Math.round(v);
const fmtN = v => Math.round(v).toLocaleString('en-US');
const esc = s => String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const fdate = iso => { if(!iso) return ''; const [y,m,d]=iso.split('-').map(Number); return d+' '+MON[m-1]+' '+y; };
const daysAgo = iso => { if(!iso) return 9999; const [y,m,d]=iso.split('-').map(Number); return Math.max(0,Math.round((TODAY-Date.UTC(y,m-1,d))/864e5)); };
// Descriptions written in capitals are shown in sentence case; mixed-case ones are left alone.
const sentence = s => s && s===s.toUpperCase() ? s.toLowerCase().replace(/(^|[.!?/]\s+)([a-z])/g,(m,a,b)=>a+b.toUpperCase()).replace(/\b(hvac|mep|ada|llc|inc|ii|iii)\b/g,w=>w.toUpperCase()) : s;
const STAGES = ['Submitted','Plan check','Ready to issue','Permit issued','Complete'];
function stageOf(j){
  const s=j.status;
  if(/expired|withdrawn|cancel|void|revoked|denied/i.test(s)) return -1;
  if(j.cofo||/final|cofo|complete/i.test(s)) return 4;
  if(j.issued||/^issued/i.test(s)) return 3;
  if(/ready to issue|pc approved/i.test(s)) return 2;
  if(/^submitted$/i.test(s)) return 0;
  return 1;
}
// Kind from the permit type and sub-type ("Bldg-New" + "Apartment").
function kindOf(j){
  const t=j.type.replace('Bldg-',''), house=/Family/.test(j.sub);
  if(t==='New') return house?{k:'new',t:'New house',w:20}:j.sub==='Apartment'?{k:'new',t:'New apartment building',w:25}:{k:'new',t:'New commercial building',w:25};
  if(t==='Addition') return {k:'reno',t:'Addition',w:15};
  return {k:'amend',t:'Alteration',w:10};
}

const jobs = SRC.rows.map(r=>{
  const j = Object.assign({}, r);
  j.kind = kindOf(j); j.stage = stageOf(j);
  j.cls = /Family/.test(j.sub) ? 'Residential' : 'Commercial';
  j.house = j.cls==='Residential' && j.units<=3;
  j.newUnits = j.units;
  j.pub = PUBLIC.test(j.desc);
  j.descS = sentence(j.desc.replace(/\*+/g,' ').replace(/\s+/g,' ').trim());
  return j;
});
const byId = new Map(jobs.map(j=>[j.id,j]));
// cc.js adds lead tracking, bid timing and company profiles (#pro-NAME) using these: every job, the stages, the trades
// picked, who is named on a job ([role, name, phone]), and this page's own row and table code.
CC.app = {byId, STAGES, trades: () => A.trades, people: j => [], row: j => row(j), bind, allJobs: () => allJobs()};

function tradeValue(j,k){ return j.value*TRADES[k].s; }
function compute(){
  jobs.forEach(j=>{
    j.age = daysAgo(j.date);
    j.fresh = (!!PREV && j.date>=PREV) || CC.isFresh(j.id);  // by date, or (cc.js) not on the page at the last visit
    j.value = j.cost;
    j.tv = isGC() ? tradeValue(j,'gc') : A.trades.reduce((a,k)=>a+tradeValue(j,k),0);
    j.c1 = !j.pub && j.stage>=0;
    j.c2 = j.c1 && (j.cost>=SRC.minCost || j.newUnits>=5);
    j.c3 = j.c2 && j.cost<=50e6;
    j.inWin = j.age<A.days;  // "last 7 days" is today and the 6 before it
    j.c4 = j.c3 && j.inWin && j.stage<4 && (!A.area||j.dist===A.area) && (A.stage==='open' || (A.stage==='pre'?j.stage<3:j.stage===3)) && (A.res==='all' || (A.res==='res')===(j.cls==='Residential')) && (A.fire==='all' || (A.fire==='only')===j.fire);
    j.score = j.c4 ? Math.round(Math.max(0,35-j.age/A.days*35) + Math.min(35,Math.max(0,(Math.log10(Math.max(j.value,1e5))-5.5)*14)) + j.kind.w + (j.newUnits>0?5:0)) : 0;
  });
}
function ago(j){return j.age===0?'today':j.age===1?'yesterday':j.age+' days ago'}
function newPill(j){return j.age<=14?'<span class="pill p-go" style="margin-left:6px">NEW</span>':''}
function kindPill(j){return `<span class="pill p-${j.kind.k==='new'?'go':j.kind.k==='reno'?'rev':'wait'}">${esc(j.kind.t)}</span>`}
function stagePill(j){return j.stage<0?`<span class="pill p-obj">${esc(j.status)}</span>`:`<span class="pill p-${j.stage>=3?'rev':'wait'}">${STAGES[j.stage]}</span>`}
function gcPill(j){return (j.fresh?'<span class="pill p-go" style="margin-left:6px">SINCE LAST VISIT</span>':'')+(j.fire?'<span class="pill p-rev" style="margin-left:6px">WILDFIRE REBUILD</span>':'')}
const PCIS = j => { const p=j.id.split('-'); return p.length===3 ? `https://www.ladbsservices2.lacity.org/OnlineServices/PermitReport/PcisPermitDetail?id1=${encodeURIComponent(p[0])}&id2=${encodeURIComponent(p[1])}&id3=${encodeURIComponent(p[2])}` : 'https://www.ladbsservices2.lacity.org/OnlineServices/'; };
const ASSESSOR = j => /^\d{10}$/.test(j.apn) ? 'https://portal.assessor.lacounty.gov/parceldetail/'+j.apn : '';
function linksOf(j){
  const L=[{t:'LADBS permit report',s:`Permit ${j.id}: plan check status, contacts on file, and inspections`,u:PCIS(j),hot:1}];
  if(ASSESSOR(j)) L.push({t:'LA County Assessor',s:`Parcel ${j.apn}: the owner of record, lot and building`,u:ASSESSOR(j)});
  L.push({t:'ZIMAS (zoning)',s:`Zoning ${j.zone||''}, planning cases and other permits for this address`,u:'https://zimas.lacity.org/'});
  L.push({t:'Look up the project',s:'Search the address for the developer, architect or news',u:gsearch('"'+j.addr+'" Los Angeles '+(j.kind.k==='new'?'development':'project'))});
  return L;
}
const cell = v => '"'+(typeof v==='string'&&/^[=+\-@\t\r]/.test(v)?"'"+v:String(v==null?'':v)).replace(/"/g,'""')+'"';  // a leading = + - @ would run as a spreadsheet formula
function sheetRow(j){return [j.date,j.stage<0?j.status:STAGES[j.stage],j.status,j.id,j.addr,j.dist,j.plan,j.kind.t,j.fire?'yes':'',j.sqft||'',j.units||'',j.stories||'',j.height||'',Math.round(j.value),j.apn,j.descS,PCIS(j)].map(cell).join(',')}
function sheet(list){return ['Submitted,Stage,LADBS status,Permit,Address,District,Community plan area,Type,Wildfire rebuild,Sq ft,Units,Stories,Height (ft),Valuation,APN,Description,LADBS record'].concat(list.map(sheetRow)).join('\n')}

const KEYS={
  gc:/(\bstor(y|ies)\b|\bunits?\b|\bdu\b|construct|build|erect|addition|renovat|remodel|demoli|interior alteration|build.?out|convert)/i,
  frame:/(fram|wood|timber|carpent|\bstuds?\b|partition|sheath|joist|rafter|type v|\bstor(y|ies)\b)/i,
  concrete:/(foundation|caisson|slab|concrete|garage|basement|retaining|underpin|footing|podium|masonry)/i,
  site:/(excavat|demoli|wreck|underpin|caisson|site|sewer|utilit|drain|grad(e|ing)|parking)/i,
  hvac:/(hvac|heat|cool|mechanical|ventilat|\bac\b|air condition|duct|exhaust|rtu|vrf|boiler)/i,
  elec:/(electric|solar|\bev\b|lighting|generator|battery|elevator|fire alarm|service)/i,
  plumb:/(plumb|bath|kitchen|laundry|sprinkler|\bwater\b|sewer|\bgas\b|fixture|restaurant)/i,
  roof:/(\broofs?\b|rooftop|solar|deck|parapet|waterproof)/i,
  windows:/(window|storefront|fa[cç]ade|glass|glazing|\bdoors?\b|curtain wall)/i,
  paint:/(fa[cç]ade|finish|interior|renovat|remodel|exterior|partition|ceiling|drywall)/i
};
function sentences(t){return (t.replace(/\s\/\s/g,'. ').match(/[^.!?]+(?:\.\d+[^.!?]*)*[.!?]*(\s|$)/g)||[]).map(x=>x.trim()).filter(x=>x.length>12)}
function evidence(j,k){const re=KEYS[k];return sentences(j.descS).filter(x=>re.test(x)).slice(0,3)}
const TYPICAL=/(usually|likely|typical|common|est\.|often|Low voltage|New drywall|plan for)/;

const paintArea = a => a*3<10000 ? Math.max(100,Math.round(a*3/100)*100) : Math.round(a*3/1000)*1000;  // walls and ceilings, about 3x floor area
function tradeNeeds(j){
  const d=j.desc.toLowerCase(), has=re=>re.test(d), n=fmtN;
  const st=Math.max(1,j.stories||1), isNew=j.kind.k==='new', multi=j.units>=4, tall=st>=4, house=j.house;
  const foot=j.sqft?Math.round(j.sqft/st):0;
  const what=house?`a ${st}-story house`:j.units>=4?`a ${st}-story, ${j.units}-unit building`:j.stories?`a ${st}-story ${j.use.toLowerCase()||'building'}`:(j.use?j.use.toLowerCase():'the building');
  const size=j.sqft?`${n(j.sqft)} sq ft`:'size not stated';
  const on=()=>null;
  const out={};
  out.gc=[ isNew?`New construction of ${what}${j.sqft?', about '+size:''}.`:`${j.kind.t}: ${what} (${size}).`,
    j.stage<3?'Plans are still in plan check: LADBS doesn\'t name the builder, so find the owner through the assessor link.':'Permit issued: the builder is buying out the trades now.',
    j.fire?'A 2025 wildfire rebuild: owners are rebuilding on the same lot, often with insurance money and on a deadline.':null,
    j.constr?`${j.constr}${j.height?', '+j.height+' ft tall':''}.`:null,
    tall&&!house?'4+ stories usually means an elevator, sprinklers and a fire-rated stair core.':null ];
  out.frame=[ isNew?(house||has(/wood|type v/)?'Wood frame: walls, floors, roof trusses and sheathing.':tall?'Likely a concrete or steel frame, or wood over a podium: metal-stud partitions, blocking and backing.':'Low-rise new building: often wood frame, or light-gauge steel for commercial.')
      :`${j.kind.t}: new partitions, soffits, blocking and backing${j.sqft?' in '+size+' of work area':''}.`,
    j.units>=3?`${j.units} units: repetitive unit and corridor partitions, plus blocking for cabinets and fixtures.`:null ];
  out.concrete=[ isNew?(foot?`Foundation under a footprint of roughly ${n(foot)} sq ft (floor area ÷ stories).`:'Foundation and slab; footprint not stated.'):'Plan for limited concrete, mostly pads, openings and slab patching.',
    has(/caisson|grade beam|hillside/)?'Caissons, grade beams or a hillside foundation are mentioned.':null,
    has(/garage|parking|podium|basement/)?'A garage, podium or basement is mentioned.':null ];
  out.site=[ j.fire?'Debris removal is done; expect grading, retaining walls and new utility connections on a burned lot.':isNew?'Demolition, grading and utilities; hillside lots often need retaining walls and caissons.':'Little or no site work expected.',
    has(/demoli/)?'Demolition is part of the job.':null ];
  out.hvac=[ on('Mechanical (HVAC)'),
    multi?`${j.units} units: usually a split system or heat pump per unit.`:house?'Whole-house heating and cooling.':`Heating and cooling for ${j.sqft?n(j.sqft)+' sq ft of ':''}space.`,
    has(/restaurant|kitchen|hood/)?'Kitchen hood and make-up air.':null ];
  out.elec=[ on('Electrical'),
    multi?`New service with ${j.units} unit meters plus a house panel.`:house?'Residential service, likely 200A or more.':`Service and distribution for ${j.sqft?n(j.sqft)+' sq ft':'the space'}.`,
    has(/solar|\bev\b|charg|battery/)?'Solar, EV charging or batteries are mentioned.':null ];
  out.plumb=[ on('Plumbing'),
    multi?`${j.units} kitchens and roughly ${Math.round(j.units*1.3)} bathrooms (est.), plus laundry.`:house?(()=>{const b=d.match(/(\d+(?:\.\d)?)\s*(?:full\s*)?bath/);return 'Full house plumbing'+(b?`: ${b[1]} baths`:'')+', kitchen and laundry.'})():'Restrooms and fixtures for the space.',
    multi||tall||has(/sprinkler|nfpa/)?'Fire sprinklers are required (the description names the NFPA standard where it says).':null ];
  out.roof=[ isNew?(foot?`Roughly ${n(foot)} sq ft of roof (about the footprint).`:'Roof area not stated.'):(has(/roof/)?'Roof work is mentioned in the description.':'No roof work stated.'),
    j.fire?'Fire zones require Class A roofing.':null ];
  out.windows=[ multi?`Windows for ${j.units} units${j.stories?' across '+st+' floors':''}.`:house?'Full window and exterior door package.':(has(/window|storefront|fa[cç]ade|glass/)?'Window, storefront or facade work is mentioned.':'Exterior openings not stated.'),
    has(/storefront|retail|restaurant/)?'Storefront glazing at street level.':null ];
  out.paint=[ j.sqft?`Roughly ${n(paintArea(j.sqft))} sq ft of walls and ceilings to paint (about 3× the floor area).`:'Interior walls and ceilings; floor area not stated.',
    isNew?'New drywall: prime, two finish coats, and touch-up at turnover.':'Patch, prep and repaint after demo and new partitions.' ];
  for(const k in out) out[k]=out[k].filter(Boolean);
  return out;
}

function emailOwner(j){
  const scope=[j.sqft?`${fmtN(j.sqft)} sq ft`:'', j.units>1?`${j.units} units`:'', j.stories>1?`${j.stories} stories`:''].filter(Boolean).join(', ');
  return `Subject: ${j.addr}: ${tdo()} pricing

Hi [owner's name],

I saw the ${j.kind.t.toLowerCase()} permit${j.stage<3?' application':''} for ${j.addr} (LADBS ${j.id}${scope?', '+scope:''}).${j.fire?' I\'m sorry about the fire, and glad to see you rebuilding.':''}

From the permit, the ${isGC()?'job':tlabel()+' side'} looks like: ${sideOf(j).map(x=>x.replace(/\.$/,'')).join('; ').replace(/^./,c=>c.toLowerCase())}.

We do ${TS().need} on projects like this around Los Angeles, including [two local jobs]. By our rough math the ${isGC()?'construction cost':tlabel()+' package'} here is in the ${fmt$(j.tv*0.8)} to ${fmt$(j.tv*1.2)} range. We'd be glad to give you pricing ${j.stage<3?'while the plans are in plan check':'as you buy out the job'}.

Can we get on the bid list? I'll call [Thursday] in case that's easier.

[Your name]
[Company] · [Phone]`;
}

const $ = s=>document.querySelector(s);
function save(){try{localStorage.setItem('la-assume',JSON.stringify(A))}catch(e){}}
function tradebar(){
  CC.tradePicker($('#tradebar'), TRADES, A.trades, t=>{A.trades=t;save();refresh();CC.saveTrades(t);});
}
// A few areas get buttons; many get a dropdown.
function areabar(){
  const bar=$('#borobar');
  bar.classList.toggle('hide', AREAS.length<2);
  if(AREAS.length<=6){
    bar.innerHTML='<span class="lbl">Area</span>'+[''].concat(AREAS).map(b=>`<button class="tbtn ${b===A.area?'on':''}" data-b="${esc(b)}" aria-pressed="${b===A.area}">${esc(b||'All')}</button>`).join('');
    bar.querySelectorAll('.tbtn').forEach(b=>b.onclick=()=>{A.area=b.dataset.b;save();areabar();refresh()});
  } else {
    bar.innerHTML=`<label class="lbl" for="area-sel">Area</label><span class="ctl" style="--r:20px;--gap:8px"><select id="area-sel">${[''].concat(AREAS).map(a=>`<option value="${esc(a)}" ${a===A.area?'selected':''}>${esc(a||`All ${AREAS.length} council districts`)}</option>`).join('')}</select></span>`;
    $('#area-sel').onchange=e=>{A.area=e.target.value;save();refresh()};
  }
}
const callJobs = () => jobs.filter(j=>j.c4);
const stageLabel = () => A.stage==='pre'?'still in plan check':A.stage==='permit'?'with a permit issued':'not yet complete';
function ticker(){
  const stale=daysAgo(PULLED);
  $('#ticker').innerHTML=`Pulled ${fdate(PULLED)}${stale>3?` <b class="warn">(${stale} days ago; the daily update is behind)</b>`:''} · <b>${fmtN(jobs.length)}</b> LADBS submissions read ·${PREV?` <b>${callJobs().filter(j=>j.fresh).length}</b> on the list since your last visit (${fdate(PREV)}) ·`:''} <b>${callJobs().length}</b> on the call list (${esc(A.area||ALLA())}, last ${A.days} days) · ${TS().n} at ${Math.round(TS().s*100)}% of cost`;
}
const sum=(l,k)=>l.reduce((a,j)=>a+(j[k]||0),0);
function home(){
  const scope=jobs.filter(j=>(!A.area||j.dist===A.area)&&j.inWin);
  const c=callJobs();
  $('#h-big').textContent=fmt$(sum(c,'value'));
  const early=c.filter(j=>j.stage<3);
  $('#h-lede').innerHTML=`<b>${fmtN(scope.length)}</b> building permits of ${fmt$(SRC.minCost)} or more were submitted to LADBS in ${esc(A.area||ALLA())} in the last ${A.days} days. <b>${c.length}</b> are private, local-builder size and ${stageLabel()}. That's about <b>${fmt$(sum(c,'tv'))}</b> of ${esc(tdo())} work, and <b>${early.length}</b> of them are still in plan check.`;
  const s1=scope.filter(j=>j.c1),s2=scope.filter(j=>j.c2),s3=scope.filter(j=>j.c3);
  const steps=[['Submitted',`LADBS submissions, last ${A.days} days`,scope],['Cut 1','Private work, still active',s1],['Cut 2',`A real job: ${fmt$(SRC.minCost)}+ valuation or 5+ new homes`,s2],['Cut 3','Local-builder size: under $50M',s3],['Call list',A.stage==='open'?'Not yet complete':A.stage==='pre'?'Still in plan check':'Permit issued',c]];
  $('#funnel').innerHTML=`<div class="pad" style="padding-bottom:4px"><h3 style="margin:2px 0 8px">From every permit to the first call</h3></div>`+
    steps.map((s,i)=>`<div class="step ${i>=4?'hot':''}"><div class="k">${s[0]}</div><div class="n">${fmtN(s[2].length)}</div><div class="t">${s[1]}</div><div class="m">${fmt$(sum(s[2],'value'))} est. value · ${fmt$(sum(s[2],'tv'))} ${esc(tdo())}<div class="bar"><span style="width:${(scope.length?s[2].length/scope.length*100:0).toFixed(1)}%"></span></div></div></div>`).join('');
  const ds={};c.forEach(j=>{ds[j.dist]=(ds[j.dist]||0)+1});
  const topD=Object.entries(ds).sort((a,b)=>b[1]-a[1])[0];
  $('#tiles').innerHTML=[
    ['In plan check',early.length,'call-list jobs with no permit issued yet'],
    ['Wildfire rebuilds',c.filter(j=>j.fire).length,'2025 fire rebuilds on the call list'],
    ['Apartments and commercial',c.filter(j=>j.cls==='Commercial').length,'call-list jobs that aren\'t houses'],
    ['Busiest district',topD?topD[1]:0,topD?esc(topD[0])+' jobs on the list':'']
  ].map(t=>`<div class="panel tile"><div class="eyebrow">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
  const top=c.slice().sort((a,b)=>b.score-a.score).slice(0,8);
  $('#top5').innerHTML=head(true)+top.map((j,i)=>row(j,i+1)).join('');
  bind('#top5'); drawMap();
}
function head(rank){return `<thead><tr>${rank?'<th>#</th>':''}<th>Date</th><th>Project</th><th>Type and stage</th><th class="num">Sq ft</th><th class="num">Units</th><th class="num">Est. ${esc(tcol())}</th><th class="num">Score</th></tr></thead>`}
function row(j,rank){
  const sub=[j.plan||j.dist, j.sub, j.status].filter(Boolean).join(' · ');
  return `<tr class="row" data-id="${esc(j.id)}">${rank!==undefined?`<td class="rank">${rank}</td>`:''}<td class="num" style="text-align:left;white-space:nowrap">${fdate(j.date)}<div class="sub">${ago(j)}</div></td><td><div class="addr">${esc(j.addr)}${newPill(j)}${gcPill(j)}</div><div class="sub">${esc(sub)}</div><div class="sub" style="max-width:52ch;margin-top:2px">${esc(j.descS.length>150?j.descS.slice(0,150).replace(/\s+\S*$/,'')+'…':j.descS)}</div></td><td>${kindPill(j)}<div style="margin-top:4px">${stagePill(j)}</div></td><td class="num">${j.sqft?fmtN(j.sqft):'·'}</td><td class="num">${j.units>1?j.units:'·'}</td><td class="num">${fmt$(j.tv)}</td><td class="num">${j.score||'·'}</td></tr>`;
}
function bind(sel){document.querySelectorAll(sel+' tr.row').forEach(tr=>{tr.tabIndex=0;tr.setAttribute('aria-label','Open '+(tr.querySelector('.addr')||tr).textContent.trim().slice(0,90));tr.onclick=()=>{location.hash='job-'+tr.dataset.id};tr.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tr.onclick()}}})}
function assumeControls(){
  $('#assume1').innerHTML=`<div class="ctl"><label for="a-days">Submitted within</label><select id="a-days">${WINDOWS.map(d=>`<option value="${d}" ${d===A.days?'selected':''}>Last ${d} days</option>`).join('')}</select></div>
  <div class="ctl"><label for="a-stage">Stage</label><select id="a-stage"><option value="open">Any open job</option><option value="pre">In plan check (earliest)</option><option value="permit">Permit issued</option></select></div>
  <div class="ctl"><label for="a-res">Show</label><select id="a-res"><option value="all">Apartments, commercial and houses</option><option value="com">Apartments and commercial only</option><option value="res">Houses only</option></select></div>
  <div class="ctl"><label for="a-fire">Wildfire rebuilds</label><select id="a-fire"><option value="all">Include</option><option value="only">Only rebuilds</option><option value="no">Leave out</option></select></div>
  ${PREV?`<div class="ctl"><label for="a-fresh">Show</label><select id="a-fresh"><option value="">Whole list</option><option value="1">Since last visit only</option></select></div>`:''}
  <button class="btn ghost" id="sheetbtn" style="margin-left:auto">Copy contact sheet (CSV)</button>`;
  $('#a-stage').value=A.stage; $('#a-res').value=A.res; $('#a-fire').value=A.fire;
  $('#a-fire').onchange=e=>{A.fire=e.target.value;save();refresh()};
  $('#a-res').onchange=e=>{A.res=e.target.value;save();refresh()};
  $('#sheetbtn').onclick=async()=>{const c=callJobs().filter(j=>(!freshOnly||j.fresh)&&CC.listFilter(j)).sort((a,b)=>b.score-a.score);  /* what the list shows: "Since last visit only" and cc.js's bid-window filter */try{await navigator.clipboard.writeText(sheet(c));$('#sheetbtn').textContent='Copied '+c.length+' rows'}catch(e){$('#sheetbtn').textContent='Copy blocked by browser'}};
  $('#a-days').onchange=e=>{A.days=+e.target.value;save();refresh()};
  if($('#a-fresh')){$('#a-fresh').value=freshOnly?'1':'';$('#a-fresh').onchange=e=>{freshOnly=!!e.target.value;callShown=PAGE;callList()};}
  $('#a-stage').onchange=e=>{A.stage=e.target.value;save();refresh()};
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
const sortVal={kind:j=>j.kind.t+j.stage,name:j=>j.addr};
function allJobs(){
  const q=$('#f-q').value.toLowerCase(),b=$('#f-b').value,s=$('#f-s').value,st=$('#f-st').value,c=$('#f-c').value;
  let list=jobs.filter(j=>(!b||j.dist===b)&&(!s||j.kind.t===s)&&(st===''||j.stage===+st)&&(!c||j.c4)&&(!q||[j.addr,j.dist,j.plan,j.council,j.id,j.desc,j.sub,j.zip].join(' ').toLowerCase().includes(q)));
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
  const group=(keyFn,roleFn)=>{const g=new Map();c.forEach(j=>{[].concat(keyFn(j)).filter(Boolean).forEach(k=>{const e=g.get(k)||{name:k,role:roleFn(j,k),jobs:[]};e.jobs.push(j);g.set(k,e)})});return [...g.values()].filter(e=>e.jobs.length>1).sort((a,b)=>b.jobs.length-a.jobs.length||sum(b.jobs,'tv')-sum(a.jobs,'tv')).slice(0,40)};
  const table=(rows,label)=>'<thead><tr><th>'+label+'</th><th class="num">Jobs on list</th><th class="num">Est. '+esc(tcol())+'</th><th>Projects</th></tr></thead><tbody>'+(rows.map(e=>`<tr><td class="addr">${esc(e.name)}<div class="sub">${esc(e.role)}</div><a class="sub" href="${esc(gsearch(e.name+' Los Angeles construction'))}" target="_blank" rel="noopener">Look up ↗</a></td><td class="num">${e.jobs.length}</td><td class="num">${fmt$(sum(e.jobs,'tv'))}</td><td>${e.jobs.slice(0,12).map(j=>`<a class="chip" href="#job-${esc(j.id)}">${esc(j.addr)}</a>`).join('')}${e.jobs.length>12?`<span class="sub"> +${e.jobs.length-12} more</span>`:''}</td></tr>`).join('')||'<tr><td colspan="4" class="sub">Nobody has more than one job on the current call list. Widen the window.</td></tr>')+'</tbody>';
  $('#ownertable').innerHTML=table(group(j=>j.plan,()=>'Community plan area'),'Community plan area');
  $('#protable').innerHTML=table(group(j=>j.council,()=>'Neighborhood council'),'Neighborhood council');
  $('#gctable').innerHTML=table(group(j=>j.zip,()=>'ZIP code'),'ZIP code');
}
function shareTable(){
  $('#sharetable').innerHTML='<thead><tr><th>Trade</th><th class="num">Share of cost</th><th>What it covers</th></tr></thead><tbody>'+Object.values(TRADES).map(t=>`<tr><td>${t.n}</td><td class="num">${Math.round(t.s*100)}%</td><td>${esc(t.need)}</td></tr>`).join('')+'</tbody>';
  $('#how-pull').textContent=`This page holds ${fmtN(jobs.length)} building permits submitted ${fdate(SINCE)} to ${fdate(PULLED)} with a valuation of ${fmt$(SRC.minCost)} or more or 5+ new homes: ${fmtN(jobs.filter(j=>j.stage>=0&&j.stage<3).length)} still in plan check, ${fmtN(jobs.filter(j=>j.fire).length)} of them wildfire rebuilds.`;
}
function jobView(id){
  const j=byId.get(id);
  if(!j){$('#v-job').innerHTML='<section><h2>Project not found</h2><p><a href="#jobs">Back to all projects</a></p></section>';return}
  const why=j.stage<0?`The permit is ${j.status.toLowerCase()}.`:j.pub?'Public work: goes to public bid.':j.stage>=4?'Already complete.':A.fire!=='all'&&(A.fire==='only')!==j.fire?'Filtered out by the wildfire setting.':!j.c3?'Over $50M: a major-GC job.':!j.inWin?`Last step ${j.age} days ago, outside the last ${A.days} days.`:A.area&&j.dist!==A.area?'Outside the selected district.':A.res!=='all'?'Filtered out by the commercial / residential setting.':'Filtered out by the stage setting.';
  const same=jobs.filter(x=>x!==j&&x.apn&&x.apn===j.apn).slice(0,10);
  const dates=[j.date,'','',j.issued,j.cofo];
  const steps=STAGES.map((s,i)=>`<div class="${i<=j.stage?'on':''}">${s}${dates[i]?' · '+fdate(dates[i]):''}</div>`).join('');
  const N=tradeNeeds(j);
  const keys=[...A.trades,...Object.keys(TRADES).filter(k=>!A.trades.includes(k))];
  $('#v-job').innerHTML=`<section>
    <div class="crumb"><a href="#call-list">Call list</a> / ${esc(j.dist)} / ${esc(j.id)}</div>
    <div class="job-hero"><div><h2>${esc(j.addr)}</h2><div class="sub" style="margin:-4px 0 8px">${esc(j.plan?j.plan+' · ':'')}${esc(j.dist)} · ${esc(j.zip)} · <b style="color:var(--ink)">Submitted ${fdate(j.date)}</b> (${ago(j)})${newPill(j)}</div><div>${kindPill(j)} ${stagePill(j)} ${j.fire?'<span class="pill p-rev">Wildfire rebuild</span>':''} ${j.c4?`<span class="chip">Call list · score ${j.score}</span>`:`<span class="chip">Not on the call list. ${esc(why)}</span>`}</div></div>
    <div style="text-align:right"><div class="eyebrow">Est. ${esc(tcol())}</div><div class="big">${fmt$(j.tv)}</div><div class="sub">of ${fmt$(j.value)} valuation on the permit</div></div></div>
  </section>
  <div class="panel pad" style="margin-bottom:20px">
    <h3>Where it stands</h3>
    <div class="steps">${steps}</div>
    <p class="note" style="margin:0">LADBS status: <b style="color:var(--ink)">${esc(j.status)}</b>${j.statusDate?' as of '+fdate(j.statusDate):''}${j.review?' · '+esc(j.review):''}. LADBS refreshes this data weekly.</p>
  </div>
  <div class="grid2">
    <div class="panel pad">
      <h3>What the permit says</h3>
      <dl class="facts">
        <dt>Permit</dt><dd>${esc(j.id)}</dd>
        <dt>Type</dt><dd>${esc(j.kind.t)} <span class="sub">${esc(j.type)} · ${esc(j.sub)}</span></dd>
        <dt>Use</dt><dd>${esc(j.use||'Not stated')}</dd>
        <dt>Construction</dt><dd>${esc(j.constr||'Not stated')}${j.height?` <span class="sub">${j.height} ft tall</span>`:''}</dd>
        <dt>Description (as filed)</dt><dd>${esc(j.descS||'None')}</dd>
        <dt>Valuation</dt><dd>$${fmtN(j.cost)}</dd>
        <dt>Floor area</dt><dd>${j.sqft?fmtN(j.sqft)+' sq ft':'Not stated'}</dd>
        <dt>Stories</dt><dd>${j.stories||'Not stated'}</dd>
        <dt>Units</dt><dd>${j.units>1?j.units:'Not stated'}</dd>
        <dt>Parcel</dt><dd>APN ${esc(j.apn||'not stated')} <span class="sub">zoned ${esc(j.zone||'n/a')}</span></dd>
        <dt>Area</dt><dd>${esc(j.plan||'')}${j.council?` <span class="sub">${esc(j.council)}</span>`:''}</dd>
      </dl>
    </div>
    <div style="display:grid;gap:20px">
      <div class="panel pad"><h3>Every trade on this job</h3><table class="mini"><tbody>${Object.entries(TRADES).map(([k,t])=>`<tr${A.trades.includes(k)?' style="color:var(--accent)"':''}><td>${t.n}</td><td class="num">${fmt$(tradeValue(j,k))}</td></tr>`).join('')}</tbody></table><p class="note">Rule-of-thumb shares of the valuation on the permit, which is often stated low.</p></div>
      ${same.length?`<div class="panel pad"><h3>Other permits on this parcel</h3>${same.map(s=>`<a class="chip" href="#job-${esc(s.id)}">${esc(s.addr)}</a>`).join('')}<p class="note">The same owner is filing more than one permit here.</p></div>`:''}
    </div>
  </div>
  <section style="padding-bottom:0"><div class="panel pad" style="border-color:var(--accent)">
    <h3>Who's on the project</h3>
    <p class="note" style="margin:0">LADBS doesn't publish names with its open permit data. To find who's behind this job: the <b>LA County Assessor</b> link below shows the owner of record for parcel ${esc(j.apn||'(not stated)')}, and the <b>LADBS permit report</b> lists the applicant and, once one is named, the contractor.</p>
  </div></section>
  <section style="padding-bottom:0"><div class="panel pad">
    <h3>What they need from each trade</h3>
    <p class="note" style="margin-top:-4px">Each card quotes the permit where it mentions the trade, then what the numbers mean. Your trade is first.</p>
    <div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr))">${keys.map(k=>{const E=evidence(j,k);return `<div class="card" style="${A.trades.includes(k)?'border-color:var(--accent)':''}"><b style="display:flex;justify-content:space-between;gap:8px"><span${A.trades.includes(k)?' style="color:var(--accent)"':''}>${TRADES[k].n}</span><span class="sub" style="font-family:var(--mono)">~${fmt$(tradeValue(j,k))}</span></b>${E.length?`<div style="margin:8px 0 6px;font-size:var(--t-s)"><div class="eyebrow" style="margin-bottom:4px">The permit says</div>${E.map(e=>`<div style="border-left:2px solid var(--accent);padding:2px 0 2px 8px;margin-bottom:6px;color:var(--ink)">&ldquo;${esc(e)}&rdquo;</div>`).join('')}</div>`:`<div class="sub" style="margin:8px 0 6px;font-size:var(--t-s)">The description doesn't mention this trade directly.</div>`}<div class="eyebrow" style="margin:8px 0 2px">What that means for you</div><ul style="margin:4px 0 0;padding-left:18px;font-size:var(--t-s);color:var(--mute)">${N[k].map(x=>`<li style="margin-bottom:4px">${esc(x)}${TYPICAL.test(x)?' <span class="chip" style="font-size:var(--t-s)">typical, not stated</span>':''}</li>`).join('')}</ul></div>`}).join('')}</div>
  </div></section>
  <section>
    <div class="panel pad">
      <h3>Open the records</h3>
      <div class="cards">${linksOf(j).filter(l=>/^https:\/\//i.test(l.u)).map(l=>`<a class="card" href="${esc(l.u)}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit;${l.hot?'border-color:var(--accent)':''}"><b>${esc(l.t)} ↗</b><span>${esc(l.s)}</span></a>`).join('')}</div>
    </div>
  </section>
  <section style="padding-top:0">
    <div class="panel pad">
      <div class="row-actions" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Email · the owner</h3><button class="btn" id="copy1">Copy email</button></div>
      <div class="email">${esc(emailOwner(j))}</div>
      <p class="note">Fill in the bracketed parts first. The range is your trade's rough share of the job; adjust it once you've seen the plans.</p>
    </div>
  </section>`;
  const cp=(sel,fn)=>{$(sel).onclick=async()=>{try{await navigator.clipboard.writeText(fn(j));$(sel).textContent='Copied'}catch(e){$(sel).textContent='Select and copy the text'}}};
  cp('#copy1',emailOwner);
  window.scrollTo(0,0);
}

// The outline map (src/ccmap.js): permits in the window that pass the size cuts, sized by the estimate for the selected trades.
let MAP=null, MAPAREA=null;
function drawMap(){
  const box=$('#map'); if(!box||box.offsetParent===null||!window.CCMap) return;
  if(!MAP) MAP=new CCMap(box,{shapes:window.CC_SHAPES||{}, mine:D.areas, hint:$('#map-hint'), unit:'district', onOpen:id=>{location.hash='job-'+id}});
  MAP.setItems(jobs.filter(j=>j.lat&&j.lng&&j.inWin&&j.c3&&(!A.area||j.dist===A.area)).map(j=>({id:j.id, lat:j.lat, lng:j.lng, v:j.tv, hot:!!j.c4,
    title:j.addr, sub:`${j.plan||j.dist} · ${j.kind.t} · submitted ${ago(j)}`,
    val:`${fmt$(j.tv)} est. ${tcol()}${j.c4?'':' · not on your call list'}`})));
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
  ['New apartment building','New commercial building','New house','Addition','Alteration'].forEach(t=>$('#f-s').insertAdjacentHTML('beforeend',`<option>${esc(t)}</option>`));
  STAGES.forEach((s,i)=>$('#f-st').insertAdjacentHTML('beforeend',`<option value="${i}">${esc(s)}</option>`));
  ['#f-q','#f-b','#f-s','#f-st','#f-c'].forEach(s=>$(s).addEventListener('input',()=>{allShown=PAGE;allJobs()}));
  tradebar();areabar();assumeControls();
  window.addEventListener('resize',()=>{if(!$('#v-home').classList.contains('hide'))drawMap()});
  window.addEventListener('hashchange',route);
  refresh();
}
init();
