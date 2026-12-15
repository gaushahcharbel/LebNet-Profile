/* Confirmed manual edits are a browser-local overlay, never changes to source data. */
(function(root){
'use strict';
const excel=typeof module==='object'&&module.exports?require('./export.js'):root.LebNetExport;
const YEARS=['Less than 5 years','Between 5 and 10 years','More than 10 years'];
const FIELDS=[
 ['headline','Headline','Headline','text'],['summary','Summary','Summary','textarea'],
 ['industries','Industries','Industries:Industries','list'],['years_category','Years of experience','_227dfd07_Number_of_years_of_experience','category'],
 ['city','City','Live Location:City','text'],['state','State / region','Live Location:State/Region/Province','text'],['country','Country / region','Live Location:Country','text']
];
const SECTIONS={
 experience:{label:'Work experience',identity:['organization','position'],fields:[['organization','Company'],['position','Position'],['industry','Industry'],['job_function','Job function'],['location','Location'],['description','Description','textarea']],dates:true,columns:{organization:'Last Job:Company:Name',position:'Last Job:Position',industry:'Last Job:Industry:Name',job_function:'Last Job:Job Function:Name',from:'Last Job:From',to:'Last Job:To'}},
 education:{label:'Education',identity:['school','degree'],fields:[['school','School / university'],['degree','Degree'],['field','Field of study'],['description','Description','textarea'],['activities','Activities','textarea']],dates:true,columns:{school:'Last Education:School',degree:'Last Education:Degree',field:'Last Education:Field of study',from:'Last Education:From',to:'Last Education:To'}},
 languages:{label:'Languages',identity:['language'],fields:[['language','Language'],['proficiency','Proficiency']]},
 certifications:{label:'Certifications',identity:['name'],fields:[['name','Certification'],['issuer','Issuer']]}
};
const empty=()=>({fields:{},records:{}});
function cleaned(v){return String(v??'').trim();}
function fieldValue(key,value){
 const field=FIELDS.find(f=>f[0]===key);if(!field)throw Error('Unknown manual field.');
 const v=field[3]==='list'?excel.uniqueSkills(Array.isArray(value)?value:String(value??'').split(/\r?\n/)).join(', '):cleaned(value);
 if(!v)throw Error('Enter a value before confirming.');
 if(field[3]==='category'&&!YEARS.includes(v))throw Error('Select a valid years-of-experience category.');
 if(v.length>32767)throw Error('The value exceeds the Excel cell text limit.');
 return v;
}
function recordName(section,record){const spec=SECTIONS[section];return spec.identity.map(k=>record[k]).filter(Boolean).join(' · ')||'Unnamed record';}
function validMonth(value){
 const v=cleaned(value);if(!v)return '';
 if(!/^\d{4}-\d{2}$/.test(v)||!excel.monthDate(v))throw Error('Enter dates as month and year (YYYY-MM).');
 return v;
}
function normalizeRecord(section,values,latest=false){
 const spec=SECTIONS[section];if(!spec)throw Error('Unknown profile section.');
 const result={};
 for(const [key,label] of spec.fields){result[key]=cleaned(values[key]);if(result[key].length>32767)throw Error(label+' exceeds the Excel text limit.');}
 for(const key of spec.identity)if(!result[key])throw Error('Enter '+spec.fields.find(f=>f[0]===key)[1]+' before confirming.');
 if(spec.dates){
  result.from=validMonth(values.from);
  result.to=values.to==='Present'?'Present':validMonth(values.to);
  if(result.from&&result.to&&result.to!=='Present'&&result.to<result.from)throw Error('End date must not be before the start date.');
  if(latest&&(!result.from||!result.to))throw Error('Enter both verified months, or explicitly select ongoing, before confirming the latest record for Hivebrite. You can uncheck latest to save a partial history record.');
 }
 return result;
}
function saveField(review,key,value){return {...review,fields:{...review.fields,[key]:fieldValue(key,value)}};}
function removeField(review,key){const fields={...review.fields};delete fields[key];return {...review,fields};}
function saveRecord(review,section,key,values,latest=false){
 const spec=SECTIONS[section];if(!spec||!/^[sm]:\d+$/.test(key))throw Error('Invalid record selection.');
 const value=normalizeRecord(section,values,latest&&spec.dates);
 const existing=review.records[section]||{},records={...existing};
 if(latest&&spec.dates)for(const [id,entry] of Object.entries(records))if(id!==key&&entry.latest)records[id]={...entry,latest:false};
 records[key]={value,latest:Boolean(latest&&spec.dates)};
 return {...review,records:{...review.records,[section]:records}};
}
function removeRecord(review,section,key){const records={...review.records[section]};delete records[key];return {...review,records:{...review.records,[section]:records}};}
function hasReview(review){return Boolean(review&&(Object.keys(review.fields||{}).length||Object.values(review.records||{}).some(r=>Object.keys(r).length)));}
function templateFields(review){
 const out=new Map();if(!review)return out;
 for(const [key,,header] of FIELDS)if(Object.hasOwn(review.fields||{},key))out.set(header,fieldValue(key,review.fields[key]));
 for(const [section,spec] of Object.entries(SECTIONS)){
  if(!spec.dates)continue;
  const latest=Object.values(review.records?.[section]||{}).filter(e=>e.latest);
  if(latest.length>1)throw Error('Only one latest '+spec.label.toLowerCase()+' record can be confirmed.');
  if(!latest.length)continue;
  const values=normalizeRecord(section,latest[0].value,true);
  for(const [key,header] of Object.entries(spec.columns))out.set(header,key==='from'||key==='to'?excel.monthDate(values[key]):values[key]);
 }
 return out;
}
function knownDuration(records,restored=false,today=new Date()){
 // Recompute only precise month/year periods. Do not guess missing dates.
 const index=v=>{const date=excel.monthDate(v);return date?Number(date.slice(0,4))*12+Number(date.slice(5,7))-1:null;};
 const now=today.getFullYear()*12+today.getMonth(),intervals=[];let missing=0;
 for(const r of records){
  const a=index(r.from),b=r.to==='Present'?now:index(r.to);
  if((restored&&!r.manual_confirmed)||a===null||b===null||a>b||a>now){missing++;continue;}
  intervals.push([a,Math.min(b,now)]);
 }
 intervals.sort((a,b)=>a[0]-b[0]);const merged=[];
 for(const [a,b] of intervals){const last=merged[merged.length-1];if(!last||a>last[1]+1)merged.push([a,b]);else last[1]=Math.max(last[1],b);}
 const months=merged.length?merged.reduce((n,[a,b])=>n+b-a+1,0):null;
 return {known_months:months,estimated_months:months,missing_date_records:missing,approximate_records:0,record_count:records.length,as_of:today.toISOString().slice(0,10),manual_recalculated:true};
}
function effectiveProfile(source,member,review){
 const p={...(source||{name:member.name,source:member.url,provider:'No saved API profile'}),...review?.fields};
 if(review?.fields?.industries)p.industries=review.fields.industries.split(', ');
 for(const section of Object.keys(SECTIONS)){
  const original=Array.isArray(source?.[section])?source[section]:[],entries=review?.records?.[section]||{},out=[];
  const make=(entry,base)=>({...base,...entry.value,manual_confirmed:true,manual_latest:entry.latest});
  original.forEach((r,i)=>{const c=entries['s:'+i];out.push(c?make(c,r):r);});
  for(const [key,entry] of Object.entries(entries))if(key.startsWith('m:'))out.push(make(entry,{}));
  p[section]=out;
  if(SECTIONS[section].dates&&Object.keys(entries).length)p[section+'_duration']=knownDuration(out,Boolean(source?.excel_restored));
 }
 if(review?.fields?.city||review?.fields?.state||review?.fields?.country)p.location=[review.fields.city,review.fields.state,review.fields.country].filter(Boolean).join(', ');
 return p;
}
function reviewSheet(dataset,reviews){
 const rows=[['ID','Full name','Section','Record','Field','Confirmed value','Export destination']];
 for(const member of dataset.members){
  const r=reviews.get(member.id);if(!hasReview(r))continue;
  for(const [key,label,header] of FIELDS)if(Object.hasOwn(r.fields,key))rows.push([member.id,member.name,'Profile','',label,r.fields[key],header]);
  for(const [section,spec] of Object.entries(SECTIONS))for(const [key,entry] of Object.entries(r.records[section]||{})){
   for(const [field,label] of [...spec.fields,...(spec.dates?[['from','Start month'],['to','End month / ongoing']]:[])])
    rows.push([member.id,member.name,spec.label,recordName(section,entry.value),label,entry.value[field]||'',entry.latest&&Object.hasOwn(spec.columns||{},field)?spec.columns[field]:'Review report only']);
  }
 }
 return {name:'Manual confirmations',rows};
}
const api={YEARS,FIELDS,SECTIONS,empty,fieldValue,recordName,normalizeRecord,saveField,removeField,saveRecord,removeRecord,hasReview,templateFields,effectiveProfile,reviewSheet,knownDuration};
if(typeof module==='object'&&module.exports)module.exports=api;else root.LebNetManual=api;
})(typeof globalThis!=='undefined'?globalThis:this);
