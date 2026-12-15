const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const path=require('node:path');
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
  const downloadPromise=page.waitForEvent('download');await page.locator('#exportBtn').click();const download=await downloadPromise;
  if(process.argv[2])await download.saveAs(process.argv[2]);
  assert.match(download.suggestedFilename(),/\.xlsx$/);assert.match(await page.locator('#noticeText').innerText(),/2 members, 1 saved profiles/);
  await page.locator('#clearBtn').click();
  await page.getByRole('button',{name:'Skills 3'}).click();assert.equal(await page.locator('#reviewSkillInput').inputValue(),'');
  assert.deepEqual(errors,[]);console.log('Browser test passed: skills review, filtered/pending selection, all-member XLSX download and clear/reset.');
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exit(1)});
