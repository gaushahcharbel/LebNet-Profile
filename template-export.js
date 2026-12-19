(function(root){
'use strict';
const excel=typeof module==='object'&&module.exports?require('./export.js'):root.LebNetExport;
const manual=typeof module==='object'&&module.exports?require('./manual-review.js'):root.LebNetManual;
const enc=new TextEncoder(),dec=new TextDecoder('utf-8',{fatal:true});
const MAX_FILE=60*1024*1024,MAX_EXPANDED=200*1024*1024;
const SKILLS='_e5916520_Skills';
function invalid(){throw Error('Invalid or unsupported XLSX workbook. Use the original Hivebrite .xlsx file.');}
async function readZip(bytes){
  if(!(bytes instanceof Uint8Array)||bytes.length>MAX_FILE||bytes.length<22)invalid();
  const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),u16=i=>v.getUint16(i,true),u32=i=>v.getUint32(i,true);
  let end=-1;
  for(let i=bytes.length-22;i>=Math.max(0,bytes.length-65557);i--){
    if(u32(i)===0x06054b50&&i+22+u16(i+20)===bytes.length){end=i;break;}
  }
  if(end<0||u16(end+4)||u16(end+6)||u16(end+8)!==u16(end+10))invalid();
  const count=u16(end+10),directory=u32(end+16);
  if(!count||count===65535||directory+u32(end+12)!==end)invalid();
  const parts=new Map();let p=directory,total=0;
  for(let i=0;i<count;i++){
    if(p+46>end||u32(p)!==0x02014b50)invalid();
    const flags=u16(p+8),method=u16(p+10),crc=u32(p+16),packed=u32(p+20),size=u32(p+24);
    const nameLen=u16(p+28),next=p+46+nameLen+u16(p+30)+u16(p+32),local=u32(p+42);
    if(next>end||flags&1||u16(p+34)||![0,8].includes(method)||local+30>directory||u32(local)!==0x04034b50)invalid();
    const name=dec.decode(bytes.subarray(p+46,p+46+nameLen)),start=local+30+u16(local+26)+u16(local+28);
    if(!name||parts.has(name)||start+packed>directory||u16(local+8)!==method||u16(local+6)&1||dec.decode(bytes.subarray(local+30,local+30+u16(local+26)))!==name)invalid();
    total+=size;if(total>MAX_EXPANDED)throw Error('Expanded workbook exceeds the 200 MB limit.');
    let data;
    if(method===0){data=bytes.subarray(start,start+packed);}
    else{
      if(typeof DecompressionStream==='undefined')throw Error('Use a recent Chrome, Edge or Firefox browser to open this workbook.');
      const reader=new Blob([bytes.subarray(start,start+packed)]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
      data=new Uint8Array(size);let at=0;
      try{while(true){const {done,value}=await reader.read();if(done)break;if(at+value.length>size)invalid();data.set(value,at);at+=value.length;}if(at!==size)invalid();}
      finally{await reader.cancel().catch(()=>{});}
    }
    if(data.length!==size||excel.crc32(data)!==crc)invalid();
    parts.set(name,data);p=next;
  }
  if(p!==end||!parts.has('xl/workbook.xml')||!parts.has('[Content_Types].xml'))invalid();
  if([...parts.keys()].some(n=>n.startsWith('_xmlsignatures/')||/vbaProject\.bin$/i.test(n)))throw Error('Signed or macro-enabled workbooks are not supported.');
  return parts;
}
// Restrict the XML patch to the worksheet's sheetData and its individual cells.
// All unrelated cell markup, style references and package parts are retained.
const ns='(?:[A-Za-z_][\\w.-]*:)?';
function elements(xml,tag){
  const re=new RegExp('<('+ns+tag+')\\b((?:[^>"\']|"[^"]*"|\'[^\']*\')*?)(?:\\s*/>|>([\\s\\S]*?)</\\1\\s*>)','g');
  return [...xml.matchAll(re)];
}
function decode(s){return s.replace(/&(#x[0-9a-f]+|#\d+|amp|lt|gt|quot|apos);/gi,(_,key)=>{
  if(key[0]==='#')return String.fromCodePoint(key[1].toLowerCase()==='x'?parseInt(key.slice(2),16):Number(key.slice(1)));
  return {amp:'&',lt:'<',gt:'>',quot:'"',apos:"'"}[key];
});}
function attr(attrs,key){const m=attrs.match(new RegExp('(?:^|\\s)'+key+'\\s*=\\s*(?:"([^"]*)"|\'([^\']*)\')'));return m?decode(m[1]??m[2]):null;}
function withoutAttr(attrs,key){return attrs.replace(new RegExp('\\s+'+key+'\\s*=\\s*(?:"[^"]*"|\'[^\']*\')','g'),'');}
function escape(s){
  if(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/u.test(s))throw Error('A confirmed skill contains an invalid Excel character.');
  return s.replace(/_x[0-9a-f]{4}_/gi,m=>'_x005F_'+m.slice(1)).replace(/[&<>\r]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\r':'&#13;'}[c]));
}
function stringText(xml){return elements(xml||'','t').map(m=>decode(m[3]||'')).join('').replace(/_x([0-9a-f]{4})_/gi,(_,n)=>String.fromCharCode(parseInt(n,16)));}
function cellValue(cell,shared){
  const t=attr(cell[2],'t'),body=cell[3]||'';
  if(t==='inlineStr')return stringText(body);
  const value=decode(elements(body,'v')[0]?.[3]||'');
  if(t==='s'){if(!/^\d+$/.test(value)||shared[Number(value)]===undefined)invalid();return shared[Number(value)];}
  return value;
}
function column(ref){
  const m=/^([A-Z]{1,3})[1-9]\d*$/.exec(ref||'');if(!m)invalid();
  return m[1];
}
function columnNumber(ref){return [...ref].reduce((n,c)=>n*26+c.charCodeAt(0)-64,0);}
function replaceAt(s,index,length,value){return s.slice(0,index)+value+s.slice(index+length);}
function inspect(xml,shared){
  const data=elements(xml,'sheetData');
  if(data.length!==1||data[0][3]==null)return null;
  const rows=elements(data[0][3],'row');
  if(!rows.length)return null;
  // Hivebrite exports use the first row as their header.
  const headers=elements(rows[0][3]||'','c'),id=headers.filter(c=>cellValue(c,shared)==='ID'),skills=headers.filter(c=>cellValue(c,shared)===SKILLS);
  if(!id.length||!skills.length)return null;
  if(id.length!==1||skills.length!==1)throw Error('The workbook contains ambiguous ID or Skills columns.');
  const columns=new Map();for(const c of headers){const h=cellValue(c,shared);if(h)columns.set(h,[...(columns.get(h)||[]),column(attr(c[2],'r'))]);}
  return {data:data[0],rows,idCol:column(attr(id[0][2],'r')),skillCol:column(attr(skills[0][2],'r')),columns};
}
function withAttr(attrs,key,value){return withoutAttr(attrs,key)+' '+key+'="'+value+'"';}
function compactRow(row,body,n){
  // Renumber only actual row and cell references; cell contents and styles stay intact.
  for(const c of elements(body,'c').reverse()){
    const ref=column(attr(c[2],'r'))+n,attrs=withAttr(c[2],'r',ref);
    body=replaceAt(body,c.index,c[0].length,'<'+c[1]+attrs+(c[3]==null?'/>':'>'+c[3]+'</'+c[1]+'>'));
  }
  return '<'+row[1]+withAttr(row[2],'r',n)+'>'+body+'</'+row[1]+'>';
}
function resizeRange(xml,tag,last){
  const matches=elements(xml,tag);if(matches.length>1)invalid();
  if(!matches.length)return xml;const item=matches[0],ref=attr(item[2],'ref'),range=/^([A-Z]{1,3})[1-9]\d*(?::([A-Z]{1,3})[1-9]\d*)?$/.exec(ref||'');
  if(!range||item[3]?.trim())throw Error('Partial export requires a plain, unfiltered Hivebrite worksheet.');
  const attrs=withAttr(item[2],'ref',range[1]+'1:'+(range[2]||range[1])+last);
  return replaceAt(xml,item.index,item[0].length,'<'+item[1]+attrs+(item[3]==null?'/>':'></'+item[1]+'>'));
}
function validatePartial(parts,name,xml){
  // Fail safely rather than leave behind related data or invalid row references.
  const allowed=new Set(['[Content_Types].xml','_rels/.rels','docProps/core.xml','docProps/app.xml','xl/workbook.xml','xl/_rels/workbook.xml.rels','xl/styles.xml','xl/sharedStrings.xml',name]);
  if([...parts.keys()].some(p=>!allowed.has(p)&&!/^xl\/theme\/theme\d+\.xml$/.test(p))||
     elements(dec.decode(parts.get('xl/workbook.xml')),'sheet').length!==1||
     elements(dec.decode(parts.get('xl/workbook.xml')),'definedName').length||
     ['f','mergeCells','tableParts','hyperlinks','drawing','legacyDrawing','conditionalFormatting','dataValidations','rowBreaks','colBreaks','sortState','extLst'].some(t=>elements(xml,t).length))
    throw Error('Partial export requires the original plain, single-sheet Hivebrite workbook without formulas, tables or linked objects.');
}
function compactSharedStrings(xml,sharedXml){
  const sst=elements(sharedXml,'sst')[0];if(!sst||elements(sharedXml,'extLst').length)invalid();
  const strings=elements(sst[3]||'','si'),indices=new Map(),kept=[];let count=0,changes=[];
  for(const c of elements(xml,'c')){
    if(attr(c[2],'t')!=='s')continue;
    const body=c[3]||'',v=elements(body,'v')[0],old=v?.[3];
    if(!v||!/^\d+$/.test(old||'')||!strings[Number(old)])invalid();
    const index=Number(old);
    if(!indices.has(index)){indices.set(index,kept.length);kept.push(strings[index][0]);}
    count++;
    const next=replaceAt(body,v.index,v[0].length,'<'+v[1]+v[2]+'>'+indices.get(index)+'</'+v[1]+'>');
    changes.push([c.index,c[0].length,'<'+c[1]+c[2]+'>'+next+'</'+c[1]+'>']);
  }
  for(const [index,length,value] of changes.reverse())xml=replaceAt(xml,index,length,value);
  const attrs=withAttr(withAttr(sst[2],'count',count),'uniqueCount',kept.length);
  return {xml,sharedXml:replaceAt(sharedXml,sst.index,sst[0].length,'<'+sst[1]+attrs+'>'+kept.join('')+'</'+sst[1]+'>')};
}
function patchWorksheet(xml,info,shared,roster,reviews,manualReviews,exportIds){
  const {data,rows,idCol,skillCol,columns}=info,seen=new Set(),changes=[];
  const limited=exportIds.size<roster.size,keptRows=limited?[compactRow(rows[0],rows[0][3]||'',1)]:[];
  const skillsApplied=[...reviews].some(([id,values])=>exportIds.has(id)&&excel.uniqueSkills(values).length);
  let confirmed=0,manualConfirmed=0,removedShared=0,included=0;
  for(const row of rows.slice(1)){
    const body=row[3]||'',r=attr(row[2],'r'),cells=elements(body,'c');
    if(!r||!/^\d+$/.test(r))invalid();
    const idCells=cells.filter(c=>column(attr(c[2],'r'))===idCol);
    if(idCells.length>1)invalid();
    if(!idCells.length)continue;
    if(elements(idCells[0][3]||'','f').length)throw Error('Formula-based member IDs are not supported.');
    const id=cellValue(idCells[0],shared).trim();
    if(!id)continue;
    if(seen.has(id))throw Error('The workbook contains duplicate member IDs.');
    seen.add(id);
    if(!exportIds.has(id))continue;
    included++;
    const reviewed=excel.uniqueSkills(reviews.get(id)),fields=manual.templateFields(manualReviews.get(id)),updates=new Map();
    if(reviewed.length)confirmed++;
    if(skillsApplied)updates.set(skillCol,reviewed.join(', '));
    if(fields.size)manualConfirmed++;
    for(const [header,value] of fields){
      const cols=columns.get(header)||[];
      if(cols.length!==1)throw Error('The original workbook is missing an unambiguous '+header+' column.');
      updates.set(cols[0],value);
    }
    let updated=body;
    for(const [col,value] of updates){
      if(value.length>32767)throw Error('A confirmed cell exceeds Excel’s text limit.');
      const currentCells=elements(updated,'c'),oldCells=currentCells.filter(c=>column(attr(c[2],'r'))===col);
      if(oldCells.length>1)invalid();
      const old=oldCells[0];
      if(old&&elements(old[3]||'','f').length)throw Error('A confirmed field contains a formula; use a plain Hivebrite export.');
      if(!old&&!value)continue;
      if(old&&cellValue(old,shared)===value)continue;
      const name=old?.[1]||idCells[0][1],prefix=name.slice(0,-1);
      const attrs=old?withoutAttr(old[2],'t'):' r="'+col+r+'"';
      const replacement=value?('<'+name+attrs+' t="inlineStr"><'+prefix+'is><'+prefix+'t xml:space="preserve">'+escape(value)+'</'+prefix+'t></'+prefix+'is></'+name+'>'):('<'+name+attrs+'/>');
      if(old){if(attr(old[2],'t')==='s')removedShared++;updated=replaceAt(updated,old.index,old[0].length,replacement);}
      else{
        const next=currentCells.find(c=>columnNumber(column(attr(c[2],'r')))>columnNumber(col));
        const last=currentCells[currentCells.length-1],at=next?next.index:last.index+last[0].length;
        updated=replaceAt(updated,at,0,replacement);
      }
    }
    if(limited)keptRows.push(compactRow(row,updated,keptRows.length+1));
    else if(updated!==body)changes.push([row.index,row[0].length,'<'+row[1]+row[2]+'>'+updated+'</'+row[1]+'>']);
  }
  const missing=[...roster].filter(id=>!seen.has(id)).length,extra=[...seen].filter(id=>!roster.has(id)).length;
  if(missing||extra)throw Error('Template roster does not match the selected community ('+missing+' missing, '+extra+' extra IDs). Choose the matching original workbook.');
  if(!confirmed&&!manualConfirmed)throw Error('Confirm at least one member’s skills or an exportable manual field before exporting.');
  if(included!==exportIds.size)invalid();
  let patched=limited?keptRows.join(''):data[3];if(!limited)for(const [index,length,value] of changes.reverse())patched=replaceAt(patched,index,length,value);
  let out=replaceAt(xml,data.index,data[0].length,'<'+data[1]+data[2]+'>'+patched+'</'+data[1]+'>');
  if(limited){out=resizeRange(out,'dimension',included+1);out=resizeRange(out,'autoFilter',included+1);}
  return {xml:out,confirmed,manualConfirmed,skillsApplied,total:included,removedShared};
}
async function exportConfirmedSkills(bytes,members,reviews=new Map(),manualReviews=new Map(),options={}){
  const roster=new Set();
  for(const member of members){const id=String(member.id??'').trim();if(!id||roster.has(id))throw Error('The community has missing or duplicate member IDs.');roster.add(id);}
  if(!roster.size)throw Error('No community members are loaded.');
  const requested=options.memberIds;
  if(requested!=null&&!Array.isArray(requested))throw Error('Select valid community member IDs.');
  const exportIds=requested==null?roster:new Set(requested);
  if(requested!=null&&(!exportIds.size||exportIds.size!==requested.length||[...exportIds].some(id=>!roster.has(id))))throw Error('Select at least one valid, unique community member.');
  if(requested!=null&&[...exportIds].some(id=>!excel.uniqueSkills(reviews.get(id)).length&&!manual.templateFields(manualReviews.get(id)).size))throw Error('A limited export can include only members with confirmed skills or exportable manual fields.');
  const limited=exportIds.size<roster.size;
  const parts=await readZip(bytes),sharedXml=parts.has('xl/sharedStrings.xml')?dec.decode(parts.get('xl/sharedStrings.xml')):null;
  // The application's Hivebrite export requires the original single-sheet workbook.
  // This also prevents an internal multi-sheet audit from being used as a template.
  if(options.requireSingleSheet&&elements(dec.decode(parts.get('xl/workbook.xml')),'sheet').length!==1)
    throw Error('Choose the original single-sheet Hivebrite XLSX. A multi-sheet review or audit report is not an import template.');
  const shared=sharedXml?elements(sharedXml,'si').map(m=>stringText(m[3])):[];
  const matches=[];
  for(const [name,data] of parts){
    if(!/^xl\/worksheets\/[^/]+\.xml$/.test(name))continue;
    const xml=dec.decode(data),info=inspect(xml,shared);if(info)matches.push({name,xml,info});
  }
  if(matches.length!==1)throw Error('Choose a Hivebrite workbook with one matching worksheet containing ID and '+SKILLS+'.');
  const {name,xml,info}=matches[0];if(limited)validatePartial(parts,name,xml);
  const result=patchWorksheet(xml,info,shared,roster,reviews,manualReviews,exportIds);
  if(limited&&sharedXml){const compact=compactSharedStrings(result.xml,sharedXml);result.xml=compact.xml;parts.set('xl/sharedStrings.xml',enc.encode(compact.sharedXml));}
  parts.set(name,enc.encode(result.xml));
  // Shared strings may retain unused entries; update the optional reference count.
  if(!limited&&sharedXml&&result.removedShared){
    const sst=elements(sharedXml,'sst')[0],count=sst&&attr(sst[2],'count');
    if(count!==null&&count!==undefined){
      if(!/^\d+$/.test(count)||Number(count)<result.removedShared)invalid();
      const attrs=withoutAttr(sst[2],'count')+' count="'+(Number(count)-result.removedShared)+'"';
      parts.set('xl/sharedStrings.xml',enc.encode(replaceAt(sharedXml,sst.index,sst[0].length,'<'+sst[1]+attrs+'>'+sst[3]+'</'+sst[1]+'>')));
    }
  }
  return {bytes:excel.zipParts([...parts]),confirmed:result.confirmed,manualConfirmed:result.manualConfirmed,skillsApplied:result.skillsApplied,total:result.total};
}
const api={exportConfirmedSkills,readZip};
if(typeof module==='object'&&module.exports)module.exports=api;else root.LebNetTemplate=api;
})(typeof globalThis!=='undefined'?globalThis:this);
