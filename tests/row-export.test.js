const assert=require('node:assert/strict');
const E=require('../export.js'),T=require('../template-export.js'),M=require('../manual-review.js');
const enc=new TextEncoder(),dec=new TextDecoder(),sheet='xl/worksheets/sheet1.xml';
(async()=>{
 const members=Array.from({length:12},(_,i)=>({id:'MEMBER-'+(i+1),name:'Fake Member '+(i+1)}));
 const reviewed=members.slice(1,11).map(m=>m.id);
 const reviews=new Map(reviewed.map(id=>[id,['Verified '+id]]));
 const data=members.slice().reverse().map(m=>E.HIVEBRITE_HEADERS.map(h=>h==='ID'?m.id:h==='First name'?'Name '+m.id:h==='_e5916520_Skills'?'Old '+m.id:''));
 const original=E.makeWorkbook([{name:'Sheet',rows:[E.HIVEBRITE_HEADERS,...data]}]);
 for(const n of [1,10]){
  const ids=reviewed.slice(0,n),result=await T.exportConfirmedSkills(original,members,reviews,new Map(),{memberIds:ids});
  assert.equal(result.total,n);assert.equal(result.confirmed,n);
  const parts=await T.readZip(result.bytes),xml=dec.decode(parts.get(sheet));
  assert.equal([...xml.matchAll(/<row\b/g)].length,n+1);
  assert.match(xml,new RegExp('ref="A1:EM'+(n+1)+'"'));
  for(const [i,id] of ids.slice().reverse().entries())assert.match(xml,new RegExp('r="A'+(i+2)+'"[^>]*><is><t xml:space="preserve">'+id+'</t>'));
  // Member IDs are matched by exact values, not the original row number.
  for(const m of members)if(!ids.includes(m.id))assert.ok(!xml.includes('>'+m.id+'<')&&!xml.includes('>Name '+m.id+'<'));
 }
 const all=await T.exportConfirmedSkills(original,members,reviews,new Map());assert.equal(all.total,12);
 await assert.rejects(()=>T.exportConfirmedSkills(original,members,reviews,new Map(),{memberIds:[]}),/at least one/);
 await assert.rejects(()=>T.exportConfirmedSkills(original,members,reviews,new Map(),{memberIds:['MEMBER-1']}),/only members with confirmed/);
 await assert.rejects(()=>T.exportConfirmedSkills(original,members,reviews,new Map(),{memberIds:['MEMBER-2','MEMBER-2']}),/valid, unique/);
 await assert.rejects(()=>T.exportConfirmedSkills(original,members.slice(1),reviews,new Map(),{memberIds:['MEMBER-2']}),/roster does not match/);
 // Manual-only selection must not clear skills just because another member reviewed theirs.
 const manual=new Map([['MEMBER-1',M.saveField(M.empty(),'headline','Confirmed Manual')]]);
 const one=await T.exportConfirmedSkills(original,members,reviews,manual,{memberIds:['MEMBER-1']});
 const oneXml=dec.decode((await T.readZip(one.bytes)).get(sheet));
 assert.equal(one.skillsApplied,false);assert.match(oneXml,/Confirmed Manual/);assert.match(oneXml,/>Old MEMBER-1</);
 // Unused shared strings must not retain data belonging to excluded rows.
 const before=await T.readZip(original),xml=dec.decode(before.get(sheet));
 const shared=[...members.slice().reverse().map(m=>m.id),'Private excluded text'];
 let sharedWorksheet=xml.replace(/<c r="A(\d+)" s="0" t="inlineStr"><is><t xml:space="preserve">(MEMBER-\d+)<\/t><\/is><\/c>/g,(_,r,id)=>'<c r="A'+r+'" s="0" t="s"><v>'+shared.indexOf(id)+'</v></c>');
 before.set(sheet,enc.encode(sharedWorksheet));
 before.set('xl/sharedStrings.xml',enc.encode('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="12" uniqueCount="13">'+shared.map(v=>'<si><t>'+v+'</t></si>').join('')+'</sst>'));
 const sharedOut=await T.readZip((await T.exportConfirmedSkills(E.zipParts([...before]),members,reviews,new Map(),{memberIds:['MEMBER-2']})).bytes);
 const sx=dec.decode(sharedOut.get('xl/sharedStrings.xml'));assert.match(sx,/<t>MEMBER-2<\/t>/);assert.match(sx,/count="1"/);assert.doesNotMatch(sx,/MEMBER-1<|Private excluded text/);
 assert.match(dec.decode(sharedOut.get(sheet)),/<c(?=[^>]*\br="A2")(?=[^>]*\bt="s")[^>]*><v>0<\/v>/);
 // Multiple sheets and linked workbooks are rejected in partial mode, rather than leaving excluded data.
 const multi=E.makeWorkbook([{name:'Sheet',rows:[E.HIVEBRITE_HEADERS,...data]},{name:'Other',rows:[['ID'],['MEMBER-1']]}]);
 await assert.rejects(()=>T.exportConfirmedSkills(multi,members,reviews,new Map(),{memberIds:['MEMBER-2']}),/plain, single-sheet/);
 console.log('Row export tests passed: 1, 10 and all members, exact IDs, row numbering, invalid limits, shared-string pruning and safe scope.');
})().catch(e=>{console.error(e.message);process.exit(1)});
