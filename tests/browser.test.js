const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const path=require('node:path');
const {makeWorkbook,HIVEBRITE_HEADERS}=require('../export.js');
(async()=>{
 const b=await chromium.launch({...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),headless:true,args:['--no-sandbox']});
 try{
  const page=await b.newPage({acceptDownloads:true});const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('file://'+path.resolve(__dirname,'../index.html'));
  await page.getByRole('button',{name:'Skills 3'}).click();
  await page.locator('#reviewSkillInput').fill('**Python**\n[99 endorsements](https://example.org)\n**SQL**');
  await page.locator('#confirmSkills').click();
  assert.match(await page.locator('#noticeText').innerText(),/Saved 2 reviewed skills/);
  await page.locator('#memberFilter').selectOption('pending');
  await page.locator('#memberSearch').fill('Fictional Pending');
  await page.getByRole('button',{name:/Fictional Pending Member/}).click();
  await page.locator('#manual-field-headline').fill('Manually entered headline');
  await page.locator('[data-confirm-field="headline"]').click();
  await page.locator('#manual-experience-organization').fill('Example Company');
  await page.locator('#manual-experience-position').fill('Example Engineer');
  await page.locator('#manual-experience-from').fill('2021-03');
  await page.locator('#manual-experience-to').fill('2024-01');
  await page.locator('#manual-experience-confirm').click();
  assert.match(await page.locator('#noticeText').innerText(),/ready for original-template export/);
  const fixture=makeWorkbook([{name:'Sheet',rows:[HIVEBRITE_HEADERS,['DEMO-002'],['DEMO-001']]}]);
  await page.locator('#exportBtn').click();const chooserPromise=page.waitForEvent('filechooser');await page.locator('#exportAllBtn').click();const chooser=await chooserPromise;
  const downloadPromise=page.waitForEvent('download');await chooser.setFiles({name:'Original.xlsx',mimeType:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer:Buffer.from(fixture)});const download=await downloadPromise;
  if(process.argv[2])await download.saveAs(process.argv[2]);
  assert.match(download.suggestedFilename(),/_Confirmed_Data\.xlsx$/);assert.match(await page.locator('#noticeText').innerText(),/2 members; 1 confirmed, 1 unreviewed.*1 members with confirmed manual fields/);
  await page.locator('#detailExportBtn').click();const auditPromise=page.waitForEvent('download');await page.locator('#exportAllBtn').click();await auditPromise;
  await page.locator('#clearBtn').click();
  await page.getByRole('button',{name:'Skills 3'}).click();assert.equal(await page.locator('#reviewSkillInput').inputValue(),'');
  assert.deepEqual(errors,[]);console.log('Browser test passed: skills review, filtered/pending selection, all-member XLSX download and clear/reset.');
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exit(1)});
