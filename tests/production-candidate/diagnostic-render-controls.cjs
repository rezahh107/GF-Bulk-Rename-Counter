/* Presentation-only response replays against the real installed browser UI. */
'use strict';
const assert=require('node:assert/strict');
async function checkDiagnosticRendering(page,cases,locale,readState,source){
  assert.ok(['fa_IR','en_US'].includes(locale));
  assert.ok(['GF_EVALUATOR_REPLAY','SYNTHETIC_REPLAY'].includes(source));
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
  // The real GF evaluator and synthetic localization caller each supply four
  // cases. These are response replays, not new GF observations. The additional
  // four envelopes are derived synthetic presentation controls in both calls.
  for(const key of ['confirmed','mixed','unknown','healthy'])
    assert.ok(cases[key] && typeof cases[key]==='object','Missing replay input: '+key);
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
      const origin=Object.hasOwn(synthetic,key)?'SYNTHETIC_DERIVED':source;
      console.log('PASS_DIAGNOSTIC_RENDER_'+locale+'_'+key.toUpperCase()+' '+source+' '+origin);
    }finally{await page.unroute('**/admin-ajax.php',handler);}
  }
  if(source==='SYNTHETIC_REPLAY'){
    // The real Prepare producer distinguishes an empty first baseline from
    // a later empty no-op. Replay the two contradictory envelopes only;
    // authentic positive cases are exercised by the existing NEW suites.
    const cfg=JSON.parse(await page.locator('#gfbrc-new-config').textContent());
    for(const [key,op,first,expires] of [
      ['INITIAL_WITHOUT_OP',null,true,0],
      ['LATER_EMPTY_WITH_OP','a'.repeat(32),false,900]
    ]){
      let intercepted=0;
      const handler=async route=>{
        if(!(route.request().postData()||'').includes('action=gfbrc_new_prepare')){
          await route.continue();return;
        }
        intercepted++;
        await route.fulfill({status:200,contentType:'application/json',
          body:JSON.stringify({success:true,data:{op,first,expires,
            entries:0,files:0,zero_entries:0,zero_entry_ids:[],
            form_id:cfg.form,zero:true,diagnostic:cases.healthy}})});
      };
      await page.route('**/admin-ajax.php',handler);
      try{
        await prepare.click();
        await page.waitForFunction(()=>!document.querySelector('#gfbrc-new-prepare').disabled);
        assert.equal(intercepted,1);
        assert.ok((await page.locator('#gfbrc-new-result').innerText()).includes(cfg.text.zero_gap),
          'Contradictory empty Prepare envelope accepted: '+key);
        assert.equal(await page.locator('#gfbrc-new-ack').isVisible(),false);
        assert.equal(await page.locator('#gfbrc-new-download').isVisible(),false);
        assert.equal(readState(),before,'Prepare response replay changed NEW state');
        console.log('PASS_PREPARE_STATE_REPLAY_'+locale+'_'+key);
      }finally{await page.unroute('**/admin-ajax.php',handler);}
    }
  }
}
module.exports={checkDiagnosticRendering};
