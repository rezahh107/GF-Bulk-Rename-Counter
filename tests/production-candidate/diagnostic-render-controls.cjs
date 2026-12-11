/* Presentation-only response replays against the real installed browser UI. */
'use strict';
const assert=require('node:assert/strict');
async function checkDiagnosticRendering(page,cases,locale,readState){
  assert.ok(['fa_IR','en_US'].includes(locale));
  const fa=locale==='fa_IR';
  const words=fa?{
    confirmed:'موارد جاافتادگی مشاهده‌شده:',
    possible:'موارد احتمالی جاافتادگی، تأییدنشده:',
    unknown:'دریافت کامل قابل تأیید نیست.',
    notice:'ACK همچنان تصمیمی صریح و جداگانه است.'
  }:{
    confirmed:'Observed omissions:',
    possible:'Possible omissions, not confirmed:',
    unknown:'no complete receipt claim can be made.',
    notice:'ACK remains a separate explicit decision.'
  };
  const before=readState();
  const diag=page.locator('#gfbrc-new-diagnostic');
  const prepare=page.locator('#gfbrc-new-prepare');
  // The authentic crosscheck producer emits four independently derived cases.
  // Additional bounded envelopes below are presentation-only controls; do
  // not claim their synthetic counts or IDs were observed in the real GF DB.
  for(const key of ['confirmed','mixed','unknown','healthy'])
    assert.ok(cases[key] && typeof cases[key]==='object','Missing authentic witness: '+key);
  const fixtureId=cases.confirmed.discrepancies[0].entry_id;
  assert.ok(Number.isSafeInteger(fixtureId) && fixtureId>0);
  const synthetic={
    excluded:{...cases.healthy,classification:'EXPECTED_EXCLUSION',excluded_entries:1,
      mismatch_count:0,discrepancies:[]},
    invalid:{...cases.unknown,classification:'UNRECOGNIZED',eligible_entries:-1},
    invalid_detail:{...cases.mixed,mismatch_count:1,
      discrepancies:[{...cases.mixed.discrepancies[0],slot:-1}]},
    truncated:{...cases.confirmed,eligible_entries:12,eligible_files:12,
      mismatch_count:12,discrepancies:Array.from({length:10},(_,i)=>({
        entry_id:fixtureId+i,reason:'eligible_entry_missing_from_NEW_selection'
      }))}
  };
  for(const key of ['confirmed','mixed','unknown','healthy','excluded','invalid','invalid_detail','truncated']){
    const data=Object.hasOwn(synthetic,key)?synthetic[key]:cases[key];
    assert.ok(data && typeof data==='object');
    let intercepted=0;
    const handler=async route=>{
      if(!(route.request().postData()||'').includes('action=gfbrc_new_prepare')){
        await route.continue();return;
      }
      intercepted++;
      await route.fulfill({status:200,contentType:'application/json',
        body:JSON.stringify({success:true,data:{
          op:null,entries:0,files:0,zero_entries:0,zero_entry_ids:[],
          form_id:Number(new URL(page.url()).searchParams.get('id')),zero:true,first:false,expires:0,
          diagnostic:data
        }})});
    };
    await page.route('**/admin-ajax.php',handler);
    try{
      await prepare.click();
      await diag.filter({hasText:key==='invalid'?'INCONCLUSIVE':data.classification}).waitFor({timeout:12000});
      await page.waitForFunction(()=>!document.querySelector('#gfbrc-new-prepare').disabled);
      const text=await diag.innerText();
      assert.equal(intercepted,1);
      assert.ok(text.includes(words.notice),'diagnostic evidence boundary missing');
      assert.equal(text.includes(words.confirmed),['confirmed','truncated'].includes(key),'wrong confirmed label: '+key);
      assert.equal(text.includes(words.possible),key==='mixed','wrong provisional label: '+key);
      assert.equal(text.includes(words.unknown),['mixed','unknown','invalid','invalid_detail'].includes(key),'wrong uncertainty notice: '+key);
      if(['unknown','invalid','invalid_detail','healthy','excluded'].includes(key))assert.equal(await diag.locator('a').count(),0,'Invented diagnostic detail');
      if(key==='truncated'){
        assert.equal(await diag.locator('a').count(),10);
        const actualIds=await diag.locator('a').evaluateAll(links=>links.map(link=>new URL(link.href).searchParams.get('lid')));
        assert.deepEqual(actualIds,data.discrepancies.map(item=>String(item.entry_id)),'Wrong bounded detail identity');
        assert.ok(text.includes(fa?'فقط 10 مورد نخست از 12':'Only the first 10 of 12'));
      }
      const risk=await diag.getAttribute('data-risk');
      assert.equal(risk,String(['confirmed','mixed','unknown','invalid','invalid_detail','truncated'].includes(key)));
      if(risk==='true')assert.ok(text.includes(fa?'حتی در صورت باقی‌ماندن مغایرت':'even if the discrepancy remains'),'Missing ACK risk consequence');
      if(['confirmed','mixed'].includes(key)){
        const item=data.discrepancies[0];
        assert.ok(item && Number.isSafeInteger(item.entry_id) && typeof item.field_id==='string');
        const details=fa?
          'ورودی '+item.entry_id+'، فیلد '+item.field_id+'، جایگاه '+(item.slot+1):
          'Entry '+item.entry_id+', field '+item.field_id+', occurrence '+(item.slot+1);
        assert.ok(text.includes(details),'omission identity hidden: '+key);
        const link=diag.locator('a').first();
        const href=new URL(await link.getAttribute('href'));
        assert.equal(href.origin,new URL(page.url()).origin);
        assert.equal(href.searchParams.get('id'),new URL(page.url()).searchParams.get('id'));
        assert.equal(href.searchParams.get('lid'),String(item.entry_id));
        assert.equal(href.searchParams.get('view'),'entry');
        if(key==='mixed') assert.ok(text.includes(fa?'احتمال جاافتادگی':'possibly missing'),'detail promoted to definite omission');
        else assert.ok(!text.includes(fa?'احتمال جاافتادگی':'possibly missing'));
      }
      if(key==='invalid')assert.ok(!text.includes('UNRECOGNIZED'),'Raw invalid classification displayed');
      assert.ok(!/%(?:\d+\$)?[ds]/.test(text),'unexpanded translation placeholder');
      assert.equal(await page.locator('#gfbrc-new-ack').isVisible(),false);
      assert.equal(readState(),before,'diagnostic presentation changed NEW state');
      console.log('PASS_DIAGNOSTIC_RENDER_'+locale+'_'+key.toUpperCase());
    }finally{await page.unroute('**/admin-ajax.php',handler);}
  }
}
module.exports={checkDiagnosticRendering};
