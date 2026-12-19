const DEMO = {"format": "lebnet-viewer-v1", "community": "Sample Community (fictional)", "filename": "Fictional demonstration", "members": [{"id": "DEMO-001", "name": "Demo Member", "url": null, "status": "Fetched"}, {"id": "DEMO-002", "name": "Fictional Pending Member", "url": null, "status": "No LinkedIn URL"}], "profiles": {"DEMO-001": {"source": null, "provider": "Fictional demonstration", "provider_id": "DEMO-001", "provider_updated_at": null, "name": "Demo Member", "aliases": [], "summary": "This fictional profile demonstrates the application without exposing actual member information.", "headline": "Software Engineer | Fictional demonstration", "location": "Example City", "languages": [], "certifications": [], "provider_experience_months": null, "skills": ["Python", "SQL", "Data Analysis"], "inferred_skills": [], "skills_note": "Fictional demonstration skills; not collected from LinkedIn.", "industries": ["Software Development", "IT Services"], "experience": [{"organization": "Example Technology", "position": "Software Engineer", "industry": "Software Development", "job_function": null, "from": "2020-07", "to": "2024-06", "description": null, "location": null, "duration_months_provider": null}, {"organization": "Example Services", "position": "Junior Developer", "industry": "IT Services", "job_function": null, "from": "2018-06", "to": "2020-06", "description": null, "location": null, "duration_months_provider": null}], "education": [{"school": "Example University", "degree": "Bachelor of Science", "field": "Computer Science", "from": "2014-09", "to": "2018-05", "description": null, "activities": null}], "experience_duration": {"known_months": 73, "estimated_months": 73, "missing_date_records": 0, "approximate_records": 0, "record_count": 2, "as_of": "2026-12-14"}, "education_duration": {"known_months": 45, "estimated_months": 45, "missing_date_records": 0, "approximate_records": 0, "record_count": 1, "as_of": "2026-12-14"}, "years_category": "Between 5 and 10 years", "experience_complete": true, "approved": false}}};
const $=id=>document.getElementById(id);
function esc(x){return String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function safeUrl(x){try{const u=new URL(x);return u.protocol==='https:'?u.href:''}catch{return ''}}
function initials(x){return String(x||'?').split(/\s+/).filter(Boolean).slice(0,2).map(x=>x[0].toUpperCase()).join('')}
function badge(t,cls=''){return '<span class="badge '+cls+'">'+esc(t)+'</span>'}
function duration(d){let n=d?.estimated_months;return n==null?'Unknown':Math.floor(n/12)+'y '+n%12+'m'}
function present(v){return v==null||v===''?'Unknown':String(v)}
function chips(arr,gray=false){return arr?.length?'<div class="skills">'+arr.map(x=>'<span class="chip '+(gray?'gray':'')+'">'+esc(x)+'</span>').join('')+'</div>':'<p class="subtle">Not available in the API response.</p>'}
let app={members:[],fetched:0,total:0,links:0,hasWorkbook:false,running:false,message:'Ready'},selected=null,profile=null,tab='overview',roleFilter='all',skillQuery='',loading=false,localProfiles={};
function isSaved(m){return m?.status==='Fetched'||m?.status==='Restored from Excel'}
function completedCount(){return app.completed??app.fetched??0}
function renderSidebar(){$('total').textContent=app.total;$('fetched').textContent=completedCount();$('progressBar').style.width=(app.total?100*completedCount()/app.total:0)+'%';$('coverage').textContent=completedCount()+' / '+app.total+' saved ('+app.fetched+' full · '+(app.restored||0)+' Excel) · '+app.links+' LinkedIn URLs';$('sourceLabel').textContent=app.community||'No community selected';let q=$('memberSearch').value.toLowerCase(),f=$('memberFilter').value;const filtered=app.members.filter(m=>(m.name+' '+m.id).toLowerCase().includes(q)&&(f==='all'||(f==='fetched'?isSaved(m):!isSaved(m))));$('members').innerHTML=filtered.map(m=>'<button class="member '+(m.id===selected?'selected':'')+'" data-member="'+esc(m.id)+'"><span class="avatar">'+esc(initials(m.name))+'</span><span><span class="member-name">'+esc(m.name)+'</span><span class="member-info">'+esc(m.status)+(LebNetManual.hasReview(currentManualReviews().get(m.id))||currentReviews().has(m.id)?' · Reviewed':'')+' · '+esc(m.id)+'</span></span></button>').join('')||'<div class="empty">No matching members</div>';document.querySelectorAll('[data-member]').forEach(b=>b.onclick=()=>choose(b.dataset.member))}
function choose(id,reset=true){selected=id;renderSidebar();if(reset){tab=localProfiles[id]?'overview':'manual';roleFilter='all';skillQuery='';manualSelection={}}renderProfile()}
function stat(label,value,note){return '<div class="stat"><div class="section-label">'+esc(label)+'</div><strong>'+esc(value)+'</strong><small>'+esc(note)+'</small></div>'}
function coverage(d){const n=d?.record_count||0,missing=d?.missing_date_records||0,approx=d?.approximate_records||0,exact=Math.max(0,n-missing-approx);return '<div class="coverage" aria-label="Date coverage"><span style="width:'+(n?100*exact/n:0)+'%;background:#23936b"></span><span style="width:'+(n?100*approx/n:0)+'%;background:#d9ac53"></span><span style="width:'+(n?100*missing/n:0)+'%;background:#cdd7df"></span></div><div class="subtle">'+exact+' precise · '+approx+' approximate · '+missing+' missing</div>'}
function row(k,v){return '<div class="line-row"><span>'+esc(k)+'</span><b>'+esc(v??'Unknown')+'</b></div>'}
function renderProfile(){let m=app.members.find(x=>x.id===selected);if(!m){$('profile').innerHTML='<div class="card empty"><b>No member selected</b><p>Open a community data JSON file or load the fictional demonstration.</p></div>';return}const sourceProfile=localProfiles[selected];let p=profile=LebNetManual.effectiveProfile(sourceProfile,m,memberManual());
let exp=p.experience||[],edu=p.education||[],skills=p.inferred_skills||[],reported=p.skills||[],active=exp.filter(x=>x.to==='Present').length;let source=safeUrl(p.source);let tabs=[['overview','Overview'],['experience','Experience',exp.length],['education','Education',edu.length],['skills','Skills',currentReviews().has(selected)?currentReviews().get(selected).length:skills.length+reported.length],['manual','Manual review'],['quality','Data quality'],['source','Source JSON']];
$('profile').innerHTML='<section class="hero"><div class="hero-cover"></div><div class="hero-content"><div class="hero-row"><div class="avatar">'+esc(initials(p.name))+'</div><div class="hero-copy"><h2>'+esc(p.name)+'</h2><p>'+esc(p.headline||'Professional profile')+'</p></div>'+(source?'<a class="btn" target="_blank" rel="noopener noreferrer" href="'+esc(source)+'">LinkedIn ↗</a>':'')+'</div><div class="hero-details">'+badge(p.provider||'API DATA',sourceProfile?'ok':'warn')+(p.location?'<span>⌖ '+esc(p.location)+'</span>':'')+'<span>Provider ID: '+esc(p.provider_id||'Unavailable')+'</span>'+(app.hasWorkbook?'<span>Hivebrite ID: '+esc(m.id)+'</span>':'')+'<span>Updated '+esc(String(p.provider_updated_at||'Unknown').slice(0,10))+'</span></div></div></section><div class="stats">'+stat('Total experience',duration(p.experience_duration),p.experience_duration?.manual_recalculated?(p.experience_duration.missing_date_records?'Known months · incomplete dates':'Recalculated known months'):p.excel_restored?'Full history not in Excel':'Non-overlapping calendar months')+stat(p.excel_restored?'Saved latest job':'Career history',exp.length+' roles',p.excel_restored?'Excel only':active+' marked active')+stat(p.excel_restored?'Saved latest education':'Education',edu.length+' entries',duration(p.education_duration)==='Unknown'?'Duration unavailable':duration(p.education_duration)+(p.education_duration?.manual_recalculated?' known':' estimated'))+stat('Skills',currentReviews().has(selected)?currentReviews().get(selected).length:skills.length+reported.length,currentReviews().has(selected)?'Manually confirmed':skills.length+' inferred · '+reported.length+' reported')+'</div><nav class="tabs" aria-label="Profile views">'+tabs.map(([id,name,count])=>'<button class="tab '+(id===tab?'active':'')+'" data-tab="'+id+'">'+name+(count!=null?' <span>'+count+'</span>':'')+'</button>').join('')+'</nav><div id="tabContent"></div>';document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;renderProfile()});renderTab(p)}
function renderTab(p){const exp=p.experience||[],edu=p.education||[],skills=p.inferred_skills||[],reported=p.skills||[],el=$('tabContent');if(!el)return;if(tab==='manual'){renderManualReview(el);return;}let content='';
if(tab==='overview'){content='<div class="columns"><div><article class="card"><h3>About</h3><p>'+esc(p.summary||'No summary available.')+'</p></article><article class="card"><div class="cards-row"><h3>Career highlights</h3><button class="secondary" data-go="experience">View all '+exp.length+' roles</button></div><div class="timeline">'+exp.slice(0,3).map(job).join('')+'</div></article><article class="card"><div class="cards-row"><h3>Education</h3><button class="secondary" data-go="education">View education</button></div><div class="timeline">'+edu.slice(0,3).map(school).join('')+'</div></article></div><div><article class="card"><h3>Profile information</h3>'+row('Experience category',p.years_category||'Needs review')+row('Location',p.location)+row('Education duration',duration(p.education_duration))+row('Data provider',p.provider)+'</article><article class="card"><h3>Industries</h3>'+chips(p.industries)+'</article><article class="card"><h3>Skills for review</h3>'+chips((currentReviews().get(selected)||reported).slice(0,12),!currentReviews().has(selected))+'<p class="subtle" style="margin-top:10px">'+esc(p.skills_note||"Review provider skills before importing.")+'</p><button class="secondary" data-go="skills">View all skills</button></article><article class="card"><h3>Languages</h3>'+((p.languages||[]).map(x=>row(x.language,x.proficiency||'Not specified')).join('')||'<p class="subtle">Not available.</p>')+'</article></div></div>'}
else if(tab==='experience'){let list=exp.filter(x=>roleFilter==='all'||(roleFilter==='active'?x.to==='Present':x.to!=='Present'));content='<article class="card"><div class="cards-row"><div><h3>Career timeline</h3><div class="subtle">'+exp.length+' records · source and confirmed manual entries</div></div><select id="roleFilter" class="filter" style="width:auto"><option value="all">All roles</option><option value="active">Active roles</option><option value="past">Other roles</option></select></div><hr class="divider"><div class="timeline">'+list.map(job).join('')+'</div></article>'}
else if(tab==='education'){content='<article class="card"><div class="cards-row"><div><h3>Education history</h3><p class="subtle">'+edu.length+' education records</p></div>'+badge('Total: '+duration(p.education_duration),p.education_duration?.estimated_months==null?'warn':'ok')+'</div><hr class="divider"><div class="timeline">'+edu.map(school).join('')+'</div>'+(p.education_duration?.missing_date_records?'<div class="metric-note">Some or all education dates are unavailable; an exact total cannot be calculated.</div>':'')+'</article>'}
else if(tab==='skills'){let q=skillQuery.toLowerCase();content='<article class="card"><div class="cards-row"><h3>Professional skills</h3><div class="search skills-search"><span>⌕</span><input id="skillSearch" placeholder="Find a skill" value="'+esc(skillQuery)+'"></div></div>'+skillAuditPanel(p)+'<h4>'+esc(LebNetExport.skillAudit(p).source||'Provider-reported skills')+' ('+reported.length+')</h4><div id="reportedSkills">'+chips(reported.filter(x=>x.toLowerCase().includes(q)))+'</div><hr class="divider"><h4>Provider-inferred skills ('+skills.length+')</h4><p class="subtle">Inferred skills are not confirmed LinkedIn profile skills.</p><div id="inferredSkills">'+chips(skills.filter(x=>x.toLowerCase().includes(q)),true)+'</div></article>'+relatedSkillPanel(p)+skillReviewCard(p)}
else if(tab==='quality'){content='<div class="columns"><article class="card"><h3>Experience coverage</h3>'+row('Calculated estimated total',duration(p.experience_duration))+row('Source-provider total',p.provider_experience_months==null?'Unknown':p.provider_experience_months+' months')+row('As of',p.experience_duration?.as_of)+coverage(p.experience_duration)+'<p>Concurrent employment periods are merged. Source year-only dates may use January as an estimate; after manual edits, only complete month/year records count. Unknown dates are excluded.</p></article><article class="card"><h3>Education coverage</h3>'+row('Calculated total',duration(p.education_duration))+coverage(p.education_duration)+'<p>Source year-only education dates may be approximate; after manual edits, only complete month/year records count. Missing dates are not treated as zero.</p></article></div><article class="card"><h3>Export review</h3><p>Validate the member identity, inferred skills, incomplete dates, and the organization industry taxonomy before uploading to Hivebrite. The review report retains all source histories and excludes incomplete latest employment or education entries from its Hivebrite-shaped worksheet. The community export updates only confirmed skills and eligible manual fields in your original Hivebrite workbook; all other fields stay unchanged.</p></article>'}
else{content='<article class="card"><div class="cards-row"><div><h3>Normalized source data</h3><p class="subtle">Only professional fields needed for this dashboard and export are retained.</p></div><button id="copyJson" class="secondary">Copy JSON</button></div><pre class="raw">'+esc(JSON.stringify(localProfiles[selected]||null,null,2))+'</pre></article>'}
el.innerHTML=(!localProfiles[selected]?'<article class="card"><b>No saved API profile</b><p>You can add information and confirm it without an API result.</p><button class="secondary" data-go="manual">Add data manually</button></article>':'')+(['overview','experience','education'].includes(tab)?'<article class="card manual-shortcut"><div class="cards-row"><div><b>Missing or incorrect information?</b><p class="subtle">Add missing records or correct dates and fields.</p></div><button class="secondary" data-go="manual">Review / add manually</button></div></article>':'')+(p.excel_restored?'<div class="card"><b>Restored from saved Excel</b><p>Partial Excel restoration. Only exported fields are available; full work and education histories, exact durations and provider identity details require the original JSON or local database.</p></div>':'')+content;document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>{tab=b.dataset.go;renderProfile()});if($('roleFilter')){$('roleFilter').value=roleFilter;$('roleFilter').onchange=e=>{roleFilter=e.target.value;renderTab(p)}}if($('skillSearch'))$('skillSearch').oninput=e=>{skillQuery=e.target.value;let q=skillQuery.toLowerCase();$('reportedSkills').innerHTML=chips(reported.filter(x=>x.toLowerCase().includes(q)));$('inferredSkills').innerHTML=chips(skills.filter(x=>x.toLowerCase().includes(q)),true)};if($('reviewSkillInput'))bindSkillReview(p);if($('copyJson'))$('copyJson').onclick=async()=>{try{await navigator.clipboard.writeText(JSON.stringify(localProfiles[selected]||null,null,2));$('copyJson').textContent='Copied'}catch{setNotice('Clipboard unavailable. You can select the JSON manually.',true)}}}
function job(x){return '<div class="timeline-item"><h4>'+esc(x.position||'Unknown position')+(x.manual_confirmed?' '+badge('Manual confirmation','ok'):'')+(x.to==='Present'?badge('ACTIVE','ok'):'')+'</h4><div class="org">'+esc(x.organization||'Unknown organization')+'</div><div class="date">'+esc(present(x.from))+' — '+esc(present(x.to))+((!x.manual_confirmed&&LebNetExport.recordGate(x,true,profile?.excel_restored).startsWith('Needs review:')||x.manual_confirmed&&(!x.from||!x.to))?' '+badge('Needs date / record review','warn'):'')+(x.duration_months_provider!=null?' · '+esc(x.duration_months_provider)+' months (provider)':'')+'</div>'+(x.industry?badge(x.industry):'')+(x.location?'<div class="subtle">'+esc(x.location)+'</div>':'')+(x.description?'<p>'+esc(x.description)+'</p>':'')+'</div>'}
function school(x){return '<div class="timeline-item"><h4>'+esc(x.school||'Unknown institution')+(x.manual_confirmed?' '+badge('Manual confirmation','ok'):'')+'</h4><div class="org">'+esc(x.degree||'Degree not specified')+'</div><div class="date">'+esc(present(x.from))+' — '+esc(present(x.to))+((!x.manual_confirmed&&LebNetExport.recordGate(x,false,profile?.excel_restored).startsWith('Needs review:')||x.manual_confirmed&&(!x.from||!x.to))?' '+badge('Needs date / record review','warn'):'')+'</div>'+(x.field?'<p>'+esc(x.field)+'</p>':'')+(x.description?'<p>'+esc(x.description)+'</p>':'')+'</div>'}

