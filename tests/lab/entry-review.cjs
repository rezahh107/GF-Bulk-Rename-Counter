/* Ordinary native navigation on the exact installed localhost synthetic candidate. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),cp=require('node:child_process');
const {chromium}=require('playwright-core');
const {chooseIntent}=require('../production-candidate/intent-choice.cjs');
const lab=process.env.BRC_LAB_DIR,base=process.env.BRC_BASE_URL;
if(lab!=='/tmp/brc-lab'||base!=='http://127.0.0.1:8080'||process.env.GITHUB_WORKFLOW!=='Focused WordPress engineering laboratory')throw Error('Synthetic lab required');
const f=JSON.parse(fs.readFileSync(path.join(lab,'entry-review-fixture.json'),'utf8'));
const accounts=JSON.parse(fs.readFileSync(path.join(lab,'entry-review-accounts.json'),'utf8'));
const cases=[];let failed=false,stage='START';
function record(name,values,ok){cases.push({case:name,...values,passed:!!ok});if(!ok)failed=true;}
function state(action='read'){
 return cp.execFileSync('php',[process.env.BRC_WP_CLI,'--path='+process.env.BRC_WP_PATH,'--user=bootstrap_admin','eval-file','tests/lab/scenario.php'],{env:{...process.env,BRC_REVIEW_ACTION:action},encoding:'utf8',timeout:30000}).trim();
}
function snapshot(){const s=state();if(!/^STATE [a-f0-9]{64}$/.test(s))throw Error('Missing state witness');return s;}
const sorted=a=>a.slice().sort((x,y)=>x-y);
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
async function login(browser,role){
 const ctx=await browser.newContext(),page=await ctx.newPage();
 await page.goto(base+'/wp-login.php',{waitUntil:'domcontentloaded'});
 await page.locator('#user_login').fill(accounts[role].login);
 await page.locator('#user_pass').fill(accounts[role].password);
 await Promise.all([page.waitForNavigation({waitUntil:'domcontentloaded'}),page.locator('#wp-submit').click()]);
 const logged=await page.locator('#wp-admin-bar-my-account').count()===1;
 record('SESSION_'+role.toUpperCase(),{authenticated:logged},logged);
 if(!logged)throw Error('Login failed');
 return {ctx,page};
}
async function prepare(page,label){
 if(new URL(f.list_url).origin!==base)throw Error('Unexpected fixture origin');
 await page.goto(f.list_url,{waitUntil:'domcontentloaded'});
 await chooseIntent(page,'new');
 const wait=page.waitForResponse(r=>r.url().includes('admin-ajax.php')&&r.request().postData()?.includes('action=gfbrc_new_prepare'));
 await page.locator('#gfbrc-new-prepare').click();
 const j=await (await wait).json(),d=j.data;
 await page.waitForFunction(()=>!document.querySelector('#gfbrc-new-prepare').disabled);
 await page.locator('#gfbrc-zero-review summary').click({timeout:10000});
 const links=page.locator('#gfbrc-zero-review a');
 const hrefs=await links.evaluateAll(xs=>xs.map(x=>x.href));
 const ids=hrefs.map(x=>Number(new URL(x).searchParams.get('lid')));
 const bound=hrefs.every(x=>new URL(x).origin===base&&new URL(x).searchParams.get('id')===String(f.form));
 const good=j.success===true&&d.form_id===f.form&&d.entries===3&&d.files===1&&eq(sorted(d.zero_entry_ids),sorted(f.zero_expected))&&eq(sorted(ids),sorted(f.zero_expected))&&bound;
 record(label,{expected_count:2,actual_count:ids.length,form_bound:bound,exact_set:good},good);
 if(!good)throw Error('Invalid generated review set');
 return d;
}
async function witness(page,label,expected){
 const dom=await page.evaluate(()=>document.body.innerText+'\n'+Array.from(document.querySelectorAll('input,textarea')).map(x=>x.value).join('\n'));
 const found=Object.keys(f.markers).filter(k=>dom.includes(f.markers[k]));
 const u=new URL(page.url()),sameForm=u.origin===base&&u.searchParams.get('id')===String(f.form);
 const listFallback=sameForm&&u.searchParams.get('page')==='gf_entries'&&u.searchParams.get('view')!=='entry'&&!u.searchParams.has('lid');
 const target=expected?sameForm&&u.searchParams.get('view')==='entry'&&u.searchParams.get('lid')===String(f.ids[expected]):true;
 const identity=expected?eq(found,[expected]):found.length===0||listFallback;
 const absent=await page.locator('#gfbrc-entries-workspace').count()===0;
 record(label,{expected:expected||'NONE',observed:found.join('.')||'NONE',target_correct:target,workspace_absent:absent,list_fallback:listFallback,dom_checked:true},identity&&target&&(absent||(!expected&&listFallback)));
 return identity&&target&&(absent||(!expected&&listFallback));
}
async function clickReview(page,selector,key,label){
 const links=page.locator(selector),hrefs=await links.evaluateAll(xs=>xs.map(x=>x.href));
 const index=hrefs.findIndex(h=>new URL(h).origin===base&&new URL(h).searchParams.get('id')===String(f.form)&&new URL(h).searchParams.get('lid')===String(f.ids[key]));
 if(index<0)throw Error('Expected generated link missing');
 const [detail]=await Promise.all([page.waitForEvent('popup'),links.nth(index).click()]);
 await detail.waitForLoadState('domcontentloaded');
 const before=detail.url();
 const good=await witness(detail,label,key);
 await detail.close();
 if(!good)throw Error('Generated target identity not proven');
 return before;
}
async function diagnostic(page,data){
 const details=data.diagnostic?.discrepancies||[];
 const links=page.locator('#gfbrc-new-diagnostic a');
 if(!details.length||!await links.count()){
  cases.push({case:'GENUINE_DIAGNOSTIC',status:'NOT_PROVEN',generated_link:false});return;
 }
 // Only observe links naturally emitted for the known fixture, never alter a response or identity.
 const key=Object.keys(f.ids).find(k=>details.some(d=>d.entry_id===f.ids[k]));
 if(!key){cases.push({case:'GENUINE_DIAGNOSTIC',status:'NOT_PROVEN',generated_link:true});return;}
 await clickReview(page,'#gfbrc-new-diagnostic a',key,'GENUINE_DIAGNOSTIC');
}
(async()=>{
 let browser;
 try{
  browser=await chromium.launch({executablePath:process.env.BRC_CHROME,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
  stage='ADMIN';const admin=(await login(browser,'admin')).page;
  const d=await prepare(admin,'ADMIN_PREPARE');let before=snapshot();
  await clickReview(admin,'#gfbrc-zero-review a','A','ADMIN_GENERATED');
  await diagnostic(admin,d);
  const stale=await clickReview(admin,'#gfbrc-zero-review a','D','STALE_BEFORE');
  record('ADMIN_READ_ONLY',{unchanged:snapshot()===before},snapshot()===before);
  stage='VIEWER';const viewer=(await login(browser,'viewer')).page;
  await prepare(viewer,'VIEWER_PREPARE');before=snapshot();
  await clickReview(viewer,'#gfbrc-zero-review a','A','VIEWER_GENERATED');
  record('VIEWER_READ_ONLY',{unchanged:snapshot()===before},snapshot()===before);
  stage='DENIED';const denied=(await login(browser,'denied')).page;
  before=snapshot();
  const visible=await denied.locator('#adminmenu a[href*="page=gf_entries"]').count();
  const content=await denied.locator('body').innerText();
  const none=!Object.values(f.markers).some(marker=>content.includes(marker));
  record('DENIED_ORDINARY_UI',{entry_menu_absent:visible===0,fixture_content_absent:none,unchanged:snapshot()===before},visible===0&&none&&snapshot()===before);
  stage='STALE';
  // Revisit only the unchanged URL that the authorized administrator actually opened.
  state('trash');before=snapshot();await admin.goto(stale,{waitUntil:'domcontentloaded'});
  const text=await admin.evaluate(()=>document.body.innerText+'\n'+Array.from(document.querySelectorAll('input,textarea')).map(x=>x.value).join('\n'));
  const found=Object.keys(f.markers).filter(k=>text.includes(f.markers[k]));
  const u=new URL(admin.url()),fallback=u.origin===base&&u.searchParams.get('page')==='gf_entries'&&u.searchParams.get('id')===String(f.form)&&u.searchParams.get('view')!=='entry'&&!u.searchParams.has('lid');
  const unchanged=snapshot()===before;
  record('TRASHED_GENERATED_TARGET',{observed:found.join('.')||'NONE',list_fallback:fallback,unchanged},(found.length===0||eq(found,['D'])||fallback)&&unchanged);
  state('delete');before=snapshot();await admin.goto(stale,{waitUntil:'domcontentloaded'});
  await witness(admin,'DELETED_GENERATED_TARGET',null);
  record('STALE_READ_ONLY',{unchanged:snapshot()===before},snapshot()===before);
 }catch(e){record('SCENARIO_EXECUTION_ERROR',{stage},false);console.error('Focused scenario incomplete',e.name);}
 finally{
  if(browser)await browser.close();
  const report={scenario:'gfbrc13-native-entry-review',scenario_source_sha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),cases};
  fs.writeFileSync(path.join(lab,'focused-result.json'),JSON.stringify(report));
 }
 if(failed)process.exitCode=1;
})();
