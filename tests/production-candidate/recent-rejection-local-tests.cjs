/* Pure classifier tests; never presented as genuine browser or HTTP execution. */
'use strict';
const assert = require('node:assert/strict');
const {contracts, classify, requireRejection} = require('./recent-rejection.cjs');
let checks = 0;
for (const [label, [status, regex]] of Object.entries(contracts)) {
  const text = regex.source.includes('^0') ? '0' :
    regex.source.replace(/\\[swd]/g, 'x').replace(/\\/g, '').replace(/[\^$|()[\]{}?+*]/g, '').replace(/\./g, '.');
  if (!regex.test(text)) throw new Error('Invalid local contract fixture: ' + label + ' / ' + text);
  requireRejection(label, status, text, 'text/plain');
  assert.equal(classify(label, 500, text, 'text/plain').kind, 'UNEXPECTED_HTTP_500');
  assert.equal(classify(label, 200, text, 'text/plain').ok, false);
  assert.equal(classify(label, status, text, 'application/zip').ok, false);
  assert.equal(classify(label, status, 'unexpected unrelated error', 'text/html').ok, false);
  checks += 5;
}
assert.equal(classify('not-covered', 422, 'anything', 'text/plain').kind, 'INVALID_TEST_SETUP');
checks++;
console.log('PASS_LOCAL_REJECTION_CLASSIFICATION', checks, 'source-backed-contract-test-evaluations');

// Component-only independent fixed examples, not evidence of the real host.
const {hostGate, activationValid, classifyHost}=require('./recent-rejection.cjs');
const {responseFacts}=require('./recent-host-confirmation.cjs');
const id={repo:'rezahh107/GF-Bulk-Rename-Counter',pr:56,head:'a'.repeat(40),tree:'b'.repeat(40),run:'11',attempt:'2'};
const valid={...id,case_id:'unauthenticated ZIP',phase:'preflight',producer:'installed-host-observer-and-playwright-http',request_id:'d'.repeat(32),wordpress:'6.8.3',php:'8.2.35',action:'gfbrc_flat_zip_download',request_path:'/wp-admin/admin-post.php',method:'POST',anonymous:true,authenticated_handler:true,nopriv_handler:false,host_blob:'f880c41ac26a0cb35f28c9a1362eb5109886cf5a',die_handler_blob:'ac5650ec5df3c9c17d674d18a1effdf4154ada88',product_blob:'d9cdfa2d565c0379884cf1061c3f1b2ee0a6d3dd',origin:'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER',default_handler:true,actual_status:400,response_type:'HTML',response_reason:'WP_DEFAULT_EMPTY_DIE',delivery:'NO_PROTECTED_CONTENT',response_bytes:4000,response_sha256:'c'.repeat(64),observation_stage:'HOST_RESPONSE_OBSERVED',chromium_version:'144.0.0.1',playwright_version:'1.55.0'};
const digest='e'.repeat(64), activated={...id,case_id:valid.case_id,producer:'host-activation-gate',preflight_sha256:digest,ok:true,kind:valid.origin,expected_status:400,expected_origin:valid.origin};
const browser={...valid,phase:'browser',request_id:'f'.repeat(32)};
assert.equal(hostGate(valid,id,'preflight').ok,true);
assert.equal(classifyHost(browser,valid,activated,id,digest).ok,true);
assert.equal(classify('unauthenticated ZIP',400,'','text/html').ok,false);
assert.equal(classifyHost(browser,null,activated,id,digest).ok,false);
assert.equal(classifyHost(browser,valid,null,id,digest).ok,false);
assert.equal(hostGate({...valid,actual_status:500},id,'preflight').kind,'UNEXPECTED_HTTP_500');
console.log('PASS_HR_N01_HTTP500_REJECTED');
const zip=responseFacts(200,{'content-type':'text/html'},Buffer.from([0x50,0x4b,3,4,0]));
assert.equal(zip.delivery,'PROTECTED_CONTENT_DELIVERED');
assert.equal(hostGate({...valid,...zip},id,'preflight').kind,'SUCCESSFUL_UNAUTHORIZED_DELIVERY');
assert.equal(hostGate({...valid,actual_status:200},id,'preflight').ok,false);
console.log('PASS_HR_N02_UNAUTHORIZED_DELIVERY_REJECTED');
for(const [k,v] of Object.entries({head:'f'.repeat(40),tree:'f'.repeat(40),run:'12',attempt:'3',case_id:'other',repo:'wrong',pr:57,host_blob:'f'.repeat(40),product_blob:'f'.repeat(40),wordpress:'6.8.4',response_sha256:null,request_id:null,origin:'OTHER_WP_DIE',authenticated_handler:false,nopriv_handler:true})) assert.equal(hostGate({...valid,[k]:v},id,'preflight').ok,false,k);
assert.equal(activationValid(valid,activated,id,'f'.repeat(64)),false);
assert.equal(classifyHost({...browser,run:'12'},valid,activated,id,digest).ok,false);
console.log('PASS_HR_N03_MISMATCHED_EVIDENCE_REJECTED');
for(const s of [401,403,404,405,422,429]) assert.equal(hostGate({...valid,actual_status:s},id,'preflight').ok,false);
console.log('PASS_HR_N04_ARBITRARY_4XX_REJECTED');
assert.equal(hostGate({...valid,origin:'OTHER_WP_DIE'},id,'preflight').ok,false);
assert.equal(classify('denied uses another session preview',403,'Not authorized','text/html').kind,'EXPECTED_PRODUCT_REJECTION');
assert.equal(classify('denied uses another session preview',400,'Not authorized','text/html').ok,false);
const css='html { background: #fff; }';
const empty=`<!DOCTYPE html><html lang="en-US"><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name='robots' content='max-image-preview:large, noindex, follow' /><title>WordPress &rsaquo; Error</title><style type="text/css">${css}</style></head><body id="error-page"><div class="wp-die-message"></div></body></html>`;
assert.equal(responseFacts(400,{'content-type':'text/html; charset=UTF-8'},Buffer.from(empty),css).delivery,'NO_PROTECTED_CONTENT');
assert.equal(responseFacts(400,{'content-type':'text/html'},Buffer.from(empty+'unexpected'),css).delivery,'UNKNOWN');
assert.equal(responseFacts(400,{'content-type':'text/html'},Buffer.from(empty.replace('></div>','>Not authorized</div>')),css).delivery,'UNKNOWN');
assert.equal(responseFacts(400,{'content-type':'text/html'},Buffer.from(empty.replace(css,css+' unexpected')),css).delivery,'UNKNOWN');
console.log('PASS_HR_N05_HOST_PRODUCT_DISTINCT');
console.log('PASS_HR_COMPONENT_CONDITIONAL_ACTIVATION');