const datasets = new Map();
let reviewByDataset=new WeakMap(),manualByDataset=new WeakMap(),manualSelection={},templateSelection=null,templateBusy=false;
function currentManualReviews(){const dataset=datasets.get(app.community);if(!dataset)return new Map();if(!manualByDataset.has(dataset))manualByDataset.set(dataset,new Map());return manualByDataset.get(dataset)}
function memberManual(){return currentManualReviews().get(selected)||LebNetManual.empty()}
function saveManual(review){const map=currentManualReviews();if(LebNetManual.hasReview(review))map.set(selected,review);else map.delete(selected);renderSidebar();renderProfile();}
function currentReviews(){const dataset=datasets.get(app.community);if(!dataset)return new Map();if(!reviewByDataset.has(dataset))reviewByDataset.set(dataset,new Map());return reviewByDataset.get(dataset)}
function setNotice(msg,err=false){$('noticeText').textContent=msg;$('notice').classList.toggle('error',err);$('noticeTag').textContent=err?'Action needed':'Browser-local data'}
function validate(d){
  if(!d || d.format!=='lebnet-viewer-v1' || typeof d.community!=='string' || !Array.isArray(d.members) || !d.profiles || typeof d.profiles!=='object' || Array.isArray(d.profiles)) throw Error('Select a community viewer JSON file generated by export_viewer.py.');
  if(d.members.length>100000)throw Error('Too many members in this file.');
  const ids=new Set();
  for(const m of d.members){
    if(!m || typeof m.id!=='string' || typeof m.name!=='string' || typeof m.status!=='string' || ids.has(m.id))throw Error('Invalid or duplicate member identity.');
    ids.add(m.id);
  }
  for(const [id,p] of Object.entries(d.profiles)){
    if(!ids.has(id)||!p||typeof p.name!=='string')throw Error('Invalid saved profile identity.');
    for(const key of ['experience','education','languages','certifications']){
      if(p[key]!=null && (!Array.isArray(p[key])||p[key].some(x=>!x||typeof x!=='object')))throw Error('Invalid profile history.');
    }
    for(const key of ['skills','inferred_skills','industries']){
      if(p[key]!=null&&(!Array.isArray(p[key])||p[key].some(x=>typeof x!=='string')))throw Error('Invalid skills or industries.');
    }
  }
  return d;
}
function updateSelect(){
  const select=$('communitySelect');select.replaceChildren();
  for(const name of datasets.keys()){const option=document.createElement('option');option.value=name;option.textContent=name;select.append(option)}
}
function openDataset(name){
  const d=datasets.get(name);if(!d)return;
  localProfiles=Object.assign(Object.create(null),d.profiles);
  app={community:d.community,filename:d.filename,hasWorkbook:true,members:d.members.map(m=>({...m,status:localProfiles[m.id]?(localProfiles[m.id].excel_restored?'Restored from Excel':'Fetched'):['Fetched','Restored from Excel'].includes(m.status)?'No saved profile':m.status})),total:d.members.length,links:d.members.filter(m=>Boolean(m.url)).length,fetched:Object.values(localProfiles).filter(p=>!p.excel_restored).length,restored:Object.values(localProfiles).filter(p=>p.excel_restored).length,completed:Object.keys(localProfiles).length};
  $('exportBtn').disabled=$('reviewExportBtn').disabled=templateBusy||!d.members.length;$('detailExportBtn').disabled=!d.members.length;$('communitySelect').value=name;$('workspaceTitle').textContent=d.community;$('workspaceSubtitle').textContent=d.filename||'Saved community profile data';$('memberSearch').value='';$('memberFilter').value='all';
  setNotice(name===DEMO.community?'Fictional demonstration · Open community data to review your real saved records.':'Opened private community data · '+app.completed+' saved profiles · No records sent to a server.');
  choose(app.members.find(isSaved)?.id||app.members[0]?.id||null);
}
$('memberSearch').oninput=renderSidebar;$('memberFilter').onchange=renderSidebar;
$('communitySelect').onchange=e=>openDataset(e.target.value);
$('importBtn').onclick=()=>$('datasetInput').click();
$('datasetInput').onchange=async e=>{
  let latest=null;
  try{
    for(const f of e.target.files){
      if(f.size>60*1024*1024)throw Error('File too large (maximum 60 MB).');
      const d=validate(JSON.parse(await f.text()));
      datasets.set(d.community,d);latest=d.community;
    }
    if(latest){updateSelect();openDataset(latest);}
  }catch(err){setNotice('Could not open data: '+err.message,true);}
  finally{e.target.value='';}
};
function skillAuditPanel(p){
  const a=LebNetExport.skillAudit(localProfiles[selected]);
  return '<p>'+badge(a.label,a.matched?'ok':'warn')+(a.expected!=null?' · API section total: '+esc(a.expected):'')+(a.returned!=null?' · Returned: '+esc(a.returned):'')+'</p>';
}
function relatedSkillPanel(p){
  const groups=LebNetExport.relatedSkillGroups(p).filter(([,values])=>values.length);
  return groups.length?'<article class="card"><h3>Related skills (not added to main list)</h3>'+groups.map(([label,values])=>'<h4>'+esc(label)+'</h4>'+chips(values,true)).join('<hr class="divider">')+'</article>':'';
}
function skillReviewCard(p){
  const reviews=currentReviews(), checked=reviews.get(selected);
  return '<article class="card"><div class="cards-row"><h3>Verify skills before export</h3>'+badge(checked?'Reviewed':'Needs review',checked?'ok':'warn')+'</div><p>Compare the member’s current LinkedIn Skills section with the provider results. Paste the confirmed list (one skill per line or copied Markdown). Only the confirmed list is exported to the Hivebrite skills column. All extracted skills remain in the separate audit report (not for Hivebrite import).</p><label class="review-label" for="reviewSkillInput">Verified skills</label><textarea id="reviewSkillInput" rows="6" placeholder="Paste verified skills here…">'+esc(checked?.join('\n')||'')+'</textarea><div class="review-actions"><button id="seedSkills" class="secondary">Start with reported skills</button><button id="confirmSkills" class="primary">Confirm reviewed skills</button>'+(checked?'<button id="resetSkills" class="plain">Reset review</button>':'')+'</div><p class="subtle">Review selections remain in this tab until you clear data or refresh. The source data is never modified.</p></article>';
}
function bindSkillReview(p){
  const id=selected, reviews=currentReviews();
  $('seedSkills').onclick=()=>$('reviewSkillInput').value=LebNetExport.uniqueSkills(p.skills).join('\n');
  $('confirmSkills').onclick=()=>{
    const result=LebNetExport.parseSkills($('reviewSkillInput').value);
    if(!result.length){setNotice('Enter at least one verified skill before confirming.',true);return;}
    reviews.set(id,result);renderSidebar();renderProfile();setNotice('Saved '+result.length+' reviewed skills for this member in the current tab.');
  };
  if($('resetSkills'))$('resetSkills').onclick=()=>{reviews.delete(id);renderSidebar();renderProfile();setNotice('Skill review reset. Extracted source skills are unchanged.');};
}
let pendingExport=null;
function exportEligible(member,reviews,manuals,kind){
  return LebNetExport.uniqueSkills(reviews.get(member.id)).length>0||(kind==='detail'?LebNetManual.hasReview(manuals.get(member.id)):LebNetManual.templateFields(manuals.get(member.id)).size>0);
}
function validRowCount(){
  const raw=$('exportRowCount').value,n=Number(raw),max=pendingExport?.eligible.length||0;
  return /^\d+$/.test(raw)&&Number.isSafeInteger(n)&&n>=1&&n<=max?n:null;
}
function updateScopeCount(){
  const count=validRowCount(),btn=$('exportLimitedBtn');btn.disabled=count===null;
  btn.textContent=count===null?'Export selected number':'Export '+count+' reviewed member'+(count===1?'':'s');
}
function openExportScope(kind){
  const dataset=datasets.get(app.community);if(!dataset?.members.length||templateBusy)return;
  const reviews=new Map(currentReviews()),manuals=new Map(currentManualReviews()),members=app.members.slice();
  const eligible=members.filter(m=>exportEligible(m,reviews,manuals,kind));
  if(kind!=='detail'&&!eligible.length){setNotice('Confirm skills or an exportable manual field before exporting. History-only entries can be downloaded in the separate audit report.',true);return;}
  pendingExport={kind,dataset,members,reviews,manuals,eligible};
  $('exportScopeTitle').textContent=kind==='reviewed'?'Export reviewed members to Hivebrite':kind==='template'?'Export community to Hivebrite':'Download audit report (not for import)';
  const summary=members.length+' community members · '+eligible.length+' reviewed and eligible for this export. ';
  $('exportScopeDescription').textContent=summary+(kind==='reviewed'?'Choose how many reviewed members to export, or export all reviewed members. You will select the original Hivebrite XLSX.':kind==='template'?'Choose a limited number of reviewed members, or export the entire community. You will select the original Hivebrite XLSX.':'This multi-sheet workbook is for internal review only. Do not upload it to Hivebrite.');
  $('exportRowCount').value='1';$('exportRowCount').max=String(Math.max(1,eligible.length));$('exportRowCount').disabled=!eligible.length;
  $('exportRowHint').textContent=eligible.length?'Choose an integer from 1 to '+eligible.length+'. Exports the first reviewed members in directory order, regardless of the sidebar filter. The header is not counted.':'Confirm a member before using a limited export.';
  $('exportAllBtn').textContent=kind==='reviewed'?'Export all '+eligible.length+' reviewed member'+(eligible.length===1?'':'s'):'Export all '+members.length+' members';
  updateScopeCount();$('exportScopeDialog').showModal();
}
function finishExportScope(all){
  const request=pendingExport;if(!request)return;
  const count=all?null:validRowCount();if(!all&&count===null){updateScopeCount();return;}
  pendingExport=null;$('exportScopeDialog').close();
  if(datasets.get(app.community)!==request.dataset){setNotice('Community changed. Please start the export again.',true);return;}
  const reviewedOnly=request.kind==='reviewed';
  const chosen=all?(reviewedOnly?request.eligible:request.members):request.eligible.slice(0,count);
  const chosenIds=new Set(chosen.map(m=>m.id));
  const reviews=new Map([...request.reviews].filter(([id])=>chosenIds.has(id))),manuals=new Map([...request.manuals].filter(([id])=>chosenIds.has(id)));
  const selection={...request,members:chosen,reviews,manuals,memberIds:all&&!reviewedOnly?null:chosen.map(m=>String(m.id).trim()),limited:!all||reviewedOnly};
  if(request.kind==='detail'){exportDetail(selection);return;}
  templateSelection=selection;
  setNotice('Choose the original full Hivebrite community XLSX (not a review or audit report). Exporting '+chosen.length+' members. Confirmed manual fields will be applied. '+(reviews.size?'Unreviewed skills will be blank.':'Existing skills will stay unchanged (no skills reviews in this export).')+' Your file stays on this device.');
  $('templateInput').click();
}
$('exportBtn').onclick=()=>openExportScope('template');
$('reviewExportBtn').onclick=()=>openExportScope('reviewed');
$('detailExportBtn').onclick=()=>openExportScope('detail');
$('exportRowCount').oninput=updateScopeCount;
$('exportLimitedBtn').onclick=()=>finishExportScope(false);
$('exportAllBtn').onclick=()=>finishExportScope(true);
$('exportCancelBtn').onclick=()=>{pendingExport=null;$('exportScopeDialog').close();};
$('exportScopeDialog').oncancel=()=>{pendingExport=null;};
function exportDetail(selection){
  const {dataset,members,reviews,manuals,limited}=selection,button=$('detailExportBtn');button.disabled=true;
  try{
    const subset={...dataset,members},sheets=LebNetExport.buildSheets(subset,reviews);
    const header=sheets[0].rows[0];for(const r of sheets[0].rows.slice(1))for(const [h,value] of LebNetManual.templateFields(manuals.get(r[0]))){const i=header.indexOf(h);if(i>=0)r[i]=value;}
    const notes=sheets.find(s=>s.name==='Read me');
    if(limited){const scope=notes.rows.find(r=>r[0]==='Scope');if(scope)scope[1]='Limited to the first '+members.length+' reviewed members in community directory order.';}
    if(manuals.size){sheets.push(LebNetManual.reviewSheet(subset,manuals));notes.rows.push(['Manual confirmations','Manually confirmed fields and records are in the Manual confirmations sheet. Only confirmed profile fields and one fully dated latest work/education record are mapped to the Hivebrite-shaped Sheet. Source history sheets remain unchanged.']);}
    const workbook=LebNetExport.makeWorkbook(sheets);
    const filename=(dataset.community.replace(/[^\p{L}\p{N}_-]+/gu,'_').slice(0,100)||'Community')+'_AUDIT_NOT_FOR_HIVEBRITE'+(limited?'_'+members.length+'_Members':'')+'.xlsx';
    downloadTemplate(workbook,filename);
    setNotice('Audit report downloaded (not for Hivebrite import): '+members.length+' members. Use Export reviewed members or Export community for the original single-sheet Hivebrite layout.');
  }catch(error){setNotice('Could not export Excel: '+error.message,true)}finally{button.disabled=false}
}
function downloadTemplate(bytes,filename){
  const blob=new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
  const url=URL.createObjectURL(blob),link=document.createElement('a');
  link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
$('templateInput').onchange=async e=>{
  const file=e.target.files[0],selection=templateSelection;
  e.target.value='';templateSelection=null;
  if(!file||!selection)return;
  const {dataset,reviews,manuals,memberIds,limited}=selection;
  if(datasets.get(app.community)!==dataset){setNotice('Community changed. Choose its original workbook again.',true);return;}
  templateBusy=true;$('exportBtn').disabled=$('reviewExportBtn').disabled=true;
  try{
    if(file.size>60*1024*1024)throw Error('Workbook exceeds the 60 MB limit.');
    const result=await LebNetTemplate.exportConfirmedSkills(new Uint8Array(await file.arrayBuffer()),dataset.members,reviews,manuals,{memberIds,requireSingleSheet:true});
    if(datasets.get(app.community)!==dataset)throw Error('Community changed during export. Please try again.');
    downloadTemplate(result.bytes,file.name.replace(/\.xlsx$/i,'')+(result.manualConfirmed?'_Confirmed_Data':'_Confirmed_Skills')+(limited?'_'+result.total+'_Members':'')+'.xlsx');
    setNotice('Community exported: '+result.total+' members; '+result.confirmed+' confirmed, '+(result.skillsApplied?(result.total-result.confirmed)+' unreviewed skills cells left blank':'existing skills unchanged')+'; '+result.manualConfirmed+' members with confirmed manual fields. Other fields preserved. Review blank-cell handling before importing into Hivebrite.');
  }catch(error){setNotice('Could not export community: '+error.message,true);}
  finally{templateBusy=false;$('exportBtn').disabled=$('reviewExportBtn').disabled=!datasets.get(app.community)?.members.length;}
};
function manualInput(id,label,value,kind='text'){
  const input=kind==='textarea'||kind==='list'?'<textarea id="'+id+'" rows="'+(kind==='textarea'?3:2)+'" maxlength="32767">'+esc(value)+'</textarea>':
    kind==='category'?'<select id="'+id+'"><option value="">Select verified category</option>'+LebNetManual.YEARS.map(y=>'<option'+(y===value?' selected':'')+'>'+esc(y)+'</option>').join('')+'</select>':
    '<input id="'+id+'" type="'+kind+'" value="'+esc(value)+'" maxlength="32767">';
  return '<div class="manual-input"><label for="'+id+'">'+esc(label)+'</label>'+input+'</div>';
}
function renderManualReview(el){
  const review=memberManual(),source=localProfiles[selected]||{};
  const fields=LebNetManual.FIELDS.map(([key,label,,kind])=>{
    const confirmed=Object.hasOwn(review.fields,key);
    let value=confirmed?review.fields[key]:source[key]||'';
    if(kind==='list')value=confirmed?value.split(', ').join('\n'):Array.isArray(value)?value.join('\n'):'';
    return '<div class="manual-field">'+manualInput('manual-field-'+key,label,value,kind)+'<div class="manual-field-actions">'+badge(confirmed?'Confirmed':'Not confirmed',confirmed?'ok':'')+'<button class="secondary" data-confirm-field="'+key+'">Confirm</button>'+(confirmed?'<button class="plain" data-reset-field="'+key+'">Reset</button>':'')+'</div></div>';
  }).join('');
  const sections=Object.entries(LebNetManual.SECTIONS).map(([section,spec])=>{
    const entries=review.records[section]||{},saved=Object.entries(entries);
    const sourceCount=Array.isArray(source[section])?source[section].length:0;
    return '<article class="card manual-record-card"><div class="cards-row"><h3>'+esc(spec.label)+'</h3>'+badge(saved.length+' manually confirmed',saved.length?'ok':'')+'</div><p class="subtle">'+sourceCount+' saved source records. '+(spec.dates?'Select an existing record to correct its dates, or add a new one. The Hivebrite template accepts only one latest record in this section.':'These entries appear in the review report; the original template has no matching columns.')+'</p><div id="manual-record-'+section+'"></div></article>';
  }).join('');
  el.innerHTML='<article class="card"><div class="cards-row"><div><h3>Manual profile review</h3><p>'+(!localProfiles[selected]?'No saved API profile. Add the missing details directly from a reliable source.':'Correct missing or inaccurate information without changing the original API profile.')+'</p></div><button class="secondary" id="manualSkills">Review skills</button></div><p class="subtle">Confirm each field or record before moving on. Only confirmed data is retained in this tab. Export the community before refreshing or closing it.</p></article><article class="card"><h3>Profile fields</h3><p class="subtle">Confirm only values you have verified. Leaving a field blank or unconfirmed keeps the original Excel value. '+(source.location?'Source location: '+esc(source.location):'')+'</p><div class="manual-fields">'+fields+'</div></article>'+sections;
  $('manualSkills').onclick=()=>{tab='skills';renderProfile()};
  el.querySelectorAll('[data-confirm-field]').forEach(b=>b.onclick=()=>{
    try{const key=b.dataset.confirmField;saveManual(LebNetManual.saveField(memberManual(),key,$('manual-field-'+key).value));setNotice('Manually confirmed '+LebNetManual.FIELDS.find(f=>f[0]===key)[1]+' for this member.');}
    catch(error){setNotice(error.message,true);}
  });
  el.querySelectorAll('[data-reset-field]').forEach(b=>b.onclick=()=>{saveManual(LebNetManual.removeField(memberManual(),b.dataset.resetField));setNotice('Manual field confirmation reset. Original data is unchanged.');});
  for(const section of Object.keys(LebNetManual.SECTIONS))renderManualRecordForm(section);
}
function renderManualRecordForm(section){
  const spec=LebNetManual.SECTIONS[section],review=memberManual(),entries=review.records[section]||{},source=localProfiles[selected]?.[section]||[],el=$('manual-record-'+section);
  const choices=[['new','Add new record'],...source.map((r,i)=>['s:'+i,LebNetManual.recordName(section,r)+(entries['s:'+i]?' — confirmed':' — source')]),...Object.entries(entries).filter(([k])=>k.startsWith('m:')).map(([k,e])=>[k,LebNetManual.recordName(section,e.value)+' — confirmed'])];
  let key=manualSelection[section]|| (source.length?'s:0':'new');if(!choices.some(c=>c[0]===key))key='new';manualSelection[section]=key;
  const saved=entries[key],raw=key.startsWith('s:')?source[Number(key.slice(2))]||{}:{},value=saved?.value||raw;
  const prefix='manual-'+section+'-';
  const fields=spec.fields.map(([k,label,kind])=>manualInput(prefix+k,label,value[k]||'',kind)).join('');
  const month=v=>LebNetExport.monthDate(v)?String(v).slice(0,7):'';
  const checked=saved?saved.latest:!Object.values(entries).some(e=>e.latest)&&(key==='s:0'||key==='new'&&!source.length);
  const dates=spec.dates?'<p class="subtle">Source dates: '+esc(present(raw.from))+' — '+esc(present(raw.to))+'</p><div class="manual-date-grid">'+manualInput(prefix+'from','Verified start month / year',month(value.from),'month')+manualInput(prefix+'to','Verified end month / year',month(value.to),'month')+'</div><label class="manual-check"><input type="checkbox" id="'+prefix+'ongoing"'+(saved?.value.to==='Present'?' checked':'')+'> Explicitly verified as ongoing / present</label><label class="manual-check"><input type="checkbox" id="'+prefix+'latest"'+(checked?' checked':'')+'> Use this as the latest '+esc(spec.label.toLowerCase())+' record in Hivebrite</label><p class="subtle">Latest records require a verified start and end month, or an explicitly ongoing end. Confirming a latest record replaces its corresponding Excel block; empty optional values in that block are cleared. Uncheck latest to retain incomplete or older records only in the detailed review report.</p>':'';
  el.innerHTML='<label class="review-label" for="'+prefix+'choice">Choose a record to edit</label><select id="'+prefix+'choice" class="manual-select">'+choices.map(([k,label])=>'<option value="'+esc(k)+'"'+(k===key?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select><div class="manual-record-fields">'+fields+'</div>'+dates+'<div class="review-actions"><button class="primary" id="'+prefix+'confirm">Confirm '+esc(spec.label.toLowerCase())+'</button>'+(saved?'<button class="plain" id="'+prefix+'reset">Reset confirmation</button>':'')+'</div>'+(saved?'<p class="subtle">'+badge(saved.latest?'Confirmed for Hivebrite':'Confirmed · review report','ok')+'</p>':'');
  $(prefix+'choice').onchange=e=>{manualSelection[section]=e.target.value;renderManualRecordForm(section)};
  if(spec.dates){
    const toggle=()=>{$(prefix+'to').disabled=$(prefix+'ongoing').checked;};
    $(prefix+'ongoing').onchange=toggle;toggle();
  }
  $(prefix+'confirm').onclick=()=>{
    const values=Object.fromEntries(spec.fields.map(([k])=>[k,$(prefix+k).value]));
    let latest=false;
    if(spec.dates){values.from=$(prefix+'from').value;values.to=$(prefix+'ongoing').checked?'Present':$(prefix+'to').value;latest=$(prefix+'latest').checked;}
    let id=key;if(id==='new'){let n=1;while(Object.hasOwn(entries,'m:'+n))n++;id='m:'+n;}
    try{const next=LebNetManual.saveRecord(memberManual(),section,id,values,latest);manualSelection[section]=id;saveManual(next);setNotice('Confirmed '+spec.label.toLowerCase()+' for this member'+(latest?' · ready for original-template export.':' · included in the review report.'));}
    catch(error){setNotice(error.message,true);}
  };
  if($(prefix+'reset'))$(prefix+'reset').onclick=()=>{if(key.startsWith('m:'))manualSelection[section]='new';saveManual(LebNetManual.removeRecord(memberManual(),section,key));setNotice('Manual record confirmation reset. Original data is unchanged.');};
}

function loadDemo(){datasets.set(DEMO.community,DEMO);updateSelect();openDataset(DEMO.community)}
$('demoBtn').onclick=loadDemo;
$('clearBtn').onclick=()=>{datasets.clear();reviewByDataset=new WeakMap();manualByDataset=new WeakMap();manualSelection={};localProfiles=Object.create(null);profile=null;loadDemo()};
loadDemo();
