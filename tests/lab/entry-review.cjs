/* Exact installed package, authentic synthetic GF data and native browser navigation. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),cp=require('node:child_process');
const {chromium}=require('playwright-core');
const {chooseIntent}=require('../production-candidate/intent-choice.cjs');
const lab=process.env.BRC_LAB_DIR,base=process.env.BRC_BASE_URL;
const f=JSON.parse(fs.readFileSync(path.join(lab,'entry-review-fixture.json'),'utf8'));
const cases=[];let failed=false;let stage='START';
function record(caseName,values,ok){cases.push({case:caseName,...values,passed:!!ok});if(!ok)failed=true;}
function state(action='read'){
 return cp.execFileSync('php',[process.env.BRC_WP_CLI,'--path='+process.env.BRC_WP_PATH,'--user=bootstrap_admin','eval-file','tests/lab/scenario.php'],{env:{...process.env,BRC_REVIEW_ACTION:action},encoding:'utf8',timeout:30000}).trim();
}
const sorted=a=>a.slice().sort((x,y)=>x-y);
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
function url(form,id){const u=new URL('/wp-admin/admin.php',base);u.search=new URLSearchParams({page:'gf_entries',view:'entry',id:String(form),lid:String(id)});return u.href;}
async function inventory(page,form,expected,entries,files,label){
 await page.goto(base+'/wp-admin/admin.php?page=gf_entries&id='+form,{waitUntil:'domcontentloaded'});
 await chooseIntent(page,'new');
 const wait=page.waitForResponse(r=>r.url().includes('admin-ajax.php')&&r.request().postData()?.includes('action=gfbrc_new_prepare'));
 await page.locator('#gfbrc-new-prepare').click();
 const response=await wait,j=await response.json(),data=j.data;
 await page.locator('#gfbrc-zero-review summary').click({timeout:10000});
 const links=await page.locator('#gfbrc-zero-review a').evaluateAll(a=>a.map(x=>x.href));
 const linkIds=links.map(x=>Number(new URL(x).searchParams.get('lid')));
 const formBound=links.every(x=>new URL(x).origin===base&&new URL(x).searchParams.get('id')===String(form));
 const sameIds=Array.isArray(data?.zero_entry_ids)&&eq(sorted(data.zero_entry_ids),sorted(expected));
 const sameLinks=eq(sorted(linkIds),sorted(expected));
 const counts=j.success===true&&data.form_id===form&&data.entries===entries&&data.files===files&&data.zero_entries===expected.length&&typeof data.op==='string';
 const noZip=files===0?!await page.locator('#gfbrc-new-download').isVisible():await page.locator('#gfbrc-new-download').isVisible();
 // Record exact IDs (independent synthetic inventory vs server and DOM) as separate bounded fields.
 record(label,{form,expected_count:expected.length,actual_count:linkIds.length,expected_ids:expected.join('.'),
  server_ids:Array.isArray(data?.zero_entry_ids)?(data.zero_entry_ids.join('.')||'NONE'):'NONE',dom_ids:linkIds.join('.')||'NONE',
  form_bound:formBound,counts,zip_control_correct:noZip},sameIds&&sameLinks&&formBound&&counts&&noZip);
 return links;
}
async function observe(page,target,label,expected=null){
 const response=await page.goto(target,{waitUntil:'domcontentloaded',timeout:25000});
 const raw=await response.text();
 const dom=await page.evaluate(()=>document.body.innerText+'\n'+Array.from(document.querySelectorAll('input,textarea')).map(e=>e.value).join('\n'));
 const found=Object.keys(f.markers).filter(k=>dom.includes(f.markers[k])||raw.includes(f.markers[k]));
 const workspace=await page.locator('#gfbrc-entries-workspace').count();
 const correct=expected===null?found.length===0:found.length===1&&found[0]===expected;
 record(label,{status:response.status(),found:found.join('.')||'NONE',expected:expected||'NONE',workspace_absent:workspace===0,body_checked:true,dom_checked:true},correct&&workspace===0);
}
(async()=>{
 let browser;
 try{
   browser=await chromium.launch({executablePath:process.env.BRC_CHROME,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
   const contexts={};
   for(const role of ['admin','viewer','denied']){
     const ctx=await browser.newContext();
     await ctx.addCookies(JSON.parse(fs.readFileSync(path.join(lab,'entry-review-'+role+'.json'),'utf8')));
     contexts[role]=ctx;
     const page=await ctx.newPage();
     await page.goto(base+'/wp-admin/profile.php',{waitUntil:'domcontentloaded'});
     const logged=await page.locator('#wp-admin-bar-my-account').count()===1;
     record('SESSION_'+role.toUpperCase(),{authenticated:logged},logged);
     await page.close();
   }
   stage='MIXED';
   const admin=await contexts.admin.newPage();
   const mixed=await inventory(admin,f.mixed,f.mixed_expected,4,2,'MIXED_EXACT_SET');
   // Actual generated link click, not URL construction alone.
   const aUrl=mixed.find(x=>new URL(x).searchParams.get('lid')===String(f.a));
   const link=admin.locator('#gfbrc-zero-review a[href="'+aUrl+'"]');
   const [detail]=await Promise.all([contexts.admin.waitForEvent('page'),link.click()]);
   await detail.waitForLoadState('domcontentloaded');
   const actualURL=detail.url();
   const actualText=await detail.evaluate(()=>document.body.innerText+'\n'+Array.from(document.querySelectorAll('input,textarea')).map(x=>x.value).join('\n'));
   const positive=actualText.includes(f.markers.A)&&!Object.entries(f.markers).some(([k,v])=>k!=='A'&&actualText.includes(v));
   record('GENERATED_LINK_CLICK',{target_correct:actualURL===url(f.mixed,f.a),identity_correct:positive,workspace_absent:await detail.locator('#gfbrc-entries-workspace').count()===0},positive&&actualURL===url(f.mixed,f.a)&&await detail.locator('#gfbrc-entries-workspace').count()===0);
   await detail.close();
   stage='ZERO_ONLY';
   const zero=await inventory(admin,f.zero,f.zero_expected,2,0,'ZERO_ONLY_EXACT_SET');
   stage='DETAIL_NAVIGATION';
   const before=state();
   await observe(admin,mixed.find(x=>new URL(x).searchParams.get('lid')===String(f.c)),'ADMIN_EXCLUDED_ENTRY','C');
   const viewer=await contexts.viewer.newPage();
   await observe(viewer,zero.find(x=>new URL(x).searchParams.get('lid')===String(f.e)),'AUTHORIZED_VIEWER','E');
   const denied=await contexts.denied.newPage();
   await observe(denied,url(f.mixed,f.a),'SIGNED_IN_DENIED');
   // Controlled, synthetic mismatched and invalid identity inputs only.
   await observe(admin,url(f.mixed,f.x),'FOREIGN_FORM_IDENTITY');
   await observe(admin,url(f.mixed,0),'INVALID_IDENTITY');
   await observe(admin,url(f.mixed,999999999),'NONEXISTENT_IDENTITY');
   // Trash may be legitimately reviewable by a privileged host user; observe
   // actual identity or denial, but never count a different Entry as acceptable.
   const trash=await admin.goto(url(f.mixed,f.trash),{waitUntil:'domcontentloaded'});
   const raw=await trash.text(),dom=await admin.evaluate(()=>document.body.innerText+'\n'+Array.from(document.querySelectorAll('input,textarea')).map(x=>x.value).join('\n'));
   const found=Object.keys(f.markers).filter(k=>dom.includes(f.markers[k])||raw.includes(f.markers[k]));
   record('TRASHED_ENTRY',{status:trash.status(),found:found.join('.')||'NONE',workspace_absent:await admin.locator('#gfbrc-entries-workspace').count()===0},(found.length===0||eq(found,['T']))&&await admin.locator('#gfbrc-entries-workspace').count()===0);
   const stale=mixed.find(x=>new URL(x).searchParams.get('lid')===String(f.deleted));
   await observe(admin,stale,'STALE_LINK_BEFORE_DELETE','D');
   const unchanged=state()===before;
   record('READ_NAVIGATION_STATE_UNCHANGED',{unchanged},unchanged);
   stage='DELETE_CONTROL';
   state('delete');
   await observe(admin,stale,'STALE_PERMANENTLY_DELETED');
 }catch(e){record('SCENARIO_EXECUTION_ERROR',{observed:true,stage},false);console.error('Focused scenario did not complete',e.name);}
 finally{
   if(browser)await browser.close();
   const report={scenario:'gfbrc13-native-entry-review',scenario_source_sha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),cases};
   fs.writeFileSync(path.join(lab,'focused-result.json'),JSON.stringify(report));
 }
 if(failed)process.exitCode=1;
})();
