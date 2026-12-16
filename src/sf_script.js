const SRC = __SF__;
const PULLED = SRC.pulled, SINCE = SRC.since;
const NOW = new Date(), TODAY = Date.UTC(NOW.getFullYear(), NOW.getMonth(), NOW.getDate());
const gsearch = q => "https://www.google.com/search?q="+encodeURIComponent(q);
const TRADES = {
  gc:{n:'General contractor',s:1,need:'general contracting'},  // s:1 = the full construction cost
  frame:{n:'Framing & carpentry',s:.09,need:'framing, rough carpentry, sheathing and blocking'},
  concrete:{n:'Concrete',s:.08,need:'foundations, mat slabs, shoring walls and site concrete'},
  site:{n:'Site work',s:.07,need:'demolition, excavation, shoring and utilities'},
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
const sideOf = j => { const N=tradeNeeds(j); return A.trades.flatMap(k=>N[k].slice(0,A.trades.length>1?1:2)); };

// The supervisor districts this user picked, in number order.
const DISTS = [...Array(11)].map((_,i)=>'District '+(i+1)).filter(d=>D.areas.includes(d));
const ALLD = () => DISTS.length===11 ? 'San Francisco' : DISTS.length===1 ? DISTS[0] : DISTS.slice(0,-1).join(', ')+' and '+DISTS[DISTS.length-1];
const WINDOWS = [7,14,30,60,90,180];
const A = {trades:['concrete'], days:30, dist:'', stage:'open'};
try{const s=JSON.parse(localStorage.getItem('sf-assume')||'null'); if(s){ if(Array.isArray(s.trades)){const t=s.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t} if(WINDOWS.includes(s.days))A.days=s.days; if(DISTS.includes(s.dist))A.dist=s.dist; if(['open','pre','permit'].includes(s.stage))A.stage=s.stage;}}catch(e){}
if(D.trades&&D.trades.length){const t=D.trades.filter(k=>TRADES[k]);if(t.length)A.trades=t;}  // the account's trades win over this browser's
let PREV='';
try{const today=new Date(TODAY).toISOString().slice(0,10), v=JSON.parse(localStorage.getItem('sf-visit')||'null')||{}; PREV=v.last===today?(v.prev||''):(v.last||''); localStorage.setItem('sf-visit',JSON.stringify({last:today,prev:PREV}));}catch(e){}
// Public owners and public works go to public bid. DBI doesn't publish the owner, so this reads the description and the firms on the permit.
const PUBLIC = /\b(SFPUC|SFMTA|SFUSD|Public Works|Port of San Francisco|Rec(reation)? (and|&) Park|UCSF|University of California|San Francisco International Airport|City (and|&) County of San Francisco|CCSF|Public Utilities Commission|Municipal Transportation|Unified School District|State of California|General Services Administration|Housing Authority|Treasure Island Development|TIDA|ferry)\b/i;
const fmt$ = v => v>=1e9? '$'+(v/1e9).toFixed(2)+'B' : v>=1e6? '$'+(v/1e6).toFixed(1)+'M' : v>=1e3? '$'+Math.round(v/1e3)+'K' : '$'+Math.round(v);
const fmtN = v => Math.round(v).toLocaleString('en-US');
const esc = s => String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const fdate = iso => { if(!iso) return ''; const [y,m,d]=iso.split('-').map(Number); return d+' '+MON[m-1]+' '+y; };
const daysAgo = iso => { if(!iso) return 9999; const [y,m,d]=iso.split('-').map(Number); return Math.max(0,Math.round((TODAY-Date.UTC(y,m-1,d))/864e5)); };
const cap = s => s ? s[0].toUpperCase()+s.slice(1) : s;
const STAGES = ['Filed (plan review)','Approved','Permit issued','Complete'];
function stageOf(j){
  const s=j.status;
  if(/withdrawn|cancel|expired|revoked|disapproved|suspend|denied/i.test(s)) return -1;
  if(/complete/i.test(s)||j.completed) return 3;
  if(/issued|reinstated/i.test(s)||j.issued) return 2;
  if(/approved/i.test(s)||j.approved) return 1;
  return 0;
}
const KINDS = {
  'new construction':{k:'new',t:'New building',w:25},
  'new construction wood frame':{k:'new',t:'New wood-frame building',w:25},
  'additions alterations or repairs':{k:'reno',t:'Alteration (full plan review)',w:15},
  'otc alterations permit':{k:'amend',t:'Alteration (over the counter)',w:10}
};

// contacts: [role, firm, person, license, address, isApplicant]
const jobs = SRC.rows.map(r=>{
  const j = Object.assign({}, r);
  const by = role => j.contacts.filter(c=>c[0]===role);
  j.kind = KINDS[j.type] || KINDS['otc alterations permit']; j.stage = stageOf(j);
  j.gc = by('Contractor')[0] || null; j.arch = by('Architect')[0] || by('Designer')[0] || null;
  j.eng = by('Engineer')[0] || null; j.exp = by('Permit expediter')[0] || null;
  j.agent = j.contacts.find(c=>c[5]) || by('Authorized agent')[0] || by('Project contact')[0] || null;
  j.newUnits = j.kind.k==='new' ? j.units : Math.max(0, j.units-j.exUnits);
  j.house = /family dwelling/i.test(j.use) && j.units<=3;
  j.pub = PUBLIC.test(j.desc+' '+j.contacts.map(c=>c[1]).join(' '));
  return j;
});
const byId = new Map(jobs.map(j=>[j.id,j]));
// cc.js adds lead tracking, bid timing and company profiles (#pro-NAME) using these: every job, the stages, the trades
// picked, who is named on a job ([role, name, phone]), and this page's own row and table code.
CC.app = {byId, STAGES, trades: () => A.trades, people: j => j.contacts.map(c=>[c[0], c[1]||c[2]]), row: j => row(j), bind, allJobs: () => allJobs()};
const who = c => c ? (c[1]||c[2]) : '';
const lead = j => j.arch || j.agent || j.exp || j.eng;   // the design side: first call before a contractor is named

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
    j.c4 = j.c3 && j.inWin && j.stage<3 && (!A.dist||j.dist===A.dist) && (A.stage==='open' || (A.stage==='pre'?j.stage<2:j.stage===2));
    j.score = j.c4 ? Math.round(Math.max(0,35-j.age/A.days*35) + Math.min(35,Math.max(0,(Math.log10(Math.max(j.value,1e5))-5.5)*14)) + j.kind.w + (j.newUnits>0?5:0)) : 0;
  });
}
function ago(j){return j.age===0?'today':j.age===1?'yesterday':j.age+' days ago'}
function newPill(j){return j.age<=14?'<span class="pill p-go" style="margin-left:6px">NEW</span>':''}
function kindPill(j){return `<span class="pill p-${j.kind.k==='new'?'go':j.kind.k==='reno'?'rev':'wait'}">${esc(j.kind.t)}</span>`}
function stagePill(j){return j.stage<0?`<span class="pill p-obj">${esc(cap(j.status)||'Closed')}</span>`:`<span class="pill p-${j.stage>=2?'rev':'wait'}">${STAGES[j.stage]}</span>`}
function gcPill(j){return (j.fresh?'<span class="pill p-go" style="margin-left:6px">SINCE LAST VISIT</span>':'')+(j.gc?'<span class="pill p-rev" style="margin-left:6px">CONTRACTOR NAMED</span>':'')+(j.arch?'<span class="pill p-wait" style="margin-left:6px">ARCHITECT</span>':'')}
const DBI = j => 'https://dbiweb02.sfgov.org/dbipts/default.aspx?page=Permit&PermitNumber='+encodeURIComponent(j.id);
const PIM = j => j.block&&j.lot ? 'https://sfplanninggis.org/pim/?search='+encodeURIComponent(j.block+j.lot) : '';
const CSLB = lic => 'https://www.cslb.ca.gov/OnlineServices/CheckLicenseII/LicenseDetail.aspx?LicNum='+encodeURIComponent(lic);
function linksOf(j){
  const L=[{t:'DBI permit tracking',s:`Permit ${j.id}: status, plan review stations, addenda and inspections`,u:DBI(j),hot:1}];
  if(PIM(j)) L.push({t:'Property information map',s:`Zoning, other permits and planning cases for block ${j.block}, lot ${j.lot}`,u:PIM(j)});
  if(j.gc&&j.gc[3]) L.push({t:'Contractor\'s state license',s:`${who(j.gc)}, license ${j.gc[3]}: business phone, address and status. If the page asks, enter the license number.`,u:CSLB(j.gc[3])});
  L.push({t:'Look up the owner',s:'DBI doesn\'t publish owners. Search the address, or open the property map',u:gsearch('"'+j.addr+'" San Francisco owner developer')});
  return L;
}
const cell = v => '"'+(typeof v==='string'&&/^[=+\-@\t\r]/.test(v)?"'"+v:String(v==null?'':v)).replace(/"/g,'""')+'"';  // a leading = + - @ would run as a spreadsheet formula
const C = (c,i) => c?c[i]:'';
function sheetRow(j){return [j.date,j.id,j.addr,j.hood,j.dist,j.kind.t,j.status,j.units||'',j.newUnits||'',j.stories||'',Math.round(j.value),C(j.arch,1),C(j.arch,2),C(j.eng,1),C(j.exp,1)||C(j.exp,2),C(j.agent,1)||C(j.agent,2),C(j.gc,1),C(j.gc,2),C(j.gc,3),j.desc,DBI(j)].map(cell).join(',')}
function sheet(list){return ['Filed,DBI permit,Address,Neighborhood,District,Type,DBI status,Units after,New units,Stories,Est. cost,Architect firm,Architect,Engineer firm,Permit expediter,Applicant / agent,Contractor,Contractor contact,Contractor license,Description,DBI record'].concat(list.map(sheetRow)).join('\n')}

const KEYS={
  gc:/(\bstor(y|ies)\b|\bunits?\b|erect|construct|build|addition|renovat|remodel|demoli|seismic|retrofit|convert|tenant improvement|\bti\b)/i,
  frame:/(fram|wood|timber|carpent|\bstuds?\b|partition|sheath|joist|rafter|type v|type iii|\bstor(y|ies)\b)/i,
  concrete:/(foundation|slab|concrete|garage|basement|retaining|\bwalls?\b|shoring|underpin|seismic|soft.?story|footing|mat)/i,
  site:/(excavat|demoli|shoring|underpin|site|sewer|utilit|drain|grad(e|ing)|basement)/i,
  hvac:/(hvac|heat|cool|mechanical|ventilat|\bac\b|air condition|duct|exhaust|rtu|vrf|heat pump)/i,
  elec:/(electric|solar|\bev\b|lighting|generator|battery|elevator|fire alarm|f\/a|energy)/i,
  plumb:/(plumb|bath|kitchen|laundry|sprinkler|f\/s|\bwater\b|sewer|\bgas\b|fixture|restaurant)/i,
  roof:/(\broofs?\b|reroof|rooftop|solar|deck|parapet|waterproof)/i,
  windows:/(window|storefront|fa[cç]ade|glass|glazing|\bdoors?\b|curtain wall)/i,
  paint:/(fa[cç]ade|finish|interior|renovat|remodel|exterior|partition|ceiling|drywall)/i
};
function sentences(t){return (t.replace(/;\s*/g,'. ').match(/[^.!?]+(?:\.\d+[^.!?]*)*[.!?]*(\s|$)/g)||[]).map(x=>x.trim()).filter(x=>x.length>12)}
function evidence(j,k){const re=KEYS[k];return sentences(j.desc).filter(x=>re.test(x)).slice(0,3)}
const TYPICAL=/(usually|likely|typical|common|est\.|often|Low voltage|New drywall|plan for)/;

function tradeNeeds(j){
  const d=j.desc.toLowerCase(), has=re=>re.test(d);
  const st=Math.max(1,j.stories||1), isNew=j.kind.k==='new', multi=j.units>=4, tall=st>=4&&!j.house;
  const what=j.house?`a ${st}-story house`:j.units>=4?`a ${st}-story, ${j.units}-unit building`:`a ${st}-story building`;
  const out={};
  out.gc=[ isNew?`Ground-up build of ${what}${j.constr?' ('+j.constr+')':''}.`:`${j.kind.t} in ${what}: ${j.use||'use not stated'}.`,
    j.gc?`${who(j.gc)} is named as the contractor on the permit.`:'No contractor is named on the permit yet.',
    tall?'4+ stories usually means an elevator, sprinklers and a fire-rated stair core.':null,
    j.site?'Filed as a site permit: the structural and MEP drawings follow as addenda, so the job is early in design.':null ];
  out.frame=[ isNew?(/type ?v|wood/i.test(j.constr+' '+d)?'Type V wood frame: walls, floors, roof framing and shear walls.':/type ?iii/i.test(j.constr+' '+d)?'Type III: wood-frame floors over a concrete podium, typical for mid-rise housing.':'Concrete or steel frame: the framing scope is metal-stud partitions, blocking and backing.')
      :'Alteration: new partitions, soffits, blocking and backing.',
    has(/seismic|soft.?story|retrofit/)?'Seismic or soft-story work is mentioned: shear walls, hold-downs and moment frames.':null,
    j.units>=3?`${j.units} units: repetitive unit and corridor partitions, plus blocking for cabinets and fixtures.`:null ];
  out.concrete=[ isNew?'New foundation; San Francisco sites often need a mat slab or piles, and shoring next to neighbors.':(has(/foundation|seismic|retrofit|soft.?story/)?'Foundation or seismic work is mentioned: new footings and grade beams are likely.':'Alteration: plan for limited concrete, mostly pads, openings and slab patching.'),
    has(/basement|garage|excavat/)?'A basement, garage or excavation is mentioned.':null,
    isNew&&st>=7?`${st} stories: likely a concrete frame or podium, plus elevator pit and stair cores.`:null ];
  out.site=[ has(/demoli/)?'Demolition is part of the job.':null,
    has(/basement|excavat|shoring|underpin/)?'Excavation, shoring or underpinning is mentioned.':isNew?'Excavation and shoring for the new foundation; sewer and water laterals to the street.':'Little or no site work expected for an alteration.' ];
  out.hvac=[ multi?`${j.units} apartments: usually heat pumps or a central system, plus ventilation for every unit.`:j.house?'Whole-house heating and ventilation.':'Heating, ventilation and cooling for the space.',
    isNew?'New buildings in San Francisco must be all-electric, so plan for heat pumps.':null,
    has(/restaurant|kitchen|hood/)?'Kitchen hood and make-up air.':null ];
  out.elec=[ multi?`New service with ${j.units} unit meters plus a house panel.`:j.house?'Residential service, likely 200A or more.':'Service and distribution for the space.',
    has(/solar|\bev\b|battery/)?'Solar, EV charging or batteries are mentioned.':null,
    tall?'Elevator power, fire alarm and emergency lighting.':null,
    has(/f\/a|fire alarm/)?'Fire alarm is a deferred submittal on this permit.':null ];
  out.plumb=[ multi?`${j.units} kitchens and roughly ${Math.round(j.units*1.3)} bathrooms (est.), plus laundry.`:j.house?'Full house plumbing: kitchen, baths, laundry.':'Restrooms and fixtures for the space.',
    has(/f\/s|sprinkler/)||multi||tall?'Fire sprinklers are likely required (often a deferred submittal).':null ];
  out.roof=[ isNew?'New roof, often with a solar-ready or living-roof area under the Better Roofs rules.':(has(/roof/)?'Roof work is mentioned in the description.':'No roof work stated; plan for patching at new penetrations.'),
    has(/deck|roof deck/)?'A roof deck is mentioned.':null ];
  out.windows=[ multi?`Windows for ${j.units} apartments across ${st} floors.`:j.house?'Full window and exterior door package.':(has(/window|storefront|fa[cç]ade|glass/)?'Window, storefront or facade work is mentioned.':'Interior doors and frames; exterior openings not stated.'),
    has(/storefront|retail|commercial|restaurant/)?'Storefront glazing at street level.':null ];
  out.paint=[ isNew?'New drywall: prime, two finish coats, and touch-up at turnover.':'Alteration: patch, prep and repaint after demo and new partitions.',
    multi?`${j.units} apartment interiors plus corridors, stairwells and lobby.`:null,
    has(/fa[cç]ade|exterior/)?'Exterior or facade work is mentioned.':null ];
  for(const k in out) out[k]=out[k].filter(Boolean);
  return out;
}

function emailDesign(j){
  const c=lead(j), first=(c&&c[2]||'').split(' ')[0]||'there';
  const scope=[j.newUnits?`${j.newUnits} new units`:'', j.stories&&j.kind.k==='new'?`${j.stories} stories`:''].filter(Boolean).join(', ');
  return `Subject: ${j.addr}: ${tdo()} pricing

Hi ${first},

I saw the permit application for ${j.addr} (DBI ${j.id}${scope?', '+scope:''}).

From the filing, the ${isGC()?'job':tlabel()+' side'} looks like: ${sideOf(j).map(x=>x.replace(/\.$/,'')).join('; ').replace(/^./,c=>c.toLowerCase())}.

We do ${TS().need} on projects like this across San Francisco, including [two local jobs]. By our rough math the ${isGC()?'construction cost':tlabel()+' package'} here is in the ${fmt$(j.tv*0.8)} to ${fmt$(j.tv*1.2)} range.

When the owner is ready to price ${isGC()?'the job':tlabel()}, could you pass along our name, or tell me who is running the bid? We can also give budget pricing now if it helps the design.

Thanks,
[Your name]
[Company] · [Phone]`;
}
function emailGC(j){
  const first=(j.gc&&j.gc[2]||'').split(' ')[0]||'there';
  return `Subject: ${j.addr}: ${tdo()} sub

Hi ${first},

I saw ${who(j.gc)} is the contractor on the permit for ${j.addr} (DBI ${j.id}). We're a ${isGC()?'[general contractor]':`[${tlabel()}] contractor`} working across San Francisco.

Are you still taking ${tdo()} numbers on this one? We can turn a price around in [3 days] from the drawings.

Thanks,
[Your name]
[Company] · [Phone]`;
}

const $ = s=>document.querySelector(s);
function save(){try{localStorage.setItem('sf-assume',JSON.stringify(A))}catch(e){}}
function tradebar(){
  CC.tradePicker($('#tradebar'), TRADES, A.trades, t=>{A.trades=t;save();refresh();CC.saveTrades(t);});
}
function distbar(){
  $('#borobar').classList.toggle('hide', DISTS.length<2);
  $('#borobar').innerHTML='<span class="lbl">District</span>'+[''].concat(DISTS).map(b=>`<button class="tbtn ${b===A.dist?'on':''}" data-b="${b}" aria-pressed="${b===A.dist}">${b?b.replace('District ','D'):(DISTS.length===11?'All eleven':'All')}</button>`).join('');
  document.querySelectorAll('#borobar .tbtn').forEach(b=>b.onclick=()=>{A.dist=b.dataset.b;save();distbar();refresh()});
}
const callJobs = () => jobs.filter(j=>j.c4);
const stageLabel = () => A.stage==='pre'?'before a permit':A.stage==='permit'?'with a permit issued':'still open';
function ticker(){
  const stale=daysAgo(PULLED);
  $('#ticker').innerHTML=`Pulled ${fdate(PULLED)}${stale>3?` <b class="warn">(${stale} days ago; the daily update is behind)</b>`:''} · <b>${fmtN(jobs.length)}</b> DBI filings read ·${PREV?` <b>${callJobs().filter(j=>j.fresh).length}</b> on the list since your last visit (${fdate(PREV)}) ·`:''} <b>${callJobs().length}</b> on the call list (${A.dist||ALLD()}, last ${A.days} days) · ${TS().n} at ${Math.round(TS().s*100)}% of cost`;
}
const sum=(l,k)=>l.reduce((a,j)=>a+(j[k]||0),0);
function home(){
  const scope=jobs.filter(j=>(!A.dist||j.dist===A.dist)&&j.inWin);
  const c=callJobs();
  $('#h-big').textContent=fmt$(sum(c,'value'));
  const noGC=c.filter(j=>!j.gc);
  $('#h-lede').innerHTML=`<b>${fmtN(scope.length)}</b> new buildings and alterations of ${fmt$(SRC.minCost)} or more were filed with the Department of Building Inspection in ${esc(A.dist||ALLD())} in the last ${A.days} days. <b>${c.length}</b> are private, local-builder size and ${stageLabel()}. That's about <b>${fmt$(sum(c,'tv'))}</b> of ${esc(tdo())} work, and <b>${noGC.length}</b> of them have no contractor named yet.`;
  const s1=scope.filter(j=>j.c1),s2=scope.filter(j=>j.c2),s3=scope.filter(j=>j.c3);
  const steps=[['Filed',`DBI filings, last ${A.days} days`,scope],['Cut 1','Private work, not withdrawn',s1],['Cut 2',`A real job: ${fmt$(SRC.minCost)}+ cost or 5+ new units`,s2],['Cut 3','Local-builder size: under $50M',s3],['Call list',A.stage==='open'?'Not yet complete':A.stage==='pre'?'No permit issued yet':'Permit issued',c]];
  $('#funnel').innerHTML=`<div class="pad" style="padding-bottom:4px"><h3 style="margin:2px 0 8px">From every filing to the first call</h3></div>`+
    steps.map((s,i)=>`<div class="step ${i>=4?'hot':''}"><div class="k">${s[0]}</div><div class="n">${fmtN(s[2].length)}</div><div class="t">${s[1]}</div><div class="m">${fmt$(sum(s[2],'value'))} est. value · ${fmt$(sum(s[2],'tv'))} ${esc(tdo())}<div class="bar"><span style="width:${(scope.length?s[2].length/scope.length*100:0).toFixed(1)}%"></span></div></div></div>`).join('');
  const hoods={};c.forEach(j=>{const k=j.hood||j.dist;hoods[k]=(hoods[k]||0)+1});
  const topH=Object.entries(hoods).sort((a,b)=>b[1]-a[1])[0];
  $('#tiles').innerHTML=[
    ['New buildings',c.filter(j=>j.kind.k==='new').length,'ground-up projects on the call list'],
    ['New housing units',fmtN(sum(c,'newUnits')),'homes added by call-list jobs'],
    ['No contractor yet',noGC.length,'call-list jobs with no contractor named'],
    ['Busiest neighborhood',topH?topH[1]:0,topH?esc(topH[0])+' jobs on the list':'']
  ].map(t=>`<div class="panel tile"><div class="eyebrow">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
  const top=c.slice().sort((a,b)=>b.score-a.score).slice(0,8);
  $('#top5').innerHTML=head(true)+top.map((j,i)=>row(j,i+1)).join('');
  bind('#top5'); drawMap();
}
function head(rank){return `<thead><tr>${rank?'<th>#</th>':''}<th>Filed</th><th>Project</th><th>Type and stage</th><th class="num">Stories</th><th class="num">New units</th><th class="num">Est. ${esc(tcol())}</th><th class="num">Score</th></tr></thead>`}
function row(j,rank){
  const sub=[j.hood||j.dist, who(lead(j)), j.gc?who(j.gc):''].filter(Boolean).join(' · ');
  return `<tr class="row" data-id="${esc(j.id)}">${rank!==undefined?`<td class="rank">${rank}</td>`:''}<td class="num" style="text-align:left;white-space:nowrap">${fdate(j.date)}<div class="sub">${ago(j)}</div></td><td><div class="addr">${esc(j.addr)}${newPill(j)}${gcPill(j)}</div><div class="sub">${esc(sub)}</div><div class="sub" style="max-width:52ch;margin-top:2px">${esc(cap(j.desc.length>150?j.desc.slice(0,150).replace(/\s+\S*$/,'')+'…':j.desc))}</div></td><td>${kindPill(j)}<div style="margin-top:4px">${stagePill(j)}</div></td><td class="num">${j.stories||'·'}</td><td class="num">${j.newUnits||'·'}</td><td class="num">${fmt$(j.tv)}</td><td class="num">${j.score||'·'}</td></tr>`;
}
function bind(sel){document.querySelectorAll(sel+' tr.row').forEach(tr=>{tr.tabIndex=0;tr.setAttribute('aria-label','Open '+(tr.querySelector('.addr')||tr).textContent.trim().slice(0,90));tr.onclick=()=>{location.hash='job-'+tr.dataset.id};tr.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tr.onclick()}}})}
function assumeControls(){
  $('#assume1').innerHTML=`<div class="ctl"><label for="a-days">Filed within</label><select id="a-days">${WINDOWS.map(d=>`<option value="${d}" ${d===A.days?'selected':''}>Last ${d} days</option>`).join('')}</select></div>
  <div class="ctl"><label for="a-stage">Stage</label><select id="a-stage"><option value="open">Any open job</option><option value="pre">Before a permit (earliest)</option><option value="permit">Permit issued</option></select></div>
  ${PREV?`<div class="ctl"><label for="a-fresh">Show</label><select id="a-fresh"><option value="">Whole list</option><option value="1">Since last visit only</option></select></div>`:''}
  <button class="btn ghost" id="sheetbtn" style="margin-left:auto">Copy contact sheet (CSV)</button>`;
  $('#a-stage').value=A.stage;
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
  let list=jobs.filter(j=>(!b||j.dist===b)&&(!s||j.kind.t===s)&&(st===''||j.stage===+st)&&(!c||j.c4)&&(!q||[j.addr,j.hood,j.id,j.desc,...j.contacts.map(x=>x[1]+' '+x[2])].join(' ').toLowerCase().includes(q)));
  const val=sortVal[sortK]||(j=>j[sortK]);
  list.sort((x,y)=>{const a=val(x),bb=val(y);return (a>bb?1:a<bb?-1:0)*sortDir});
  $('#f-count').textContent=fmtN(list.length)+' filings';
  const cols=[['age','Filed'],['name','Project'],['kind','Type and stage'],['stories','Stories','num'],['newUnits','New units','num'],['tv','Est. '+tcol(),'num'],['score','Score','num']];
  $('#alltable').innerHTML='<thead><tr>'+cols.map(k=>`<th class="${k[2]||''}" data-k="${k[0]}" tabindex="0" aria-sort="${sortK===k[0]?(sortDir>0?'ascending':'descending'):'none'}">${esc(k[1])}${sortK===k[0]?(sortDir>0?' ↑':' ↓'):''}</th>`).join('')+'</tr></thead><tbody>'+list.slice(0,allShown).map(j=>row(j)).join('')+'</tbody>';
  $('#allmore').innerHTML=more('allmorebtn',allShown,list.length);
  if($('#allmorebtn')) $('#allmorebtn').onclick=()=>{allShown+=PAGE;allJobs()};
  document.querySelectorAll('#alltable th').forEach(th=>th.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();th.click()}});
  document.querySelectorAll('#alltable th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(sortK===k)sortDir*=-1;else{sortK=k;sortDir=(k==='name'||k==='age'||k==='kind')?1:-1}allJobs()});
  bind('#alltable');
}
function people(){
  const c=callJobs();
  const group=roles=>{const g=new Map();c.forEach(j=>{new Set(j.contacts.filter(x=>roles.includes(x[0])).map(x=>x[1]||x[2])).forEach(k=>{const e=g.get(k)||{name:k,role:j.contacts.find(x=>(x[1]||x[2])===k)[0],jobs:[]};e.jobs.push(j);g.set(k,e)})});return [...g.values()].filter(e=>e.jobs.length>1).sort((a,b)=>b.jobs.length-a.jobs.length||sum(b.jobs,'tv')-sum(a.jobs,'tv')).slice(0,40)};
  const table=(rows,label)=>'<thead><tr><th>'+label+'</th><th class="num">Jobs on list</th><th class="num">Est. '+esc(tcol())+'</th><th>Projects</th></tr></thead><tbody>'+(rows.map(e=>`<tr><td class="addr">${esc(e.name)}<div class="sub">${esc(e.role)}</div><a class="sub" href="${esc(gsearch(e.name+' San Francisco'))}" target="_blank" rel="noopener">Look up ↗</a></td><td class="num">${e.jobs.length}</td><td class="num">${fmt$(sum(e.jobs,'tv'))}</td><td>${e.jobs.slice(0,12).map(j=>`<a class="chip" href="#job-${esc(j.id)}">${esc(j.addr)}</a>`).join('')}${e.jobs.length>12?`<span class="sub"> +${e.jobs.length-12} more</span>`:''}</td></tr>`).join('')||'<tr><td colspan="4" class="sub">Nobody has more than one job on the current call list. Widen the window.</td></tr>')+'</tbody>';
  $('#ownertable').innerHTML=table(group(['Architect','Designer','Engineer']),'Architect, designer or engineer');
  $('#protable').innerHTML=table(group(['Permit expediter','Authorized agent','Project contact']),'Expediter or agent');
  $('#gctable').innerHTML=table(group(['Contractor']),'Contractor');
}
function shareTable(){
  $('#sharetable').innerHTML='<thead><tr><th>Trade</th><th class="num">Share of cost</th><th>What it covers</th></tr></thead><tbody>'+Object.values(TRADES).map(t=>`<tr><td>${t.n}</td><td class="num">${Math.round(t.s*100)}%</td><td>${esc(t.need)}</td></tr>`).join('')+'</tbody>';
  $('#how-pull').textContent=`This page holds ${fmtN(jobs.length)} permit applications filed ${fdate(SINCE)} to ${fdate(PULLED)}: new buildings, and additions and alterations with an estimated cost of ${fmt$(SRC.minCost)} or more or 5+ new homes.`;
}
function jobView(id){
  const j=byId.get(id);
  if(!j){$('#v-job').innerHTML='<section><h2>Project not found</h2><p><a href="#jobs">Back to all filings</a></p></section>';return}
  const why=j.stage<0?`The permit is ${j.status}.`:j.pub?'Public owner or public work: goes to public bid.':!j.c2?'Under '+fmt$(SRC.minCost)+' and under 5 new units.':!j.c3?'Over $50M: a major-GC job.':!j.inWin?`Filed ${j.age} days ago, outside the last ${A.days} days.`:j.stage>=3?'Already complete.':A.dist&&j.dist!==A.dist?'Outside the selected district.':'Filtered out by the stage setting.';
  const same=lead(j)?jobs.filter(x=>x!==j&&x.contacts.some(c=>(c[1]||c[2])===who(lead(j)))).slice(0,10):[];
  const dates=[j.date,j.approved,j.issued,j.completed];
  const steps=STAGES.map((s,i)=>`<div class="${i<=j.stage?'on':''}">${s}${dates[i]?' · '+fdate(dates[i]):''}</div>`).join('');
  const N=tradeNeeds(j);
  const keys=[...A.trades,...Object.keys(TRADES).filter(k=>!A.trades.includes(k))];
  const card=c=>{const name=c[1]||c[2], sub=[c[1]?c[2]:'', c[5]?'filed the application':'', c[4]].filter(Boolean).join(' · ');
    const lic=c[0]==='Contractor'&&c[3];
    return `<a class="card" href="${esc(lic?CSLB(c[3]):gsearch(name+' San Francisco'))}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit"><span>${esc(c[0])}</span><b>${esc(name)} ↗</b>${sub?`<span>${esc(sub)}</span>`:''}${lic?`<span style="display:block;margin-top:6px;color:var(--ink);font-family:var(--mono);font-size:var(--t-s)">CA license ${esc(c[3])}: phone on the state lookup</span>`:''}</a>`;};
  $('#v-job').innerHTML=`<section>
    <div class="crumb"><a href="#call-list">Call list</a> / ${esc(j.dist)} / ${esc(j.id)}</div>
    <div class="job-hero"><div><h2>${esc(j.addr)}</h2><div class="sub" style="margin:-4px 0 8px">${esc(j.hood?j.hood+' · ':'')}${esc(j.dist)} · ${esc(j.zip)} · <b style="color:var(--ink)">Filed ${fdate(j.date)}</b> (${ago(j)})${newPill(j)}</div><div>${kindPill(j)} ${stagePill(j)} ${j.c4?`<span class="chip">Call list · score ${j.score}</span>`:`<span class="chip">Not on the call list. ${esc(why)}</span>`}</div></div>
    <div style="text-align:right"><div class="eyebrow">Est. ${esc(tcol())}</div><div class="big">${fmt$(j.tv)}</div><div class="sub">of ${fmt$(j.value)} cost estimated on the permit</div></div></div>
  </section>
  <div class="panel pad" style="margin-bottom:20px">
    <h3>Where it stands</h3>
    <div class="steps">${steps}</div>
    <p class="note" style="margin:0">DBI status: <b style="color:var(--ink)">${esc(cap(j.status))}</b>${j.statusDate?' as of '+fdate(j.statusDate):''}. ${j.gc?`${esc(who(j.gc))} is named as the contractor.`:'No contractor is named on the permit yet.'}</p>
  </div>
  <div class="grid2">
    <div class="panel pad">
      <h3>What the filing says</h3>
      <dl class="facts">
        <dt>Date filed</dt><dd>${fdate(j.date)} <span class="sub">(${ago(j)})</span></dd>
        <dt>DBI permit</dt><dd>${esc(j.id)}${j.site?' <span class="sub">site permit</span>':''}</dd>
        <dt>Permit type</dt><dd>${esc(j.kind.t)}</dd>
        <dt>Use</dt><dd>${esc(cap(j.use)||'Not stated')}${j.exUse&&j.exUse!==j.use?` <span class="sub">now ${esc(j.exUse)}</span>`:''}</dd>
        <dt>Description (as filed)</dt><dd>${esc(cap(j.desc)||'None')}</dd>
        <dt>Estimated cost</dt><dd>$${fmtN(j.cost)}</dd>
        <dt>Stories</dt><dd>${j.stories||'Not stated'}</dd>
        <dt>Dwelling units</dt><dd>${j.units?j.units+(j.kind.k==='new'?'':` after the work (${j.exUnits} existing)`):'None'}</dd>
        <dt>Construction type</dt><dd>${esc(j.constr||'Not stated')}</dd>
        <dt>Block and lot</dt><dd>${esc(j.block)} / ${esc(j.lot)}</dd>
      </dl>
    </div>
    <div style="display:grid;gap:20px">
      <div class="panel pad"><h3>Every trade on this job</h3><table class="mini"><tbody>${Object.entries(TRADES).map(([k,t])=>`<tr${A.trades.includes(k)?' style="color:var(--accent)"':''}><td>${t.n}</td><td class="num">${fmt$(tradeValue(j,k))}</td></tr>`).join('')}</tbody></table><p class="note">Rule-of-thumb shares of the estimated cost on the permit, which applicants often set low.</p></div>
      ${same.length?`<div class="panel pad"><h3>Same ${esc(lead(j)[0].toLowerCase())}, other jobs</h3>${same.map(s=>`<a class="chip" href="#job-${esc(s.id)}">${esc(s.addr)}</a>`).join('')}<p class="note">One relationship, several jobs.</p></div>`:''}
    </div>
  </div>
  <section style="padding-bottom:0"><div class="panel pad" style="border-color:var(--accent)">
    <h3>Who's on the project</h3>
    <div class="cards">${j.contacts.length?j.contacts.map(card).join(''):'<p class="note">No names on the permit yet.</p>'}</div>
    <p class="note">Names are from DBI's permit contacts. DBI publishes no phone numbers or owners: a contractor's card opens the state license lookup, which shows their business phone; other names link to a search for the firm.</p>
  </div></section>
  <section style="padding-bottom:0"><div class="panel pad">
    <h3>What they need from each trade</h3>
    <p class="note" style="margin-top:-4px">Each card quotes the filing where it mentions the trade, then what the filing's numbers mean. Your trade is first.</p>
    <div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr))">${keys.map(k=>{const E=evidence(j,k);return `<div class="card" style="${A.trades.includes(k)?'border-color:var(--accent)':''}"><b style="display:flex;justify-content:space-between;gap:8px"><span${A.trades.includes(k)?' style="color:var(--accent)"':''}>${TRADES[k].n}</span><span class="sub" style="font-family:var(--mono)">~${fmt$(tradeValue(j,k))}</span></b>${E.length?`<div style="margin:8px 0 6px;font-size:var(--t-s)"><div class="eyebrow" style="margin-bottom:4px">The filing says</div>${E.map(e=>`<div style="border-left:2px solid var(--accent);padding:2px 0 2px 8px;margin-bottom:6px;color:var(--ink)">&ldquo;${esc(cap(e))}&rdquo;</div>`).join('')}</div>`:`<div class="sub" style="margin:8px 0 6px;font-size:var(--t-s)">The description doesn't mention this trade directly.</div>`}<div class="eyebrow" style="margin:8px 0 2px">What that means for you</div><ul style="margin:4px 0 0;padding-left:18px;font-size:var(--t-s);color:var(--mute)">${N[k].map(x=>`<li style="margin-bottom:4px">${esc(x)}${TYPICAL.test(x)?' <span class="chip" style="font-size:var(--t-s)">typical, not stated</span>':''}</li>`).join('')}</ul></div>`}).join('')}</div>
  </div></section>
  <section>
    <div class="panel pad">
      <h3>Open the records</h3>
      <div class="cards">${linksOf(j).filter(l=>/^https:\/\//i.test(l.u)).map(l=>`<a class="card" href="${esc(l.u)}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit;${l.hot?'border-color:var(--accent)':''}"><b>${esc(l.t)} ↗</b><span>${esc(l.s)}</span></a>`).join('')}</div>
    </div>
  </section>
  <section style="padding-top:0">
    <div class="panel pad">
      <div class="row-actions" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Touch 1 · ${lead(j)?'the '+esc(lead(j)[0].toLowerCase())+', '+esc(who(lead(j))):'the design team'}</h3><button class="btn" id="copy1">Copy email</button></div>
      <div class="email">${esc(emailDesign(j))}</div>
      <p class="note">Fill in the bracketed parts first. The range is your trade's rough share of the job; adjust it once you've seen the plans.</p>
    </div>
  </section>
  ${j.gc?`<section style="padding-top:0">
    <div class="panel pad">
      <div class="row-actions" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Touch 2 · the contractor, ${esc(who(j.gc))}</h3><button class="btn" id="copy2">Copy email</button></div>
      <div class="email">${esc(emailGC(j))}</div>
    </div>
  </section>`:''}`;
  const cp=(sel,fn)=>{if(!$(sel))return;$(sel).onclick=async()=>{try{await navigator.clipboard.writeText(fn(j));$(sel).textContent='Copied'}catch(e){$(sel).textContent='Select and copy the text'}}};
  cp('#copy1',emailDesign); cp('#copy2',emailGC);
  window.scrollTo(0,0);
}

// The outline map (src/ccmap.js): filings in the window that pass the size cuts, sized by the estimate for the selected trades.
let MAP=null, MAPDIST=null;
function drawMap(){
  const box=$('#map'); if(!box||box.offsetParent===null||!window.CCMap) return;
  if(!MAP) MAP=new CCMap(box,{shapes:window.CC_SHAPES||{}, mine:D.areas, hint:$('#map-hint'), unit:'district', onOpen:id=>{location.hash='job-'+id}});
  MAP.setItems(jobs.filter(j=>j.lat&&j.lng&&j.inWin&&j.c3&&(!A.dist||j.dist===A.dist)).map(j=>({id:j.id, lat:j.lat, lng:j.lng, v:j.tv, hot:!!j.c4,
    title:j.addr, sub:`${j.hood||j.dist} · ${j.kind.t} · filed ${ago(j)}`,
    val:`${fmt$(j.tv)} est. ${tcol()}${j.c4?'':' · not on your call list'}`})));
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
