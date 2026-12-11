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
  for(const key of ['confirmed','mixed','unknown','healthy','excluded','invalid','truncated']){
    const data=cases[key];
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
      await diag.filter({hasText:data.classification}).waitFor({timeout:12000});
      await page.waitForFunction(()=>!document.querySelector('#gfbrc-new-prepare').disabled);
      const text=await diag.innerText();
      assert.equal(intercepted,1);
      assert.ok(text.includes(words.notice),'diagnostic evidence boundary missing');
      assert.equal(text.includes(words.confirmed),['confirmed','truncated'].includes(key),'wrong confirmed label: '+key);
      assert.equal(text.includes(words.possible),key==='mixed','wrong provisional label: '+key);
      assert.equal(text.includes(words.unknown),['mixed','unknown','invalid'].includes(key),'wrong uncertainty notice: '+key);
      if(['unknown','invalid','healthy','excluded'].includes(key))assert.equal(await diag.locator('a').count(),0,'Invented diagnostic detail');
      if(key==='truncated'){
        assert.equal(await diag.locator('a').count(),10);
        assert.ok(text.includes(fa?'فقط 10 مورد نخست از 12':'Only the first 10 of 12'));
      }
      const risk=await diag.getAttribute('data-risk');
      assert.equal(risk,String(['confirmed','mixed','unknown','invalid','truncated'].includes(key)));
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
      assert.ok(!/%(?:\d+\$)?[ds]/.test(text),'unexpanded translation placeholder');
      assert.equal(await page.locator('#gfbrc-new-ack').isVisible(),false);
      assert.equal(readState(),before,'diagnostic presentation changed NEW state');
      console.log('PASS_DIAGNOSTIC_RENDER_'+locale+'_'+key.toUpperCase());
    }finally{await page.unroute('**/admin-ajax.php',handler);}
  }
}
module.exports={checkDiagnosticRendering};
