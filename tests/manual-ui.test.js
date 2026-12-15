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
 replaceChildren(){}append(){}remove(){}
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
 const file={name:'Original.xlsx',size:fixture.length,arrayBuffer:async()=>fixture.buffer};
 await nodes.get('templateInput').onchange({target:{files:[file],value:''}});
 assert.match(nodes.get('noticeText').textContent,/1 members with confirmed manual fields/);
 assert.equal(downloads[0].filename,'Original_Confirmed_Data.xlsx');
 const parts=await template.readZip(new Uint8Array(await downloads[0].blob.arrayBuffer()));
 const worksheet=new TextDecoder().decode(parts.get('xl/worksheets/sheet1.xml'));
 assert.match(worksheet,/Manually entered headline/);assert.match(worksheet,/2024-01-01/);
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
