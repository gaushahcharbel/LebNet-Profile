/* Browser-local XLSX export. No external library, network, or credentials. */
(function(root){
"use strict";
const HIVEBRITE_HEADERS = ["ID", "Previous identifier", "SSO identifier", "External ID", "Last name", "Maiden name", "Prefix Firstname", "First name", "Prefix name", "Suffix name", "Primary email", "Secondary email", "Complementary email", "Honorary title", "Gender", "Birth date", "Birth place", "Headline", "Summary", "Not blocked", "Preferred contact email", "Preferred contact address", "Skype", "BBM", "X profile URL", "Facebook profile URL", "Instagram profile URL", "LinkedIn profile url", "Website", "Deceased", "Deceased at", "Awards", "Personal mobile", "Work Mobile", "Landline personal", "Work landline", "Preferred phone number", "User has turned off all notifications and communications", "Language", "Timezone", "Admin comment", "Count of visits", "Last log in date", "Invitation email sent at", "Account activation date", "Creation date", "Updated at", "Last visited at", "User must pay to access to the network (uncheck to give a free access)", "SubNetworks:Title", "Resume:Link", "Nationalities:Code", "Privacy Settings:Share postal personal", "Privacy Settings:Share postal work", "Privacy Settings:Share personal mobile", "Privacy Settings:Share professional mobile", "Privacy Settings:Share personal landline", "Privacy Settings:Share professional landline", "Privacy Settings:Share email", "Privacy Settings:Share email 2", "Privacy Settings:Share email 3", "Privacy Settings:Share nationalities", "Privacy Settings:Share resume", "Privacy Settings:Private profile", "Privacy Settings:Opt out of directory", "Privacy Settings:Opt out of messaging", "Privacy Settings:Opt out of celebration", "Personnal Postal Address:Address line 1", "Personnal Postal Address:Address line 2", "Personnal Postal Address:Address line 3", "Personnal Postal Address:City", "Personnal Postal Address:State/Region/Province", "Personnal Postal Address:ZIP/Postal code", "Personnal Postal Address:Country", "Work Postal Address:Address 1", "Work Postal Address:Address 2", "Work Postal Address:Address 3", "Work Postal Address:City", "Work Postal Address:State/Province/Region", "Work Postal Address:ZIP/Postal code", "Work Postal Address:Country/Region", "Live Location:Address", "Live Location:ZIP/Postal code", "Live Location:City", "Live Location:State/Region/Province", "Live Location:Country", "Live Location:Country code", "Industries:Industries", "Last Job:Position", "Last Job:From", "Last Job:To", "Last Job:Company:Name", "Last Job:Job Function:Name", "Last Job:Industry:Name", "Notifications:New user opportunity that matches your industry and location", "Notifications:Get notifications for comments on your posts and posts you’ve commented on", "Notifications:Tagged in a Check-in post", "Notifications:Emailing campaign", "Notifications:Activity Digest", "Notifications:User Event Notification in your location", "Notifications:Forum post email", "Notifications:Tagged in a Live feed post", "Notifications:Tagged in a Trip post", "Notifications:Comments on your Projects", "Notifications:Direct messaging", "Notifications:Forum mention email", "Notifications:Comments in which you're @mentioned", "Notifications:Badge user email", "Notifications:Celebration email", "Notifications:Contact by phone", "Notifications:Contact by text message", "Notifications:Contact by post", "Last Education:Degree", "Last Education:From", "Last Education:To", "Last Education:School", "Last Education:Field of study", "Last Education:User can edit", "Longest active membership subscription:Id", "Longest active membership subscription:Type name", "Longest active membership subscription:Membership status", "Longest active membership subscription:Purchase method", "Longest active membership subscription:Amount", "Longest active membership subscription:Type periodicity", "Longest active membership subscription:Expires at", "Longest active membership subscription:Created at", "Longest active membership subscription:Recurring", "Longest active membership subscription:Notes", "Groups Member:Group Member", "Request to Join:Created on", "Role:Name", "Engagement Scoring:Current score", "_5ac4fabe_How_did_you_hear_of_LebNet", "_53c5310e_Please_describe_your_reasons_for_wishing_to_join_the_LebNet_community_", "_62da1fc8_Are_you_a_student_", "_7452d6fb_Number_of_years_of_experience", "_227dfd07_Number_of_years_of_experience", "_618a902e_Are_you_of_Lebanese_Descent_", "_a612efe7_Are_you_in_the_Tech_or_Biotech_Industry_", "_9e4e7850_Do_you_live_in_North_America__Canada__or_the_UK__", "_a8c5a993_Are_you_interested_in_mentoring_", "_1a0f88be_Areas_of_Expertise", "_e5916520_Skills"];
const SKILLS_FIELD = '_e5916520_Skills';
const YEARS_FIELD = '_227dfd07_Number_of_years_of_experience';
const JOB = {position:'Last Job:Position',organization:'Last Job:Company:Name',industry:'Last Job:Industry:Name',job_function:'Last Job:Job Function:Name',from:'Last Job:From',to:'Last Job:To'};
const EDU = {school:'Last Education:School',degree:'Last Education:Degree',field:'Last Education:Field of study',from:'Last Education:From',to:'Last Education:To'};
const list = x => Array.isArray(x) ? x : [];
function uniqueSkills(items){
  const seen=new Set(), result=[];
  for(const item of list(items)) { if(typeof item!=='string')continue;const value=item.trim();const key=value.normalize('NFKC').toLowerCase();if(value&&!seen.has(key)){seen.add(key);result.push(value);}}
  return result;
}
function parseSkills(text){
  const lines=String(text||'').split(/\r?\n/);
  // LinkedIn copied Markdown has bold skill headings and separate endorsement links.
  const headings=lines.map(line=>line.trim().match(/^\*\*([^*]+)\*\*$/)?.[1]).filter(Boolean);
  const input=headings.length?headings:lines.map(line=>line.trim().replace(/^[-*•]\s+/,'')).filter(line=>line&&!/^\[|^---+$|^https?:\/\/|^endorsed by\b|^\d+\+? endorsements?\b/i.test(line));
  return uniqueSkills(input.filter(line=>!/^skills$|^all skills$|^endorsements$/i.test(line)));
}
function monthDate(value){
  if(typeof value!=='string'||!/^\d{4}-(0[1-9]|1[0-2])(?:-(0[1-9]|[12]\d|3[01]))?$/.test(value)||value.startsWith('0000'))return '';
  if(value.length===7)return value+'-01';
  const [y,m,d]=value.split('-').map(Number), date=new Date(0);date.setUTCFullYear(y,m-1,d);
  return date.getUTCFullYear()===y&&date.getUTCMonth()===m-1&&date.getUTCDate()===d?value:'';
}
function dateStatus(value,allowPresent=false){
  if(value==='Present')return allowPresent?'Explicitly ongoing':'Ongoing status needs verification';
  if(monthDate(value))return 'Month and year available';
  if(/^\d{4}$/.test(String(value||'')))return 'Month missing';
  return 'Date unknown';
}
function recordGate(x,work,restored=false){
  if(!x)return 'No saved record';
  if(restored)return 'Needs review: restored Excel dates are not independently verified';
  if(work?!(x.organization&&x.position):!(x.school&&x.degree))return 'Needs review: incomplete record identity';
  const from=monthDate(x.from), to=monthDate(x.to);
  if(!from)return 'Needs review: start month/year missing or invalid';
  if(work&&x.to==='Present')return 'Ready: explicitly ongoing work';
  if(!to)return 'Needs review: end month/year missing or invalid';
  if(to.slice(0,7)<from.slice(0,7))return 'Needs review: end before start';
  return 'Ready: month/year available';
}
function sheet(name,headers){return {name,rows:[headers]};}
function skillAudit(p){
  if(!p)return {label:'No saved profile',source:'',expected:null,returned:null,matched:false};
  if(!String(p.provider||'').startsWith('HarvestAPI'))return {label:'Provider count not assessed',source:'Provider reported / historical',expected:null,returned:null,matched:false};
  const check=p.skills_check;
  if(!check||check.source!=='skills')return {label:'Legacy mixed skills — re-import raw API data',source:'Legacy mixed provider skills',expected:null,returned:null,matched:false};
  const labels={count_matches:'Provider count matches (not independently verified)',count_mismatch:'Provider count mismatch — needs review',count_unavailable:'Provider count unavailable — needs review',missing:'Skills section missing — needs review',invalid:'Invalid or duplicate skill entries — needs review'};
  return {label:labels[check.status]||'Needs review',source:'LinkedIn Skills section (provider-returned)',expected:check.provider_section_total??null,returned:check.returned_count??null,matched:check.status==='count_matches'};
}
function relatedSkillGroups(p){return [['Top skills (separate)',uniqueSkills(p?.related_skills?.top)],['Experience-associated skills',uniqueSkills(p?.related_skills?.experience)],['Education-associated skills',uniqueSkills(p?.related_skills?.education)]];}
function buildSheets(dataset,reviews=new Map()){
  const template=sheet('Sheet',HIVEBRITE_HEADERS);
  const members=sheet('Members',['ID','Full name','First name','Last name','LinkedIn profile URL','Saved status','Provider','Provider ID','Provider updated at','Source URL','Headline','Summary','Location','Industries','Experience category','Known work months','Estimated work months','Work records with missing dates','Work records with approximate dates','Work duration as of','Provider work months','Known education months','Estimated education months','Education records with missing dates','Education records with approximate dates','Education duration as of','Reported skills (unverified)','Inferred skills (unverified)','Reviewed skills','Skill review status','Skills source note','Latest job export status','Latest education export status','Full history available','Source profile approval','Skills extraction source','API skill coverage check','API section total','API returned count','Related top skills','Related experience skills','Related education skills']);
  const jobs=sheet('Experience',['ID','Full name','Source order','Organization','Position','Industry','Job function','Start (source)','End (source)','Start date status','End date status','Location','Description','Provider duration (months)','Record review status']);
  const education=sheet('Education',['ID','Full name','Source order','School','Degree','Field of study','Start (source)','End (source)','Start date status','End date status','Description','Activities','Record review status']);
  const skills=sheet('Skills',['ID','Full name','Skill','Source','Review status']);
  const languages=sheet('Languages',['ID','Full name','Language','Proficiency']);
  const certs=sheet('Certifications',['ID','Full name','Certification','Issuer']);
  const raw=sheet('Source data',['ID','Full name','JSON part','Normalized profile JSON']);
  const notes=sheet('Read me',['Field','Notes']);
  const profiles=dataset.profiles||{};
  for(const m of dataset.members){
    const p=Object.hasOwn(profiles,m.id)?profiles[m.id]:null;
    const audit=skillAudit(p), related=relatedSkillGroups(p);
    const reported=uniqueSkills(p?.skills), inferred=uniqueSkills(p?.inferred_skills), reviewed=reviews.has(m.id)?uniqueSkills(reviews.get(m.id)):null;
    const experience=list(p?.experience), schools=list(p?.education), latestJob=experience[0],latestSchool=schools[0];
    const jobStatus=recordGate(latestJob,true,p?.excel_restored), schoolStatus=recordGate(latestSchool,false,p?.excel_restored);
    const work=p?.experience_duration||{}, edu=p?.education_duration||{};
    const row={'ID':m.id,'First name':m.first_name,'Last name':m.last_name,'LinkedIn profile url':m.url||p?.source};
    if(p){
      Object.assign(row,{'Summary':p.summary,'Headline':p.headline,[YEARS_FIELD]:p.years_category,'Industries:Industries':list(p.industries).join(', ')});
      // A skills field is only populated after a human explicitly reviews the list.
      if(reviewed?.length)row[SKILLS_FIELD]=reviewed.join(', ');
      for(const [record,map,status] of [[latestJob,JOB,jobStatus],[latestSchool,EDU,schoolStatus]]){
        if(!status.startsWith('Ready:'))continue;
        for(const [key,header] of Object.entries(map))row[header]=key==='from'||key==='to'?monthDate(record[key]):record[key];
        // Explicit Present work has a blank end date in the Hivebrite-shaped sheet only.
      }
    }
    template.rows.push(HIVEBRITE_HEADERS.map(h=>row[h]??''));
    members.rows.push([m.id,m.name,m.first_name,m.last_name,m.url||p?.source,p?(p.excel_restored?'Restored from Excel':'Fetched'):m.status,p?.provider,p?.provider_id,p?.provider_updated_at,p?.source,p?.headline,p?.summary,p?.location,list(p?.industries).join(', '),p?.years_category,work.known_months,work.estimated_months,work.missing_date_records,work.approximate_records,work.as_of,p?.provider_experience_months,edu.known_months,edu.estimated_months,edu.missing_date_records,edu.approximate_records,edu.as_of,reported.join(', '),inferred.join(', '),reviewed?.join(', '),reviewed?'Manually checked':p?'Needs review':'No saved profile',p?.skills_note,jobStatus,schoolStatus,p?(p.excel_restored?'Partial (Excel only)':'Provider snapshot'):'No saved profile',p?.approved,audit.source,audit.label,audit.expected,audit.returned,...related.map(([,values])=>values.join(', '))]);
    experience.forEach((x,i)=>jobs.rows.push([m.id,m.name,i+1,x.organization,x.position,x.industry,x.job_function,x.from,x.to,dateStatus(x.from),dateStatus(x.to,true),x.location,x.description,x.duration_months_provider,recordGate(x,true,p?.excel_restored)]));
    schools.forEach((x,i)=>education.rows.push([m.id,m.name,i+1,x.school,x.degree,x.field,x.from,x.to,dateStatus(x.from),dateStatus(x.to),x.description,x.activities,recordGate(x,false,p?.excel_restored)]));
    const checked=new Set((reviewed||[]).map(s=>s.normalize('NFKC').toLowerCase()));
    for(const [source,arr] of [[audit.source||'Provider reported / historical',reported],['Provider inferred',inferred],...related,['Manually checked',reviewed||[]]]){
      for(const s of arr)skills.rows.push([m.id,m.name,s,source,checked.has(s.normalize('NFKC').toLowerCase())?'Selected in reviewed list':reviewed?'Not selected':'Needs review']);
    }
    list(p?.languages).forEach(x=>languages.rows.push([m.id,m.name,x.language,x.proficiency]));
    list(p?.certifications).forEach(x=>certs.rows.push([m.id,m.name,x.name,x.issuer]));
    if(p){const chars=Array.from(JSON.stringify(p));let i=0;while(chars.length>i){raw.rows.push([m.id,m.name,i/15000+1,chars.slice(i,i+15000).join('')]);i+=15000;}}
  }
  notes.rows.push(['Community',dataset.community],['Members',dataset.members.length],['Saved profiles',dataset.members.filter(m=>Object.hasOwn(profiles,m.id)).length],['Scope','All members in the selected community, regardless of search, filters or selected member. Missing profiles are retained as roster rows.'],['Sheet','Hivebrite column layout, matching the 143-column Boston template. Only available, safely mapped enrichment values appear. This is a review workbook, not a ready-to-import replacement for your original user export.'],['Original member fields','This viewer snapshot does not contain all original workbook fields. Leave unavailable fields unchanged in Hivebrite. Use the ID to match your original workbook. First/last names are only filled if separately supplied by the snapshot.'],['Date policy','Raw source dates are preserved in Experience and Education. Missing, year-only or unverified Excel-restored dates do not create an entry in Sheet. A known month uses day 01 solely to match the original YYYY-MM-DD template format; it is not a confirmed day. Blank work end is permitted only for explicitly ongoing work.'],['Skills policy','All provider skills remain in Skills and Members. HarvestAPI Skills section is extracted separately; top, job and education skills are review-only. Count matching checks provider coverage, not endorsements. Legacy mixed records need re-import from the raw API output. Inferred and historical skills are not automatically confirmed as LinkedIn skills. Only manually reviewed lists populate the skills field in Sheet.'],['Data quality','Review dates, skills, taxonomy and identities before updating Hivebrite. Unknown values are blank; do not interpret a blank end as present.'],['Security','Contains private member profile data. Store and share only with authorized reviewers. No data is uploaded by the export.']);
  return [template,members,jobs,education,skills,languages,certs,raw,notes];
}
// Minimal, standards-compliant XLSX writer: OOXML parts in an uncompressed ZIP.
// All text (including leading =/+/−/@) is written as inline strings, never formulas.
const encoder=new TextEncoder();
const xml=v=>String(v??'').replace(/[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\u{10000}-\u{10ffff}]/gu,'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
const declaration='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
const mainNS='http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const relNS='http://schemas.openxmlformats.org/officeDocument/2006/relationships';
function column(i){let s='';for(i++;i>0;i=Math.floor((i-1)/26))s=String.fromCharCode(65+(i-1)%26)+s;return s;}
function cell(value,i,r,header){
  if(value==null||value==='')return '';
  const ref=column(i)+r, style=header?'1':'0';
  if(typeof value==='number'&&Number.isFinite(value))return `<c r="${ref}" s="${style}"><v>${value}</v></c>`;
  if(typeof value==='boolean')return `<c r="${ref}" s="${style}" t="b"><v>${value?1:0}</v></c>`;
  let str=typeof value==='object'?JSON.stringify(value):String(value);
  if(str.length>32767){let end=32740;if(/[\ud800-\udbff]/.test(str[end-1]))end--;str=str.slice(0,end)+'… (see Source data)';}
  return `<c r="${ref}" s="${style}" t="inlineStr"><is><t xml:space="preserve">${xml(str)}</t></is></c>`;
}
function sheetXML(s){
  const width=s.rows[0].length, last=column(width-1)+s.rows.length;
  if(s.rows.length>1048576||width>16384)throw Error('This community exceeds Excel worksheet limits.');
  const cols=s.rows[0].map((h,i)=>{const w=/JSON|Summary|Description|notes/i.test(h)?65:/URL|Skills|Headline|Activities/i.test(h)?42:Math.min(42,Math.max(14,h.length+3));return `<col min="${i+1}" max="${i+1}" width="${w}" customWidth="1"/>`;}).join('');
  const body=s.rows.map((row,i)=>`<row r="${i+1}"${i===0?' ht="30" customHeight="1"':''}>${row.map((v,j)=>cell(v,j,i+1,i===0)).join('')}</row>`).join('');
  return declaration+`<worksheet xmlns="${mainNS}"><dimension ref="A1:${last}"/><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>${cols}</cols><sheetData>${body}</sheetData><autoFilter ref="A1:${last}"/></worksheet>`;
}
const styles=declaration+`<styleSheet xmlns="${mainNS}"><fonts count="2"><font><sz val="10"/><name val="Arial"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="Arial"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF193C55"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment vertical="center"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`;
const table=Uint32Array.from({length:256},(_,i)=>{let c=i;for(let j=0;j<8;j++)c=(c&1)?0xedb88320^(c>>>1):c>>>1;return c>>>0;});
function crc32(bytes){let c=0xffffffff;for(const byte of bytes)c=table[(c^byte)&255]^(c>>>8);return (c^0xffffffff)>>>0;}
function binary(n,fill){const bytes=new Uint8Array(n);fill(new DataView(bytes.buffer));return bytes;}
function zip(parts){
  let offset=0;const locals=[],central=[];let centralLength=0;
  const u16=(v,i,n)=>v.setUint16(i,n,true),u32=(v,i,n)=>v.setUint32(i,n,true);
  for(const [name,text] of parts){const filename=encoder.encode(name),data=typeof text==="string"?encoder.encode(text):text,crc=crc32(data),len=data.length;
    if(offset+len+30+filename.length>0xffffffff)throw Error('Workbook is too large.');
    const local=binary(30,v=>{u32(v,0,0x04034b50);u16(v,4,20);u16(v,6,0x800);u16(v,12,0x21);u32(v,14,crc);u32(v,18,len);u32(v,22,len);u16(v,26,filename.length);});
    const directory=binary(46,v=>{u32(v,0,0x02014b50);u16(v,4,20);u16(v,6,20);u16(v,8,0x800);u16(v,14,0x21);u32(v,16,crc);u32(v,20,len);u32(v,24,len);u16(v,28,filename.length);u32(v,42,offset);});
    locals.push(local,filename,data);central.push(directory,filename);offset+=local.length+filename.length+len;centralLength+=directory.length+filename.length;
  }
  if(offset+centralLength+22>0xffffffff)throw Error('Workbook is too large.');
  const end=binary(22,v=>{u32(v,0,0x06054b50);u16(v,8,parts.length);u16(v,10,parts.length);u32(v,12,centralLength);u32(v,16,offset);});
  const result=new Uint8Array(offset+centralLength+22);let at=0;for(const bytes of [...locals,...central,end]){result.set(bytes,at);at+=bytes.length;}return result;
}
function makeWorkbook(sheets){
  const sheetParts=sheets.map((s,i)=>[`xl/worksheets/sheet${i+1}.xml`,sheetXML(s)]);
  const types=declaration+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'+sheetParts.map(([n])=>`<Override PartName="/${n}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')+'</Types>';
  const relationships=(items)=>declaration+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+items.map(([id,type,target])=>`<Relationship Id="${id}" Type="${relNS}/${type}" Target="${target}"/>`).join('')+'</Relationships>';
  const workbook=declaration+`<workbook xmlns="${mainNS}" xmlns:r="${relNS}"><bookViews><workbookView activeTab="1"/></bookViews><sheets>${sheets.map((s,i)=>`<sheet name="${xml(s.name)}" sheetId="${i+1}" r:id="rId${i+1}"/>`).join('')}</sheets><calcPr calcMode="autoNoTable" iterate="1" iterateCount="100" iterateDelta="0.001"/></workbook>`;
  const rels=relationships([...sheets.map((s,i)=>['rId'+(i+1),'worksheet',`worksheets/sheet${i+1}.xml`]),['rId'+(sheets.length+1),'styles','styles.xml']]);
  return zip([['[Content_Types].xml',types],['_rels/.rels',relationships([['rId1','officeDocument','xl/workbook.xml']])],['xl/workbook.xml',workbook],['xl/_rels/workbook.xml.rels',rels],['xl/styles.xml',styles],...sheetParts]);
}
const api={HIVEBRITE_HEADERS,skillAudit,relatedSkillGroups,parseSkills,uniqueSkills,monthDate,dateStatus,recordGate,buildSheets,makeWorkbook,zipParts:zip,crc32};
if(typeof module==='object'&&module.exports)module.exports=api;else root.LebNetExport=api;
})(typeof globalThis!=='undefined'?globalThis:this);
