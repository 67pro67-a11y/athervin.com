/* Live website: replaces the preview's sample data and simulated actions with the server's.
   The server inserts this file into index.html at the LIVE marker, inside the page's own script. */
LIVE=true;
let A=JSON.parse(document.getElementById('ath').textContent),CSRF=A.csrf;
const setArr=(a,b)=>{a.length=0;a.push(...(b||[]))},setObj=(o,n)=>{for(const k in o)delete o[k];Object.assign(o,n)};
const isStaff=()=>A.role==='partner'||A.role==='staff',isClient=()=>A.role==='client';
const when=t=>t?new Date(t).toLocaleString('en-IN',{day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'}):'';
const who=c=>c&&STAFF[c]||'Not assigned',cname=c=>cl(c)?cl(c).n:'';
const opt=(v,t,sel)=>`<option value="${esc(v)}" ${v===sel?'selected':''}>${esc(t)}</option>`;
const staffOpts=sel=>Object.keys(STAFF).filter(k=>A.staff[k].on||k===sel).map(k=>opt(k,STAFF[k],sel)).join('');
const clientOpts=sel=>'<option value="">Choose a client</option>'+CL.map(c=>opt(c.c,c.n,sel)).join('');
const act=(name,x,label,o={})=>`<button type="button" class="btn sm ${o.pri?'pri':''}" data-do="${name}" data-x="${esc(JSON.stringify(x))}" ${o.ask?`data-ask="${esc(o.ask)}"`:''} data-ok="${esc(o.ok||'Saved')}">${label}</button>`;
const page_=(title,sub,body,side='')=>`<section class="band"><div class="wrap"><div class="apphead"><div><h1>${title}</h1>${sub?`<span class="small mut">${sub}</span>`:''}</div><div class="row">${side}</div></div>${body}</div></section>`;
const crumb=(h,t)=>`<p class="small"><a href="#${h}">← ${t}</a></p>`;

/* ---------- data ---------- */
let recId=null;const rejected=new Set();
function load(s){
  A=s;if(s.csrf)CSRF=s.csrf;const f=s.firm;
  Object.assign(FIRM,{n:f.n,addr:f.addr,city:f.city,st:f.st,ph:f.ph,hello:f.hello,pan:f.pan||'',gst:f.gst||'',email:f.email||'',bank:f.bank||'',frn:f.frn||''});
  setArr(CATS,s.cats);setArr(SV,s.services);setArr(EXPERTS,s.experts);setObj(CAT_EX,s.catExpert);setObj(SVC_EX,s.serviceExpert);
  CATS.forEach((c,i)=>{if(!GLY[c.id])GLY[c.id]=c.name.slice(0,8);if(HUE[i]===undefined)HUE[i]=(i*47)%360});
  Object.assign(HOLI,s.holidays);EXT=s.ext;
  const st=s.staff||{};setObj(STAFF,Object.fromEntries(Object.entries(st).map(([k,v])=>[k,v.n])));setObj(ROLE,Object.fromEntries(Object.entries(st).map(([k,v])=>[k,v.t])));
  ME=s.me?s.me.code:'';
  setArr(CL,s.clients);setArr(GDOC,s.bills);setArr(PAY,s.payments);setArr(ORDERS,s.orders);setArr(CERTS,s.certs);setArr(ENG,[]);
  TASKS=s.tasks||[];syncINV();
  if(!CERTS.some(c=>c.id===certSel))certSel=CERTS[0]?CERTS[0].id:'';
  if(s.next){genY=s.next[0];genMonth=s.next[1]}
  const R=s.recons||[],r=R.find(r=>r.id===recId)||R[0];
  if(r){recId=r.id;BK=r.bk;ST=r.st;const m=pd(r.month),e=new Date(m.getFullYear(),m.getMonth()+1,0);
    RC={head:`${cname(r.c)} · ${r.bank} account ending ${r.last4}`,month:MONL[m.getMonth()]+' '+m.getFullYear(),end:e.getDate()+' '+MON[m.getMonth()],books:r.books,bank:r.open}}
  else{BK=[];ST=[]}
  autoMatch();ST.forEach(s=>{if(s.m&&!s.m.ok&&rejected.has(s.id+s.m.b))s.m=null});
  const q=SNAV.find(n=>n[0]==='staff-queries'),n=(s.queries||[]).filter(q=>q.st==='New').length;q[1]='Queries'+(n?` (${n})`:'');
  $('#ffirm').innerHTML=`Tax and compliance experts<br>${esc(FIRM.addr)}<br>Phone ${esc(FIRM.ph)}<br>${esc(FIRM.hello)}`;
  const b=document.querySelector('.preview');b.hidden=f.ready;b.style.display=f.ready?'none':'';
  b.innerHTML='<span>Test website. The firm details are samples until they are filled in under Settings.</span>';
}
SNAV.splice(1,0,['staff-queries','Queries']);
contactLines=()=>`<b>Phone</b> ${esc(FIRM.ph)}<br><b>Email</b> ${esc(FIRM.hello)}<br><b>Office</b> ${esc(FIRM.addr)}`;

/* ---------- talking to the server ---------- */
async function api(name,x,form){
  let r,j={};
  try{r=await fetch('/api/'+name,{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':CSRF,...(form?{}:{'Content-Type':'application/json'})},body:form||JSON.stringify(x||{})});
    j=await r.json().catch(()=>({}))}catch(e){return {error:'No connection. Please check your internet and try again.'}}
  if(j.csrf)CSRF=j.csrf;
  if(j.state)load({...j.state,csrf:CSRF});
  if(!r.ok&&!j.error)j.error=r.status===403?'This page is out of date. Refresh it and try again.':r.status===413?'The file is too large.':'Something went wrong on the server. Please try again.';
  return j}
async function run(btn,name,x,ok){
  if(btn)btn.disabled=true;const j=await api(name,x);if(btn)btn.disabled=false;
  if(j.error)toast(j.error);else{toast(typeof ok==='function'?ok(j):ok||'Saved');rer()}
  return j}
/* after a form is saved: what to do next */
const DONE={
  'login':j=>{if(j.problem)return j.problem;LS.step='code';rer()},
  'login/code':j=>{if(j.problem){if(j.next==='login'){LS.step='login';LS.msg=j.problem;rer();return}return j.problem}LS={step:'login'};if(isStaff())adminView();location.hash=j.next;if(curHash===j.next)rer()},
  'forgot':()=>{LS={step:'login',msg:'If this email has a login, a link to set a new password is on its way.'};rer()},
  'password':j=>{LS={step:'login',msg:'Your new password is saved. You can log in now.'};if(j.admin)adminView();location.hash=j.admin?'admin':'login'},
  'client/new':j=>{toast('Client saved');location.hash='staff-client-'+j.code},
  'task/new':j=>{toast('Task created');location.hash='staff-task-'+j.id},
  'order/new':j=>{oq=null;toast('Order '+j.no+' created');rer()},
  'recon/new':j=>{recId=j.id;load(A);toast('Statement imported');rer()},
  'cert/new':j=>{certSel=j.id;toast('Certificate drafted');rer()}};
const readFile=f=>new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result);r.onerror=no;r.readAsText(f)});
async function sendForm(f){
  const x=JSON.parse(f.dataset.x||'{}'),b=f.querySelector('[type=submit]'),out=f.querySelector('.ferr');
  for(const el of f.elements)if(el.name){if(el.type==='checkbox')x[el.name]=el.checked;else if(el.type==='file')x[el.name]=el.files[0]?await readFile(el.files[0]):'';else x[el.name]=el.value}
  if(out)out.textContent='';b.disabled=true;const name=f.dataset.api,j=await api(name,x);b.disabled=false;
  let err=j.error;if(!err&&DONE[name])err=DONE[name](j);else if(!err){toast(f.dataset.ok||'Saved');rer()}
  if(err){if(out){out.textContent=err;out.scrollIntoView({block:'nearest'})}else toast(err)}}
const form=(name,x,body,btn,ok='')=>`<form data-api="${name}" data-x="${esc(JSON.stringify(x))}" data-ok="${esc(ok)}" novalidate>${body}<p class="ferr od" role="alert" style="margin:8px 0"></p><button class="btn pri" type="submit">${btn}</button></form>`;

/* ---------- log in ---------- */
let LS={step:'login'};
function adminView(){VIEW='admin';try{localStorage.setItem('athervin-admin','1')}catch(e){}applyView()}
VIEW='client';try{if(localStorage.getItem('athervin-admin')==='1')VIEW='admin'}catch(e){}
function loginBox(title,adm){
  const mine=LS.adm===undefined||LS.adm===adm,step=mine?LS.step:'login',msg=mine&&LS.msg?`<div class="match">${esc(LS.msg)}</div>`:'';
  if(step==='code')return `<div class="panel"><h2>${title}</h2><p>We have emailed a 6-digit code to <b>${esc(LS.email)}</b>. It can take a minute. Check the spam folder too.</p>${form('login/code',{},'<label>Code from the email<input name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></label>','Log in')}<p class="small"><button class="lnk" data-lstep="login">Start again</button></p></div>`;
  if(step==='forgot')return `<div class="panel"><h2>Forgot password</h2>${form('forgot',{},'<label>Your email<input name="email" type="email" autocomplete="username"></label>','Email me a link')}<p class="small"><button class="lnk" data-lstep="login">Back to login</button></p></div>`;
  return `<div class="panel"><h2>${title}</h2>${msg}${form('login',{admin:adm},`<label>Email<input name="email" type="email" autocomplete="username"></label><label>Password<input name="password" type="password" autocomplete="current-password"></label>`,'Continue')}<p class="small mut" style="margin-top:10px">Next, we email you a code. <button class="lnk" data-lstep="forgot" data-adm="${adm?1:0}">Forgot password?</button></p></div>`}
login=()=>`<section class="band"><div class="wrap" style="max-width:34rem">${loginBox(VIEW==='admin'?'Client Login':'Login',false)}<p class="small mut" style="margin-top:12px">New to Athervin? <a href="#contact">Talk to an expert</a> and we set up your client account.</p></div></section>`;
admin=()=>`<section class="band"><div class="wrap"><h1>Admin</h1><p class="mut">For the firm. Visitors do not see a link to this page.</p><div class="two">${loginBox('Admin Login',true)}${loginBox('Client Login',false)}</div></div></section>`;
const setPw=link=>`<section class="band"><div class="wrap" style="max-width:34rem"><div class="panel"><h2>Set your password</h2><p class="mut">At least 10 characters. A few unrelated words are easy to remember and hard to guess.</p>${form('password',{link},'<label>New password<input name="password" type="password" autocomplete="new-password"></label>','Save password')}</div></div></section>`;

/* ---------- queries from visitors ---------- */
sendX=async b=>{b.disabled=true;const t=b.textContent;b.textContent='Sending…';
  const m=/^Interested in the (.+) plan\.$/.exec(xs.plan0||''),j=await api('query',{mode:xs.mode,name:xs.name,phone:xs.phone,email:xs.email,svc:xs.svc,time:xs.time,q:xs.q,expert:xs.expert,plan:m?m[1]:''});
  if(j.error){b.disabled=false;b.textContent=t;toast(j.error);return}xs.ref=j.ref;xs.step=4;renderX()};
const openX0=openExpert;openExpert=(mode,svc,plan)=>{openX0(mode,svc,plan);xs.plan0=xs.q;if(isClient()){const c=CL[0];xs.name=A.me.name;xs.phone=c.ph;xs.email=A.me.email;renderX()}};

/* ---------- pay online: opens with the payment gateway stage ---------- */
payLookup=()=>`<section class="band"><div class="wrap" style="max-width:38rem"><h1>Pay online</h1><div class="panel"><span class="badge v">Coming soon</span><p style="margin-top:12px">Payment by UPI, card and net banking is not open yet.</p><p>For now, please pay by bank transfer. Our account details are printed on your invoice. Quote the invoice number, and we email your receipt once the money arrives.</p><div class="row"><a class="btn pri" href="#${isClient()?'portal':'login'}">${isClient()?'See my invoices':'Log in to see your invoices'}</a><a class="btn" href="#contact">Talk to us</a></div></div></div></section>`;
payPage=gateway=paid=payFail=()=>payLookup();
clientInv=no=>{const d=docBy(no);if(!d)return portal();return `<section class="band"><div class="wrap"><div class="row noprint" style="justify-content:space-between;margin-bottom:16px"><a class="small" href="#portal">← Client portal</a><div class="row"><button class="btn pri" data-pdf="${d.no}">Download PDF</button><button class="btn" data-print>Print</button></div></div>${paper(d)}</div></section>`};

/* ---------- client portal ---------- */
const STEPS=['Documents received','Prepared','Approved by you','Checked by us','Filed'],AT={'Open':0,'Waiting for documents':0,'In progress':1,'Client approval':2,'In review':3,'Filed':5};
const figures=S=>S.length?`<table style="margin:10px 0"><tbody>${S.map(r=>`<tr><td>${esc(r[0])}</td><td class="num">${inr(r[1])}</td></tr>`).join('')}</tbody></table>`:'';
const thread=t=>t.notes.map(n=>`<p class="small" style="margin:8px 0"><b>${esc(n.by)}</b> <span class="mut">${when(n.at)}</span><br>${esc(n.text).replace(/\n/g,'<br>')}</p>`).join('');
const talk=t=>`<details style="margin-top:10px" ${t.notes.length?'open':''}><summary class="small">Ask a question</summary>${thread(t)}${form('task/comment',{id:t.id},'<label class="small">Your message<textarea name="text" rows="2"></textarea></label>','Send','Sent')}</details>`;
const dl=d=>`<a class="btn sm" href="/files/${d.id}/">Download</a>`;
portal=()=>{const c=CL[0];if(!c)return login();
  const T=TASKS.slice().sort((a,b)=>(a.st==='Filed')-(b.st==='Filed')||a.due.localeCompare(b.due)),D=A.documents,mon=iso(TODAY).slice(0,7),wait=T.filter(t=>/approval|documents/.test(t.st)).length+D.filter(d=>d.st==='Requested').length;
  const none=t=>`<div class="panel"><p class="mut" style="margin:0">${t}</p></div>`;
  return `<section class="band"><div class="wrap"><div class="apphead"><div><span class="small mut">Logged in as ${esc(A.me.email)}</span><h1>${esc(c.n)}</h1><span class="small mut">PAN ${c.pan}${c.gst?' · GSTIN '+c.gst:''}${c.id?' · '+(c.e==='LLP'?'LLPIN ':'CIN ')+esc(c.id):''}</span></div>${c.m?`<div class="small">Your compliance manager<br><b>${esc(STAFF[c.m])}</b>, ${esc(ROLE[c.m])}</div>`:''}</div>
   <div class="figs">${[['Waiting for you',wait,1],['Due this month',T.filter(t=>t.due.startsWith(mon)&&t.st!=='Filed').length],['Filed',T.filter(t=>t.st==='Filed').length],['Fees outstanding',inr(INV.reduce((t,i)=>t+i.out,0)),1]].map(f=>`<div class="${f[2]?'v':''}"><b>${f[1]}</b><span class="small">${f[0]}</span></div>`).join('')}</div>
   <div class="side"><div><h2>Filings</h2>${T.map(t=>{const at=AT[t.st];return `<div class="panel" style="margin-bottom:12px"><div class="row" style="justify-content:space-between"><h3 style="margin:0">${esc(t.s)} · ${esc(t.per)}</h3><span class="badge ${t.st==='Filed'?'ok':/approval|documents/.test(t.st)?'v':''}">${{'Client approval':'Needs your approval','Waiting for documents':'Needs your documents','Filed':'Filed'}[t.st]||'In progress'}</span></div><p class="small mut" style="margin:4px 0 8px">Due ${fd(t.due)}${t.ref?' · '+esc(t.ref):''}</p>
     <ol class="steps">${STEPS.map((s,k)=>`<li class="${k<at?'done':k===at?'now':''}"><span>${s}</span><span></span></li>`).join('')}</ol>
     ${t.st==='Client approval'?figures(t.sum)+`<div class="row">${act('task/approve',{id:t.id,sum:t.sum},'Approve these figures',{pri:1,ok:'Approved. We will file it for you.',ask:'Approve these figures so that we can file?'})}</div>`:''}${t.st==='Waiting for documents'?'<a class="small" href="#docs" data-jump="docs">Upload documents</a>':''}${talk(t)}</div>`}).join('')||none('No filings yet. They appear here once your work starts.')}</div>
    <div><h2 id="docs">Documents</h2>${D.length?`<div class="panel">${D.map(d=>`<div style="padding:10px 0;border-bottom:1px solid var(--line)"><div class="row" style="justify-content:space-between"><b class="small">${esc(d.n)}</b><span class="badge ${d.st==='Requested'?'v':d.st==='Uploaded'?'':'ok'}">${d.st}</span></div>${d.note?`<p class="small od" style="margin:6px 0">Please send it again: ${esc(d.note)}</p>`:''}${d.f?`<div class="row" style="justify-content:space-between;margin-top:6px"><span class="small mut">${esc(d.f)}</span>${dl(d)}</div>`:''}${d.st==='Requested'?`<label class="small" style="margin:8px 0 0">Choose file<input type="file" data-send="${d.id}"></label>`:''}</div>`).join('')}</div>`:none('Nothing requested at the moment.')}
     <h2 style="margin-top:28px">Orders</h2>${ORDERS.length?`<div class="panel scroll"><table><thead><tr><th>Order</th><th>Status</th><th class="num">PDF</th></tr></thead><tbody>${ORDERS.map(o=>`<tr><td><b>${o.no}</b><br><span class="small mut">${esc(o.sn)} · ${esc(o.plan)} · ${fd(o.d)}</span></td><td><span class="badge ${o.st==='Active'?'ok':''}">${o.st}</span></td><td class="num"><button class="btn sm" data-opdf="${o.no}" aria-label="Download ${o.no} as PDF">Download</button></td></tr>`).join('')}</tbody></table></div>`:none('No orders yet.')}
     <h2 style="margin-top:28px">Invoices</h2>${GDOC.length?`<div class="panel scroll"><table><thead><tr><th>Invoice</th><th class="num">Total</th><th class="num">Due</th></tr></thead><tbody>${GDOC.slice().reverse().map(d=>{const due=d.t==='INV'?status(d).due:0;return `<tr><td><a href="#inv-${enc(d.no)}">${d.no}</a><br><span class="small mut">${d.t==='CN'?'Credit note against '+d.ref:esc(d.lines[0].d)}</span></td><td class="num">${d.t==='CN'?'−':''}${inr(d.total)}</td><td class="num">${d.t==='CN'?'':due?`<span class="od">${inr(due)}</span>`:'Paid'}<br><button class="btn sm" data-pdf="${d.no}" style="margin-top:6px" aria-label="Download ${d.no} as PDF">PDF</button></td></tr>`}).join('')}</tbody></table></div>`:none('No invoices yet.')}
     ${CERTS.length?`<h2 style="margin-top:28px">Certificates</h2><div class="panel">${CERTS.map(x=>`<div class="row" style="justify-content:space-between;padding:8px 0"><span><b class="small">${x.t}</b><br><span class="small mut">UDIN ${x.udin}</span></span><button class="btn sm" data-certpdf="${x.id}">Download</button></div>`).join('')}</div>`:''}</div></div></div></section>`};

/* ---------- admin: tasks ---------- */
const board0=staffBoard;
staffBoard=()=>board0()+`<section class="band" style="padding-top:0"><div class="wrap"><div class="panel"><h2 style="margin-top:0">New task</h2><p class="small mut">Monthly work is created with the button above, from each client's monthly work list. Use this for anything else.</p>${taskForm('')}</div></div></section>`;
function taskForm(c){
  const L=[];for(let k=-1;k<4;k++){const d=new Date(TODAY.getFullYear(),TODAY.getMonth()+k,1);baseDues(d.getFullYear(),d.getMonth()).forEach(x=>L.push([iso(new Date(d.getFullYear(),d.getMonth(),x.d))+'|'+x.t,`${x.t} (${x.d} ${MON[d.getMonth()]} ${d.getFullYear()})`]))}
  return form('task/new',{},`<div class="form"><label>Client<select name="c">${clientOpts(c)}</select></label><label>Due date from the calendar<select name="rule" data-rule><option value="">None, I will set the date</option>${L.map(o=>opt(o[0],o[1])).join('')}</select></label><label>Work<input name="s" maxlength="120" placeholder="For example: Net worth certificate"></label><label>Period<input name="per" maxlength="40" placeholder="For example: Nov 2026"></label><label>Due date<input name="due" type="date"></label><label>Assigned to<select name="a">${staffOpts(ME)}</select></label><label>Reviewer<select name="r">${staffOpts(ME)}</select></label></div>`,'Create task')}
function staffTask(id){const t=TASKS.find(t=>t.id===+id);if(!t)return staffBoard();const c=cl(t.c);
  return `<section class="band"><div class="wrap">${crumb('staff','Tasks')}<div class="apphead"><div><h1>${esc(t.s)} · ${esc(t.per)}</h1><span class="small mut"><a href="#staff-client-${c.c}">${esc(c.n)}</a> · due ${fd(t.due)}</span></div><span class="badge ${t.st==='Filed'?'ok':''}">${t.st}</span></div><div class="side"><div class="panel">
   ${form('task/save',{id:t.id},`<div class="form"><label>Status<select name="st">${STAT.map(s=>opt(s,s,t.st)).join('')}</select></label><label>Acknowledgement number<input name="ref" maxlength="60" value="${esc(t.ref)}" placeholder="ARN, SRN or challan no."></label><label>Assigned to<select name="a">${staffOpts(t.a)}</select></label><label>Reviewer<select name="r">${staffOpts(t.r)}</select></label></div>
    <label>Figures for the client to approve<textarea name="sum" rows="4" placeholder="Output tax = 41220&#10;Input tax credit = 27610&#10;Payable in cash = 13610">${esc(t.sum.map(r=>r[0]+' = '+r[1]).join('\n'))}</textarea><span class="small mut">One per line, as: name = amount. The client sees these when the status is Client approval.</span></label>
    ${t.ap?`<p class="match">✓ Approved ${when(t.ap)}. ${esc(t.apBy)}</p>`:'<label>Approval given by phone or email (optional)<input name="offline" maxlength="150" placeholder="Who approved, when and how"></label>'}`,'Save task')}</div>
   <div class="panel"><h3>Messages with the client</h3>${thread(t)||'<p class="small mut">No messages yet.</p>'}${form('task/comment',{id:t.id},'<label>Write to the client<textarea name="text" rows="3"></textarea></label>','Send','Sent to the client')}</div></div></div></section>`}

/* ---------- admin: queries and orders ---------- */
let qf='open',oq=null;
const PERS=[['one-time','One-time'],['month','Per month'],['quarter','Per quarter'],['year','Per year']];
function orderForm(q){const s=SV.find(s=>s.id===(q&&q.svc)),p=s&&s.plans&&(s.plans.find(p=>p.n===q.plan)||s.plans[0]);
  return form('order/new',{query:q?q.ref:''},`<div class="form"><label>Client<select name="c">${clientOpts(q&&q.c)}</select></label><label>Service<select name="s" data-osvc>${CATS.map(c=>`<optgroup label="${esc(c.name)}">${SV.filter(x=>x.cat===c.id).map(x=>opt(x.id,x.name,s&&s.id)).join('')}</optgroup>`).join('')}</select></label><label>Plan<input name="plan" maxlength="80" value="${esc(p?p.n:'Standard')}"></label><label>Fee before GST (₹)<input name="fee" inputmode="decimal" value="${p?p.p:s?s.price:''}"></label><label>Billed<select name="per">${PERS.map(o=>opt(o[0],o[1],p?p.b:s?s.per:'')).join('')}</select></label><label>Period covered<input name="term" maxlength="100" value="${MONL[TODAY.getMonth()]} ${TODAY.getFullYear()}"></label></div><label>Billing<input name="bill" maxlength="200" value="Billed on starting work; government fees at actuals"></label><label>What is included, one per line<textarea name="scope" rows="4">${esc(p?p.i.join('\n'):'')}</textarea></label>`,'Create order and email the client')}
function staffQueries(){const Q=A.queries.filter(q=>qf==='all'||(qf==='open'?q.st==='New'||q.st==='In progress':q.st===qf));
  const f=[['open','Open'],['Answered','Answered'],['Closed','Closed'],['all','All']];
  return page_('Queries','Everything sent from Talk to an expert, Ask a question and Request this plan',`<div class="filters">${f.map(x=>`<button data-qf="${x[0]}" class="${qf===x[0]?'on':''}">${x[1]}</button>`).join('')}</div>
   ${Q.map(q=>`<div class="panel" style="margin-bottom:14px" id="q-${esc(q.ref)}"><div class="row" style="justify-content:space-between"><h3 style="margin:0">${esc(q.name)} <span class="small mut">${q.ref}</span></h3><span class="badge ${q.st==='New'?'v':q.st==='Answered'?'ok':''}">${q.st}</span></div>
     <p class="small mut" style="margin:4px 0 10px">${q.mode==='ask'?'Question':'Call back'+(q.time?', '+esc(q.time.toLowerCase()):'')} · ${when(q.at)} · ${esc(EXPERTS.find(e=>e.id===q.ex)?.n||'')}${q.sn?' · '+esc(q.sn):''}${q.plan?' · '+esc(q.plan)+' plan':''}</p>
     <p><a href="tel:+91${q.ph}">${q.ph}</a>${q.email?` · <a href="mailto:${esc(q.email)}">${esc(q.email)}</a>`:''}${q.c?` · <a href="#staff-client-${q.c}">${esc(cname(q.c))}</a>`:''}</p>${q.q?`<p style="white-space:pre-wrap">${esc(q.q)}</p>`:''}
     ${q.replies.map(r=>`<p class="small" style="border-left:3px solid var(--line);padding-left:10px;white-space:pre-wrap"><b>${esc(r.by)}</b> <span class="mut">${when(r.at)} · ${r.mail?'emailed':'note'}</span>\n${esc(r.text)}</p>`).join('')}
     <div class="row"><label class="inl">Assigned to<select data-qset="a" data-ref="${q.ref}"><option value="">Not assigned</option>${staffOpts(q.a)}</select></label><label class="inl">Status<select data-qset="st" data-ref="${q.ref}">${['New','In progress','Answered','Closed'].map(s=>opt(s,s,q.st)).join('')}</select></label><button class="btn sm" data-oq="${q.ref}">Create order</button></div>
     <details style="margin-top:10px"><summary class="small">Reply or add a note</summary>${form('query/reply',{ref:q.ref},`<label>Message<textarea name="text" rows="4"></textarea></label><label class="chk"><input type="checkbox" name="mail" ${q.email?'checked':'disabled'}> Email it to ${q.email?esc(q.email):'the person (no email was given)'}</label>`,'Save')}</details>
     ${oq===q.ref?`<div style="margin-top:14px;border-top:1px solid var(--line);padding-top:14px"><h3>New order</h3><p class="small mut">If this person is not a client yet, add them under <a href="#staff-clients">Clients</a> first.</p>${orderForm(q)}</div>`:''}</div>`).join('')||'<div class="panel"><p class="mut" style="margin:0">No queries here.</p></div>'}`)}

/* ---------- admin: one client ---------- */
const clients0=staffClients;staffClients=()=>clients0().replace(/(<select id="c-m">).*?(<\/select>)/,(m,a,b)=>a+staffOpts(ME)+b);
const orders=c=>ORDERS.filter(o=>o.c===c);
function staffClient(code){const c=cl(code);if(!c)return staffClients();
  const lg=A.logins.filter(l=>l.c===code),en=A.engagements.filter(e=>e.c===code),D=A.documents.filter(d=>d.c===code),T=TASKS.filter(t=>t.c===code&&t.st!=='Filed').sort((a,b)=>a.due.localeCompare(b.due));
  const line=(a,b)=>`<div class="row" style="justify-content:space-between;padding:9px 0;border-bottom:1px solid var(--line)"><span class="small">${a}</span><span class="row">${b}</span></div>`;
  return `<section class="band"><div class="wrap">${crumb('staff-clients','Clients')}<div class="apphead"><div><h1>${esc(c.n)}</h1><span class="small mut">${c.c} · ${c.e} · PAN ${c.pan}${c.gst?' · GSTIN '+c.gst:''}${c.id?' · '+esc(c.id):''}</span></div><button class="btn pri" data-inv="${c.c}">New invoice</button></div>
   <div class="two" style="align-items:start"><div><div class="panel"><h3>Contact details</h3>${form('client/save',{c:c.c},`<div class="form"><label>Email<input name="email" type="email" value="${esc(c.email)}"></label><label>Mobile<input name="ph" inputmode="tel" value="${esc(c.ph)}"></label><label>Address<input name="addr" maxlength="300" value="${esc(c.addr)}"></label><label>Manager<select name="m">${staffOpts(c.m)}</select></label></div>`,'Save details')}</div>
    <div class="panel" style="margin-top:16px"><h3>Client logins</h3>${lg.map(l=>line(`<b>${esc(l.n)}</b><br><span class="mut">${esc(l.e)} · ${!l.on?'turned off':l.set?'last login '+(when(l.last)||'never'):'has not set a password yet'}</span>`,act('client/login',{c:c.c,email:l.e},'Send password link',{ok:'Link sent'})+act('client/login/off',{id:l.id},l.on?'Turn off':'Turn on'))).join('')}<div style="margin-top:12px">${form('client/login',{c:c.c},`<div class="form"><label>Name<input name="name" maxlength="100"></label><label>Email<input name="email" type="email"></label></div>`,'Create login and email the link','Login created. The link is on its way.')}</div></div>
    <div class="panel" style="margin-top:16px"><h3>Monthly work</h3>${en.map(e=>line(`<b>${esc(e.s)}</b><br><span class="mut">${esc(who(e.a))}</span>`,act('engagement',{del:e.id},'Remove',{ask:'Stop creating this task each month?'}))).join('')}<div style="margin-top:12px">${form('engagement',{c:c.c},`<div class="form"><label>Work<select name="s">${A.monthly.filter(m=>!en.some(e=>e.s===m)).map(m=>opt(m,m)).join('')}</select></label><label>Assigned to<select name="a">${staffOpts(ME)}</select></label></div>`,'Add')}</div></div></div>
   <div><div class="panel"><h3>Documents</h3>${D.map(d=>line(`<b>${esc(d.n)}</b><br><span class="mut">${d.f?esc(d.f)+' · ':''}${d.st}${d.note?' · sent back: '+esc(d.note):''}</span>`,(d.f?dl(d):'')+(d.st==='Uploaded'?act('document/check',{id:d.id,ok:1},'Accept',{pri:1,ok:'Accepted'})+`<button class="btn sm" data-back="${d.id}">Send back</button>`:''))).join('')||'<p class="small mut">None yet.</p>'}
     <div style="margin-top:14px">${form('document/ask',{c:c.c},'<label>Ask for documents, one per line<textarea name="names" rows="3" placeholder="Bank statement Nov 2026&#10;Purchase invoices Nov 2026"></textarea></label>','Ask the client','The client has been asked')}</div><label style="margin-top:16px">Give the client a file (returns, challans, reports)<input type="file" data-give="${c.c}"></label></div>
    <div class="panel" style="margin-top:16px"><h3>Open tasks</h3>${T.map(t=>line(`<a href="#staff-task-${t.id}"><b>${esc(t.s)} · ${esc(t.per)}</b></a><br><span class="mut">Due ${fd(t.due)}</span>`,`<span class="badge">${t.st}</span>`)).join('')||'<p class="small mut">None.</p>'}<details style="margin-top:12px"><summary class="small">New task for this client</summary>${taskForm(c.c)}</details></div>
    <div class="panel" style="margin-top:16px"><h3>Orders</h3>${orders(code).map(o=>line(`<b>${o.no}</b> ${esc(o.sn)}<br><span class="mut">${esc(o.plan)} · ${inr(o.fee)} · ${fd(o.d)}</span>`,`<select data-ost="${o.no}" aria-label="Status of ${o.no}">${['Confirmed','Active','In progress','Completed','Cancelled'].map(s=>opt(s,s,o.st)).join('')}</select><button class="btn sm" data-opdf="${o.no}">PDF</button>${o.inv.length?'':`<button class="btn sm" data-inv="${c.c}" data-ord="${o.no}">Invoice</button>`}`)).join('')||'<p class="small mut">None yet.</p>'}<details style="margin-top:12px"><summary class="small">New order</summary>${orderForm({c:c.c})}</details></div></div></div></div></section>`}

/* ---------- admin: invoices ---------- */
nfReset=()=>{nf={c:'',reg:true,name:'',gstin:'',addr:'',pos:FIRM.st,email:'',d:iso(TODAY),lines:[{d:'',sac:'9982',amt:''}],gov:'',govd:'Government fees paid on your behalf'};nfErr=[]};
nfSave=async()=>{const b=$('#nfform [type=submit]');b.disabled=true;const j=await api('bill/new',{...nf,t:'INV',gstin:nf.reg?nf.gstin:''});b.disabled=false;
  if(j.error){nfErr=[esc(j.error)];rer();window.scrollTo(0,0);return}nf=null;nfErr=[];toast(j.no+' issued');location.hash='staff-doc-'+enc(j.no)};
cnSave=async()=>{const b=$('#cnform [type=submit]');b.disabled=true;const j=await api('bill/new',{...cnf,t:'CN'});b.disabled=false;
  if(j.error){cnErr=[esc(j.error)];rer();window.scrollTo(0,0);return}cnf=null;cnErr=[];toast(j.no+' issued');location.hash='staff-doc-'+enc(j.no)};
const doc0=staffDoc;
staffDoc=no=>{const d=docBy(no);if(!d)return staffGst();const s=d.t==='INV'?status(d):null;
  return doc0(no).replace(/<button class="btn pri" data-sendlink.*?<\/button>/,'').replace('<button class="btn" data-print>',`<button class="btn pri" data-mailbill="${d.no}">Email it with the PDF</button><button class="btn" data-print>`)+(s&&s.due?`<section class="band noprint" style="padding-top:0"><div class="wrap"><div class="panel"><h2 style="margin-top:0">Record a payment</h2>${form('payment/new',{no:d.no},`<div class="form"><label>Amount received (₹)<input name="amt" inputmode="decimal" value="${s.due}"></label><label>TDS deducted by the client (₹)<input name="tds" inputmode="decimal" value="0"></label><label>Date<input name="d" type="date" value="${iso(TODAY)}" max="${iso(TODAY)}"></label><label>Paid by<select name="mode">${['Bank transfer (NEFT)','Bank transfer (IMPS)','Bank transfer (RTGS)','UPI','Cheque','Cash'].map(m=>opt(m,m)).join('')}</select></label><label>UTR, cheque or receipt number<input name="txn" maxlength="40"></label></div><label class="chk"><input type="checkbox" name="mail" ${d.email?'checked':'disabled'}> Email a receipt to the client</label>`,'Save payment','Payment saved')}</div></div></section>`:'')};
const b64=async blob=>{const u=new Uint8Array(await blob.arrayBuffer());let s='';for(let i=0;i<u.length;i+=8192)s+=String.fromCharCode(...u.subarray(i,i+8192));return btoa(s)};

/* ---------- admin: bank reconciliation ---------- */
const recon0=staffRecon;
staffRecon=()=>{const R=A.recons,m=iso(new Date(TODAY.getFullYear(),TODAY.getMonth()-1,1)).slice(0,7);
  return (R.length?(R.length>1?`<section class="band" style="padding-bottom:0"><div class="wrap"><label class="inl">Account and month<select id="recsel">${R.map(r=>opt(String(r.id),`${cname(r.c)} · ${r.bank} ${r.last4} · ${MON[pd(r.month).getMonth()]} ${r.month.slice(0,4)}`,String(recId))).join('')}</select></label></div></section>`:'')+recon0():'')
  +`<section class="band"><div class="wrap"><div class="panel"><h2 style="margin-top:0">Import a month</h2><p class="small mut">Save both files as CSV. Each needs a heading row with Date, Narration, Withdrawal and Deposit; a Ref column with cheque numbers or UTRs makes matching better. Dates as DD/MM/YYYY.</p>${form('recon/new',{},`<div class="form"><label>Client<select name="c">${clientOpts('')}</select></label><label>Month<input name="month" type="month" value="${m}"></label><label>Bank<input name="bank" maxlength="80" placeholder="HDFC Bank"></label><label>Last 4 digits of the account<input name="last4" inputmode="numeric" maxlength="4"></label><label>Opening balance in the bank statement<input name="open" inputmode="decimal"></label><label>Opening balance in the books<input name="books" inputmode="decimal"></label><label>Bank statement (CSV)<input name="statement" type="file" accept=".csv,text/csv"></label><label>Bank book from Tally (CSV)<input name="book" type="file" accept=".csv,text/csv"></label></div>`,'Import and match')}</div></div></section>`};

/* ---------- certificates ---------- */
const certs0=staffCerts;
staffCerts=()=>(CERTS.length?certs0().replace('Issued and locked. The PDF is stored in the client\'s documents and can no longer be edited.',`Issued and locked. The client can download it.</p><p><button class="btn pri" data-certpdf="${certSel}">Download PDF</button>`).replace(/<p class="small mut" style="margin-top:14px">PDFs are produced.*?<\/p>/,''):'')
  +`<section class="band"><div class="wrap"><div class="panel"><h2 style="margin-top:0">New certificate</h2>${form('cert/new',{},`<div class="form"><label>Client<select name="c">${clientOpts('')}</select></label><label>Certificate<select name="t"><option>Net worth certificate</option><option>Turnover certificate</option></select></label><label>Purpose<input name="purpose" maxlength="200" placeholder="Submission to the visa authorities"></label><label>As at<input name="asOf" type="date"></label></div><label>Assets, or turnover by year<textarea name="rows" rows="4" placeholder="Fixed deposits (SBI) = 2500000&#10;or&#10;FY 2025-26 = 48632410"></textarea></label><label>Liabilities (net worth only)<textarea name="liab" rows="2" placeholder="Housing loan outstanding = 3820000"></textarea></label><p class="small mut">One per line, as: name = amount.</p>`,'Save draft')}</div></div></section>`;
function certPdf(c){const k=cl(c.c),D=pdfDoc(),{M,W}=D,n=v=>v.toLocaleString('en-IN');D.title=c.t;pdfHead(D,c.t.toUpperCase(),'Date: '+fd(c.issued));
  const par=(t,b)=>{pdfWrap(t,W-2*M,10.5,b).forEach(l=>{D.need(16);D.text(M,D.y,l,10.5,b);D.y-=15});D.y-=8};
  const row=(a,v,b)=>{const L=pdfWrap(a,340,10,b);D.need(L.length*13+4);L.forEach((l,i)=>D.text(M,D.y-i*13,l,10,b));D.text(W-M,D.y,n(v),10,b,'r');D.y-=L.length*13+4};
  par('TO WHOMSOEVER IT MAY CONCERN',true);const id=[k.id&&(k.e==='LLP'?'LLPIN ':'CIN ')+k.id,'PAN '+k.pan,k.gst&&'GSTIN '+k.gst].filter(Boolean).join(', ');
  if(c.rows){const a=c.rows.reduce((t,r)=>t+r[1],0),l=c.liab.reduce((t,r)=>t+r[1],0);
    par(`We have examined the bank statements, investment statements, valuation reports and loan statements of ${k.n} (${id}) produced before us, for the purpose of certifying the net worth as at ${fd(c.asOf)}. This certificate is issued on request for: ${c.purpose}.`);
    par('Amounts in rupees',true);c.rows.forEach(r=>row(...r));row('Total assets (A)',a,true);c.liab.forEach(r=>row(...r));row('Total liabilities (B)',l,true);row('Net worth (A - B)',a-l,true);D.y-=8;
    par(`On the basis of our examination and the information and explanations given to us, we certify that the net worth of ${k.n} as at ${fd(c.asOf)} is Rs. ${n(a-l)} (${amtWords(a-l)}).`)}
  else{par(`On the basis of the audited financial statements and books of account of ${k.n} (${id}) produced before us, we certify the turnover for the following years. This certificate is issued on request for: ${c.purpose}.`);c.years.forEach(r=>row(...r));D.y-=8}
  D.need(110);D.y-=14;[['For '+FIRM.n+', Chartered Accountants',true],['Firm registration no.: '+FIRM.frn],[''],[''],[c.sig+', Partner',true],['Membership no.: '+c.mem],['UDIN: '+c.udin,true],['Place: '+FIRM.city]].forEach(([t,b])=>{if(t)D.text(M,D.y,t,10,b);D.y-=14});
  return D.blob()}

/* ---------- admin: due date updates ---------- */
staffDues=()=>{const ok=t=>t&&(Date.now()-new Date(t))<3*36e5;
  return page_('Due date updates','Automatic. Extensions are read from official notifications and applied to the calendar and to client tasks without anyone approving them.',`
  <div class="dbox" style="overflow-wrap:anywhere"><h3>Sources, read every hour</h3><table class="stack"><thead><tr><th>Source</th><th>Covers</th><th>Last read</th></tr></thead><tbody>${A.sources.map(s=>`<tr><td><b>${esc(s.n)}</b><br><a class="small" href="${esc(s.u)}" target="_blank" rel="noopener">${esc(new URL(s.u).hostname)}</a></td><td class="small">${esc(s.cov)}</td><td>${ok(s.ok)&&!s.err?`<span class="badge ok">${when(s.ok)}</span>`:`<span class="badge v">${s.ok?'Not since '+when(s.ok):'Not read yet'}</span>${s.err?`<br><span class="small od">${esc(s.err)}</span>`:''}`}</td></tr>`).join('')}</tbody></table>${A.sources.some(s=>s.err)?'<p class="small od" style="margin-top:10px">Sources marked "Not" cannot be read right now, so their extensions will not appear on their own. A partner can change the page address in Settings.</p>':''}</div>
  <div class="dbox"><h3>Changes applied</h3>${A.extAll.length?`<table class="stack"><thead><tr><th>Applied</th><th>Filing</th><th>Due date</th><th>Covers</th><th>Source</th><th></th></tr></thead><tbody>${A.extAll.slice().reverse().map(e=>`<tr><td>${when(e.at)}</td><td>${esc(e.t)}</td><td>${extFrom(e)} → <b>${fd(e.nd)}</b>${e.on?'':' <span class="badge">undone</span>'}</td><td>${esc(e.cov)}</td><td>${esc(e.src)}<br><span class="small mut">${esc(e.no)}</span></td><td>${act('extension/undo',{id:e.id},e.on?'Undo':'Put back')}</td></tr>`).join('')}</tbody></table>`:'<p class="mut" style="margin:0">No extensions applied yet.</p>'}</div>
  <div class="dbox"><h3>Checks before a date changes</h3><ul class="small" style="margin:0;padding-left:18px;line-height:1.7"><li>Only pages on official .gov.in and .nic.in websites are read.</li><li>A date moves only when the notice names one filing period and one new date, and only to a later date.</li><li>A notice that is unclear, or covers only some districts or taxpayers, changes nothing and is emailed to you.</li><li>State-wise extensions change the date only for clients in those states.</li><li>Every change is listed here with Undo, and clients with that filing get an email.</li></ul></div>`,'<a class="btn" href="#calendar">Open calendar</a>')};

/* ---------- pages, menu and buttons ---------- */
const PFX0=PFX;PFX=h=>h==='staff-queries'?staffQueries():h.startsWith('staff-client-')?staffClient(h.slice(13)):h.startsWith('staff-task-')?staffTask(h.slice(11)):h.startsWith('setpw-')?setPw(h.slice(6)):PFX0(h);
const header0=header;header=h=>{header0(h);const t=isStaff()?['#staff','Admin workspace']:isClient()?['#portal','My portal']:null;
  if(t){const l=$('#hdr .hl');if(l)l.outerHTML=`<a class="btn pri hl" href="${t[0]}">${t[1]}</a>`}
  if(h.startsWith('staff')&&A.role==='partner')$('#hdr .nav').lastElementChild.insertAdjacentHTML('beforebegin','<a href="/manage/">Settings</a>')};
const route0=route;route=anim=>{const h=location.hash.slice(1),go=x=>history.replaceState(null,'','#'+x);
  if(h==='admin'&&VIEW!=='admin')adminView();
  if(/^(staff|tally)/.test(h)&&!isStaff()){if(!isClient())adminView();go(isClient()?'portal':'admin')}
  else if(/^(portal|inv-)/.test(h)&&!isClient())go(isStaff()?'staff':'login');
  else if((h==='login'||h==='admin')&&A.role)go(isStaff()?'staff':'portal');
  route0(anim)};
const stop=e=>{e.preventDefault();e.stopImmediatePropagation()};
document.addEventListener('click',async e=>{const t=e.target.closest('button,a');if(!t)return;const d=t.dataset;
  if(d.signout!==undefined){stop(e);await api('logout');LS={step:'login'};location.hash='home';rer();toast('You are signed out')}
  else if(d.lstep){stop(e);LS={step:d.lstep,adm:d.adm?d.adm==='1':undefined};rer()}
  else if(d.do){stop(e);if(d.ask&&!confirm(d.ask))return;run(t,d.do,JSON.parse(d.x),d.ok)}
  else if(d.jump){stop(e);document.getElementById(d.jump).scrollIntoView({behavior:RM?'auto':'smooth'})}
  else if(d.next){stop(e);const k=TASKS.find(x=>x.id===+d.next),j=await run(t,'task/save',{id:k.id,next:1},j=>k.s+' for '+cname(k.c)+' moved to '+j.st);if(j.error&&/Open the task|approved this yet/.test(j.error))location.hash='staff-task-'+k.id}
  else if(t.id==='gen'){stop(e);run(t,'task/month',{},j=>j.made?`${j.made} tasks created for ${j.month}`:'Nothing to create. Add monthly work on each client\'s page.')}
  else if(d.qf){stop(e);qf=d.qf;rer()}
  else if(d.oq){stop(e);oq=oq===d.oq?null:d.oq;rer()}
  else if(d.inv){stop(e);nfReset();const p=partyOf(d.inv),o=ORDERS.find(o=>o.no===d.ord);Object.assign(nf,{c:d.inv,reg:!!p.gstin,name:p.name,gstin:p.gstin,addr:p.addr,pos:p.pos,email:p.email});if(o){nf.order=o.no;nf.lines=[{d:`${o.sn}, ${o.term}`,sac:'9982',amt:o.fee}]}location.hash='staff-gst-new'}
  else if(d.back){stop(e);const n=prompt('What is wrong with this file? The client will see this.');if(n)run(t,'document/check',{id:+d.back,note:n},'Sent back to the client')}
  else if(d.mailbill){stop(e);t.disabled=true;const j=await api('bill/send',{no:d.mailbill,pdf:await b64(docPdf(docBy(d.mailbill)))});t.disabled=false;toast(j.error||'Emailed to '+j.to)}
  else if(d.certpdf){stop(e);const c=CERTS.find(c=>c.id===d.certpdf);download(certPdf(c),c.t.replace(/ /g,'-')+'-'+c.udin+'.pdf')}
  else if(d.ok&&!d.do){stop(e);confirmM([ST.find(s=>s.id===d.ok)],t)}
  else if(t.id==='okall'){stop(e);confirmM(ST.filter(s=>s.m&&!s.m.ok),t)}
  else if(d.no){stop(e);const s=ST.find(s=>s.id===d.no);rejected.add(s.id+s.m.b);s.m=null;rer()}
  else if(t.id==='rerun'){stop(e);rejected.clear();autoMatch();toast('Auto-match finished');rer()}
  else if(d.unmatch){stop(e);run(t,'recon/undo',{s:d.unmatch},'Match undone')}
  else if(d.mk){stop(e);const n=prompt('What is this entry?','Bank charges');if(n)run(t,'recon/voucher',{s:d.mk,party:n},'Voucher drafted and matched')}
  else if(d.appr!==undefined){stop(e);run(t,'cert/approve',{id:certSel},'Approved. Enter the UDIN to issue it.')}
  else if(d.issue!==undefined){stop(e);const j=await api('cert/issue',{id:certSel,udin:$('#udin').value});if(j.error){$('#h-u').textContent=j.error;$('#h-u').className='hint bad'}else{toast('Certificate issued and locked');rer()}}
},true);
const confirmM=(L,b)=>run(b,'recon/confirm',{id:recId,pairs:L.map(s=>({s:s.id,b:s.m.b,how:s.m.how,sc:s.m.sc}))},'Matches confirmed');
document.addEventListener('submit',e=>{const f=e.target;
  if(f.dataset.api){stop(e);if(f.dataset.api==='login'){LS={step:'login',adm:JSON.parse(f.dataset.x).admin,email:f.elements.email.value.trim()}}sendForm(f)}
  else if(f.id==='addc'){stop(e);if(!checkClient()){toast('Fix the highlighted fields first');return}
    const v=i=>$('#c-'+i).value;api('client/new',{n:v('n'),e:v('e'),pan:v('p'),gst:v('g'),id:v('i'),email:v('em'),ph:v('ph'),addr:v('ad'),pos:v('st'),m:v('m')}).then(j=>j.error?toast(j.error):DONE['client/new'](j))}
},true);
document.addEventListener('change',async e=>{const t=e.target,d=t.dataset;
  if((d.send||d.give)&&t.files[0]){stop(e);const f=new FormData();f.append('file',t.files[0]);if(d.send)f.append('id',d.send);else{const n=prompt('Name the client will see',t.files[0].name);if(!n){t.value='';return}f.append('c',d.give);f.append('name',n)}
    t.disabled=true;toast('Uploading…');const j=await api('upload',null,f);t.disabled=false;toast(j.error||'Uploaded');if(!j.error)rer()}
  else if(d.qset){stop(e);run(null,'query/update',{ref:d.ref,[d.qset]:t.value})}
  else if(d.ost){stop(e);run(null,'order/status',{no:d.ost,st:t.value})}
  else if(t.id==='recsel'){stop(e);recId=+t.value;load(A);rer()}
  else if(d.rule!==undefined&&t.value){const [day,s]=t.value.split('|'),f=t.form.elements,p=new Date(pd(day).getFullYear(),pd(day).getMonth()-1,1);f.due.value=day;f.s.value=s.replace(/ (for|\().*$/,'');if(!f.per.value)f.per.value=MON[p.getMonth()]+' '+p.getFullYear()}
  else if(d.osvc!==undefined){const s=SV.find(s=>s.id===t.value),p=s.plans&&s.plans[0],f=t.form.elements;f.plan.value=p?p.n:'Standard';f.fee.value=p?p.p:s.price;f.per.value=p?p.b:s.per;f.scope.value=p?p.i.join('\n'):''}
},true);
load(A);
