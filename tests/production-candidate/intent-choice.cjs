'use strict';
async function chooseIntent(page,mode) {
  const button=page.locator('[data-gfbrc-intent="'+mode+'"]');
  if(await button.getAttribute('aria-pressed')!=='true')await button.click();
  const panel=page.locator('#gfbrc-'+mode+'-panel');
  await panel.waitFor({state:'visible',timeout:15000});
  if(await button.getAttribute('aria-pressed')!=='true')throw Error('Intent not selected: '+mode);
  return panel;
}
module.exports={chooseIntent};
