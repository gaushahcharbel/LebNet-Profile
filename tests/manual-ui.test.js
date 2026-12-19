// Exercise the actual UI handlers in a lightweight simulated DOM without a browser binary.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const excel=require('../export.js'),manual=require('../manual-review.js'),template=require('../template-export.js');
const nodes=new Map(),dataNodes=[],downloads=[];
let latestBlob=null;
class Element{
 constructor(){this.value='';this.checked=false;this.disabled=false;this.dataset={};this.style={};this.classList={toggle(){}};this.files=[];this.textContent='';}
 set innerHTML(html){this.html=html;for(const match of html.matchAll(/<[^>]+\bid="([^"]+)"[^>]*>/g)){const n=new Element();n.value=match[0].match(/\bvalue="([^"]*)"/)?.[1]||'';n.checked=/\bchecked\b/.test(match[0]);nodes.set(match[1],n);}
 for(const match of html.matchAll(/<[^>]+\bdata-([a-z-]+)="([^"]+)"[^>]*>/g)){const n=new Element();const key=match[1].replace(/-([a-z])/g,(_,c)=>c.toUpperCase());n.dataset[key]=match[2];dataNodes.push(n);}}
 get innerHTML(){return this.html||'';}
 querySelectorAll(selector){return document.querySelectorAll(selector);}
 replaceChildren(){}append(){}remove(){}showModal(){this.open=true;}close(){this.open=false;}
 click(){if(this.download)downloads.push({filename:this.download,blob:latestBlob});else this.onclick?.();}
}
const document={getElementById:id=>nodes.get(id)||null,querySelectorAll:selector=>{
 const key=selector.slice(6,-1).replace(/-([a-z])/g,(_,c)=>c.toUpperCase());return dataNodes.filter(n=>Object.hasOwn(n.dataset,key));
},createElement:()=>new Element(),body:new Element()};
const root=new Element();root.innerHTML=fs.readFileSync(require.resolve('../index.html'),'utf8');
nodes.get('memberFilter').value='all';
const context=vm.createContext({document,LebNetExport:excel,LebNetManual:manual,LebNetTemplate:template,Map,WeakMap,Set,Blob,Uint8Array,URL:class extends URL{static createObjectURL(blob){latestBlob=blob;return 'blob:test';}static revokeObjectURL(){}},setTimeout:()=>{},navigator:{},console});
const run=code=>vm.runInContext(code,context);
run(fs.readFileSync(require.resolve('../app.js'),'utf8'));
(async()=>{
 run("choose('DEMO-002')");
 assert.match(nodes.get('tabContent').innerHTML,/No saved API profile/);
 nodes.get('manual-field-headline').value='Manually entered headline';
 [...dataNodes].reverse().find(n=>n.dataset.confirmField==='headline').onclick();
 assert.match(nodes.get('noticeText').textContent,/Manually confirmed Headline/);
 nodes.get('manual-experience-organization').value='Example Company';
 nodes.get('manual-experience-position').value='Engineer';
 nodes.get('manual-experience-from').value='2021-03';
 nodes.get('manual-experience-to').value='';
 nodes.get('manual-experience-latest').checked=true;
 nodes.get('manual-experience-confirm').onclick();
 assert.match(nodes.get('noticeText').textContent,/both verified months/);
 nodes.get('manual-experience-to').value='2024-01';
 nodes.get('manual-experience-confirm').onclick();
 assert.match(nodes.get('noticeText').textContent,/ready for original-template export/);
 assert.equal(run("memberManual().records.experience['m:1'].value.to"),'2024-01');
 assert.equal(run("localProfiles['DEMO-002']"),undefined);
 assert.equal(run("profile.experience.length"),1);
 // Export the manually confirmed member with no skill reviews.
 const fixture=excel.makeWorkbook([{name:'Sheet',rows:[excel.HIVEBRITE_HEADERS,['DEMO-001'],['DEMO-002']]}]);
 nodes.get('exportBtn').onclick();
 assert.equal(nodes.get('exportScopeDialog').open,true);
 assert.equal(nodes.get('exportRowCount').max,'1');
 nodes.get('exportRowCount').value='0';nodes.get('exportRowCount').oninput();assert.equal(nodes.get('exportLimitedBtn').disabled,true);
 nodes.get('exportRowCount').value='2';nodes.get('exportRowCount').oninput();assert.equal(nodes.get('exportLimitedBtn').disabled,true);
 nodes.get('exportRowCount').value='1';nodes.get('exportRowCount').oninput();assert.equal(nodes.get('exportLimitedBtn').disabled,false);
 nodes.get('exportLimitedBtn').onclick();
 const file={name:'Original.xlsx',size:fixture.length,arrayBuffer:async()=>fixture.buffer};
 await nodes.get('templateInput').onchange({target:{files:[file],value:''}});
 assert.match(nodes.get('noticeText').textContent,/1 members with confirmed manual fields/);
 assert.equal(downloads[0].filename,'Original_Confirmed_Data_1_Members.xlsx');
 const parts=await template.readZip(new Uint8Array(await downloads[0].blob.arrayBuffer()));
 const worksheet=new TextDecoder().decode(parts.get('xl/worksheets/sheet1.xml'));
 assert.match(worksheet,/Manually entered headline/);assert.match(worksheet,/2024-01-01/);assert.doesNotMatch(worksheet,/DEMO-001/);
 nodes.get('detailExportBtn').onclick();nodes.get('exportLimitedBtn').onclick();
 assert.match(downloads[1].filename,/_AUDIT_NOT_FOR_HIVEBRITE_1_Members.xlsx$/);
 const auditParts=await template.readZip(new Uint8Array(await downloads[1].blob.arrayBuffer()));
 assert.ok([...auditParts].filter(([name])=>name.startsWith('xl/worksheets/')).every(([,data])=>!new TextDecoder().decode(data).includes('DEMO-001')));
 nodes.get('exportBtn').onclick();nodes.get('exportAllBtn').onclick();await nodes.get('templateInput').onchange({target:{files:[file],value:''}});
 assert.equal(downloads[2].filename,'Original_Confirmed_Data.xlsx');assert.match(nodes.get('noticeText').textContent,/2 members/);
 // Reviewed-member export must use the uploaded original workbook, not the audit workbook.
 nodes.get('reviewExportBtn').onclick();
 assert.equal(nodes.get('exportScopeTitle').textContent,'Export reviewed members to Hivebrite');
 assert.equal(nodes.get('exportAllBtn').textContent,'Export all 1 reviewed member');
 nodes.get('exportAllBtn').onclick();
 assert.equal(downloads.length,3,'Must wait for original XLSX, not generate an audit immediately');
 await nodes.get('templateInput').onchange({target:{files:[file],value:''}});
 assert.equal(downloads[3].filename,'Original_Confirmed_Data_1_Members.xlsx');
 const reviewedParts=await template.readZip(new Uint8Array(await downloads[3].blob.arrayBuffer()));
 assert.equal([...reviewedParts.keys()].filter(k=>/^xl\/worksheets\/[^/]+\.xml$/.test(k)).length,1);
 const reviewedXml=new TextDecoder().decode(reviewedParts.get('xl/worksheets/sheet1.xml'));
 assert.match(reviewedXml,/DEMO-002/);assert.doesNotMatch(reviewedXml,/DEMO-001/);
 // Verify unfetched members can also confirm skills and export them.
 nodes.get('manualSkills').onclick();
 nodes.get('reviewSkillInput').value='Python\nSQL';nodes.get('confirmSkills').onclick();
 assert.deepEqual(Array.from(run("currentReviews().get('DEMO-002')")),['Python','SQL']);
 run("choose('DEMO-001')");
 assert.equal(run("memberManual().fields.headline"),undefined);
 nodes.get('clearBtn').onclick();
 assert.equal(run("currentManualReviews().size"),0);assert.equal(run("currentReviews().size"),0);
 console.log('Simulated UI workflow passed: unfetched member, manual entry, date validation, confirmation, XLSX download, skills, isolation and reset.');
})().catch(e=>{console.error(e);process.exit(1)});
