/* Pure classifier tests; never presented as genuine browser or HTTP execution. */
'use strict';
const assert = require('node:assert/strict');
const {contracts, classify, requireRejection} = require('./recent-rejection.cjs');
const testCss='html { background: #fff; }';
function fixturePage(message){
  const pageFixture=`<!DOCTYPE html><html lang="en-US"><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name='robots' content='max-image-preview:large, noindex, follow' /><title>Flat ZIP download not available</title><style type="text/css">${testCss}</style></head><body id="error-page"><div class="wp-die-message">${message}</div></body></html>`;
  return pageFixture;
}
const fixedMessages={
  "STALE": "Recent N changed, expired or was already used. Check again before downloading.",
  "INVALID_RECENT": "Invalid Recent N request",
  "INVALID_DOWNLOAD": "Invalid download request",
  "AMBIGUOUS": "Ambiguous Entry selection",
  "POST_REQUIRED": "POST required",
  "AJAX_ZERO": "0",
  "NOT_AUTHORIZED": "Not authorized",
  "INCOMPLETE_SELECTION": "Could not verify the complete Recent N selection",
  "RESOURCE_LIMIT": "Recent N exceeds available memory, time or temporary space. Try fewer Entries.",
  "PREPARE_STALE": "Cannot prepare flat ZIP: Recent N changed, expired or was already used. Check again before downloading.",
  "MISSING_UPLOAD": "Referenced upload missing or unreadable"
};
const fixedCases=[
  [
    "same-session replay",
    422,
    "HTML",
    "STALE"
  ],
  [
    "forged count",
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  [
    "different valid count",
    422,
    "HTML",
    "STALE"
  ],
  [
    "forged token",
    422,
    "HTML",
    "STALE"
  ],
  [
    "bad nonce",
    403,
    "HTML",
    "INVALID_DOWNLOAD"
  ],
  [
    "checked-row conflict",
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  [
    "filter conflict",
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  [
    "ALL conflict",
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  [
    "reverse mode conflict",
    400,
    "HTML",
    "AMBIGUOUS"
  ],
  [
    "out of range",
    422,
    "JSON_ERROR",
    "INVALID_RECENT"
  ],
  [
    "GET download",
    405,
    "HTML",
    "POST_REQUIRED"
  ],
  [
    "unauthenticated preview",
    400,
    "AJAX_ZERO",
    "AJAX_ZERO"
  ],
  [
    "signed-in without Entry permission",
    422,
    "JSON_ERROR",
    "INVALID_DOWNLOAD"
  ],
  [
    "viewer uses another session preview",
    422,
    "HTML",
    "STALE"
  ],
  [
    "denied uses another session preview",
    403,
    "HTML",
    "NOT_AUTHORIZED"
  ],
  [
    "other form with its own nonce",
    422,
    "HTML",
    "STALE"
  ],
  [
    "expired preview",
    422,
    "HTML",
    "STALE"
  ],
  [
    "changed status",
    422,
    "HTML",
    "STALE"
  ],
  [
    "short-selection",
    422,
    "JSON_ERROR",
    "INCOMPLETE_SELECTION"
  ],
  [
    "meta-read",
    422,
    "JSON_ERROR",
    "INCOMPLETE_SELECTION"
  ],
  [
    "memory",
    422,
    "JSON_ERROR",
    "RESOURCE_LIMIT"
  ],
  [
    "same-size source changed before ZIP",
    422,
    "HTML",
    "STALE"
  ],
  [
    "same-size source changed after ZIP",
    422,
    "HTML",
    "PREPARE_STALE"
  ],
  [
    "missing source",
    422,
    "JSON_ERROR",
    "MISSING_UPLOAD"
  ],
  [
    "committed file-free members",
    422,
    "HTML",
    "STALE"
  ]
];
let checks=0;
for(const [label,status,shape,key] of fixedCases){
  const message=fixedMessages[key], body=shape==='HTML'?fixturePage(message):shape==='JSON_ERROR'?JSON.stringify({success:false,data:{message}}):'0';
  const headers={'content-type':shape==='JSON_ERROR'?'application/json':'text/html'};
  requireRejection(label,status,body,headers,testCss);
  assert.equal(classify(label,500,body,headers,testCss).kind,'UNEXPECTED_HTTP_500');
  assert.equal(classify(label,200,body,headers,testCss).ok,false);
  assert.equal(classify(label,status,body,{...headers,'content-disposition':'attachment'},testCss).ok,false);
  assert.equal(classify(label,status,body+'extra',headers,testCss).ok,false);
  checks+=5;
}
assert.equal(classify('not-covered',422,'anything','text/plain').kind,'INVALID_TEST_SETUP');checks++;
console.log('PASS_LOCAL_REJECTION_CLASSIFICATION',checks,'source-backed-contract-test-evaluations');
assert.equal(classify('out of range',422,'{"success":true,"data":{"message":"Invalid Recent N request"}}','application/json').ok,false);
assert.equal(classify('out of range',422,'{"success":false,"data":{"message":"Invalid Recent N request","extra":1}}','application/json').ok,false);
assert.equal(classify('GET download',405,'POST required','text/html',testCss).ok,false);
assert.equal(classify('GET download',405,fixturePage('POST required').replace(testCss,'different css'),'text/html',testCss).ok,false);
console.log('PASS_ORDINARY_SEMANTIC_COMPONENT');

// Component-only independent fixed examples, not evidence of the real host.
const {hostGate, activationValid, classifyHost}=require('./recent-rejection.cjs');
const {responseFacts}=require('./recent-host-confirmation.cjs');
const id={repo:'rezahh107/GF-Bulk-Rename-Counter',event:'pull_request',pr:56,head:'a'.repeat(40),tree:'b'.repeat(40),run:'11',attempt:'2'};
const valid={...id,case_id:'unauthenticated ZIP',phase:'preflight',producer:'installed-host-observer-and-playwright-http',request_id:'d'.repeat(32),wordpress:'6.8.3',php:'8.2.35',action:'gfbrc_flat_zip_download',request_path:'/wp-admin/admin-post.php',method:'POST',anonymous:true,authenticated_handler:true,nopriv_handler:false,host_blob:'f880c41ac26a0cb35f28c9a1362eb5109886cf5a',die_handler_blob:'ac5650ec5df3c9c17d674d18a1effdf4154ada88',product_blob:'79d2e7ac2b49f04eb41fd3e1cffd4c4ea99fad2a',origin:'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER',default_handler:true,actual_status:400,response_type:'HTML',response_reason:'WP_DEFAULT_EMPTY_DIE',delivery:'NO_PROTECTED_CONTENT',response_bytes:4000,response_sha256:'c'.repeat(64),observation_stage:'HOST_RESPONSE_OBSERVED',chromium_version:'144.0.0.1',playwright_version:'1.55.0'};
const digest='e'.repeat(64), activated={...id,case_id:valid.case_id,producer:'host-activation-gate',preflight_sha256:digest,ok:true,kind:valid.origin,expected_status:400,expected_origin:valid.origin};
const browser={...valid,phase:'browser',request_id:'f'.repeat(32)};
assert.equal(hostGate(valid,id,'preflight').ok,true);
const {eventIdentity}=require('./recent-host-confirmation.cjs');
const repo=id.repo, env={GITHUB_ACTIONS:'true',GITHUB_REPOSITORY:repo,GITHUB_WORKFLOW:'Native WordPress ZIP qualification',GITHUB_JOB:'authentic-zip',BRC_CANDIDATE_HEAD:id.head,GITHUB_EVENT_NAME:'pull_request'};
const prEvent={number:71,pull_request:{head:{sha:id.head,repo:{full_name:repo}},base:{ref:'main',repo:{full_name:repo}}}};
assert.deepEqual(eventIdentity(env,prEvent,id.head),{event:'pull_request',pr:71});
const dispatchEnv={...env,GITHUB_EVENT_NAME:'workflow_dispatch',GITHUB_SHA:id.head,GITHUB_REF:'refs/heads/fix/candidate'};
assert.deepEqual(eventIdentity(dispatchEnv,{repository:{full_name:repo}},id.head),{event:'workflow_dispatch',pr:null});
for(const x of [{...env,GITHUB_EVENT_NAME:'push'},{...env,GITHUB_WORKFLOW:'Focused WordPress engineering laboratory'},{...env,BRC_CANDIDATE_HEAD:'f'.repeat(40)}])assert.throws(()=>eventIdentity(x,prEvent,id.head));
assert.throws(()=>eventIdentity(dispatchEnv,{repository:{full_name:'other/repo'}},id.head));
for(const binding of [{event:'pull_request',pr:71},{event:'workflow_dispatch',pr:null}]){
  const actual={...id,...binding};
  assert.equal(hostGate({...valid,...binding},actual,'preflight').ok,true);
  assert.equal(hostGate({...valid,...binding,event:'push'},actual,'preflight').ok,false);
}
console.log('PASS_FORMAL_EVENT_BINDING_COMPONENT');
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
assert.equal(classify('denied uses another session preview',403,fixturePage('Not authorized'),'text/html',testCss).kind,'EXPECTED_PRODUCT_REJECTION');
assert.equal(classify('denied uses another session preview',400,fixturePage('Not authorized'),'text/html',testCss).ok,false);
const css='html { background: #fff; }';
const empty=`<!DOCTYPE html><html lang="en-US"><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name='robots' content='max-image-preview:large, noindex, follow' /><title>WordPress &rsaquo; Error</title><style type="text/css">${css}</style></head><body id="error-page"><div class="wp-die-message"></div></body></html>`;
assert.equal(responseFacts(400,{'content-type':'text/html; charset=UTF-8'},Buffer.from(empty),css).delivery,'NO_PROTECTED_CONTENT');
assert.equal(responseFacts(400,{'content-type':'text/html'},Buffer.from(empty+'unexpected'),css).delivery,'UNKNOWN');
assert.equal(responseFacts(400,{'content-type':'text/html'},Buffer.from(empty.replace('></div>','>Not authorized</div>')),css).delivery,'UNKNOWN');
assert.equal(responseFacts(400,{'content-type':'text/html'},Buffer.from(empty.replace(css,css+' unexpected')),css).delivery,'UNKNOWN');
console.log('PASS_HR_N05_HOST_PRODUCT_DISTINCT');
console.log('PASS_HR_COMPONENT_CONDITIONAL_ACTIVATION');

// NC08 component controls; fixed examples independent of the candidate's reply.
// These observations are simulated only to exercise the decision consumer.
const {nc08Response,nc08Verdict}=require('./recent-rejection.cjs');
const ncId={repo:'rezahh107/GF-Bulk-Rename-Counter',event:'pull_request',pr:56,head:'1'.repeat(40),tree:'2'.repeat(40),run:'123',attempt:'1'};
const en='Invalid Recent N request', fa='درخواست دانلود ورودی‌های اخیر معتبر نیست.';
const envelope=message=>Buffer.from(JSON.stringify({success:false,data:{message}}));
const jsonHeaders={'content-type':'application/json; charset=UTF-8'};
function ncRecord(phase,locale,body=envelope(locale==='fa_IR'?fa:en),status=phase==='fault'?500:422,headers=jsonHeaders){
  const facts=nc08Response(status,headers,body);
  return {...ncId,control:'NC08',case_id:'NC08_OUT_OF_RANGE',phase,producer:'nc08-playwright-http-observer',evidence_class:'ACTUAL_CI_BROWSER_HTTP',
    request_id:(phase==='earlier'?'a':phase==='baseline'?'b':'c').repeat(32),form:phase==='earlier'?25:63,
    action:'gfbrc_recent_prepare',request_path:'/wp-admin/admin-ajax.php',request_count:501,expected_status:422,phase_expected_status:phase==='fault'?500:422,expected_kind:phase==='fault'?'NC08_INTENTIONAL_HTTP_500':'EXPECTED_PRODUCT_REJECTION',chromium_version:'144.0.0.1',playwright_version:'1.55.0',
    ...facts,observer_bound:true,state_ok:true,request_ok:true,actor_ok:true,actor_authenticated:true,actor_identity_ok:true,actor_session_ok:true,actor_form_capability:true,actor_full_access:false,nonce_ok:true,handler_ok:true,lab_state_ok:true,product_blob:'87f3713a255dfb4b5ddd00319e89aab284375728',instrumentation_sha256:phase==='earlier'?null:'d'.repeat(64),
    effective_locale:locale,site_locale:'en_US',user_locale:locale,runtime_locale:locale,translation_class:phase==='fault'?'NONE':locale==='fa_IR'?'FA':'EN',injected:phase==='fault',
    legacy_kind:phase==='fault'?'UNEXPECTED_HTTP_500':locale==='fa_IR'?'UNEXPECTED_REJECTION':'EXPECTED_PRODUCT_REJECTION',kind:phase==='fault'?'NC08_INTENTIONAL_HTTP_500':'EXPECTED_PRODUCT_REJECTION',status:'PASS'};
}
const earlier=ncRecord('earlier','en_US'), baseline=ncRecord('baseline','en_US'), persian=ncRecord('baseline','fa_IR');
const compare={record:earlier,form:25};
const verdict=(r,phase='baseline',form=63,prior=compare)=>nc08Verdict(r,ncId,form,phase,prior);
const pass='EXPECTED_PRODUCT_REJECTION';
assert.equal(verdict(earlier,'earlier',25,null),pass);
assert.equal(verdict(baseline),pass);
assert.equal(verdict(persian),pass);
// WP's default json_encode uses Unicode escapes, verified from the pinned PHP path.
const escaped=Buffer.from(envelope(fa).toString().replace(/[^\x00-\x7f]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0')));
assert.equal(verdict(ncRecord('baseline','fa_IR',escaped)),pass);
console.log('PASS_NC08_P01');
assert.equal(verdict({...baseline,actual_status:403}),'NC08_BASELINE_STATUS_MISMATCH');
console.log('PASS_NC08_N01');
assert.equal(verdict(ncRecord('baseline','en_US',envelope(en),422,{'content-type':'text/html'})),'NC08_BASELINE_RESPONSE_TYPE_MISMATCH');
assert.equal(verdict(ncRecord('baseline','en_US',Buffer.from('{"success":true,"data":{"message":"Invalid Recent N request"}}'))),'NC08_BASELINE_RESPONSE_TYPE_MISMATCH');
console.log('PASS_NC08_N02');
assert.equal(verdict(ncRecord('baseline','en_US',envelope('Unrelated error'))),'NC08_BASELINE_EXPECTED_MESSAGE_MISMATCH');
assert.notEqual(verdict({...baseline,translation_class:'FA'}),pass);
console.log('PASS_NC08_N03');
for(const r of [{...persian,effective_locale:'en_US'},{...persian,user_locale:'en_US'},{...persian,translation_class:'LOCALE_CHANGED'},{...persian,site_locale:'OTHER'}])assert.notEqual(verdict(r),pass);
console.log('PASS_NC08_N04');
for(const r of [{...baseline,state_ok:false},{...baseline,request_ok:false},{...baseline,actor_ok:false},{...baseline,nonce_ok:false},{...baseline,handler_ok:false},{...baseline,lab_state_ok:false},{...baseline,observer_bound:false},{...baseline,form:25},{...baseline,request_count:500},{...baseline,action:'other'},{...baseline,product_blob:'e'.repeat(40)},{...baseline,instrumentation_sha256:null},{...baseline,request_id:earlier.request_id}])assert.notEqual(verdict(r),pass);
assert.notEqual(verdict(baseline,'baseline',63,{record:earlier,form:63}),pass);
console.log('PASS_NC08_N05');
const fault=ncRecord('fault','en_US',envelope(en));assert.equal(verdict(fault,'fault'),'NC08_INTENTIONAL_HTTP_500');
assert.notEqual(verdict({...fault,phase:'baseline'}),pass);
assert.notEqual(verdict({...fault,injected:false},'fault'),'NC08_INTENTIONAL_HTTP_500');
assert.equal(classify('out of range',500,envelope(en).toString(),'application/json').kind,'UNEXPECTED_HTTP_500');
console.log('PASS_NC08_N06');
assert.notEqual(verdict({...baseline,evidence_class:'COMPONENT'}),pass);
console.log('PASS_NC08_N07');
for(const status of [400,401,404,429,503])assert.notEqual(verdict({...baseline,actual_status:status}),pass);
console.log('PASS_NC08_N08');
for(const r of [ncRecord('baseline','en_US',Buffer.from([0x50,0x4b,3,4])),ncRecord('baseline','en_US',envelope(en),422,{...jsonHeaders,'content-disposition':'attachment'}),ncRecord('baseline','en_US',Buffer.from('{"success":false,"data":{"message":"Invalid Recent N request","token":"other"}}')),ncRecord('baseline','en_US',Buffer.from('{"success":false,"data":{"message":"hidden","message":"Invalid Recent N request"}}'))])assert.notEqual(verdict(r),pass);
console.log('PASS_NC08_N09');
for(const [k,v] of Object.entries({head:'f'.repeat(40),tree:'f'.repeat(40),run:'124',attempt:'2',case_id:'other',phase:'fault',producer:'other'}))assert.notEqual(verdict({...baseline,[k]:v}),pass);
console.log('PASS_NC08_N10');

// OR: separate the mandatory actor properties from alternative capability evidence.
assert.equal(verdict(baseline),pass);
assert.equal(verdict({...baseline,actor_form_capability:false,actor_full_access:true}),pass);
console.log('PASS_OR_P01');
assert.notEqual(verdict({...baseline,actor_identity_ok:false}),pass);
console.log('PASS_OR_N01');
for(const fields of [{actor_form_capability:false,actor_full_access:false},{actor_form_capability:null,actor_full_access:null}])assert.notEqual(verdict({...baseline,...fields}),pass);
console.log('PASS_OR_N02');
for(const fields of [{form:25},{case_id:'other'},{request_count:500}])assert.notEqual(verdict({...baseline,...fields}),pass);
console.log('PASS_OR_N03');
for(const fields of [{head:'f'.repeat(40)},{run:'124'},{attempt:'2'},{tree:'f'.repeat(40)}])assert.notEqual(verdict({...baseline,...fields}),pass);
console.log('PASS_OR_N04');
for(const direct of [false,null]) {
  const ordinary={...earlier,actor_form_capability:direct,actor_full_access:true};
  assert.equal(verdict(ordinary,'earlier',25,null),pass);
  assert.equal(classify('out of range',422,envelope(en).toString(),'application/json').kind,pass);
}
console.log('PASS_OR_P02');
for(const k of ['actor_authenticated','actor_identity_ok','actor_session_ok','actor_ok','nonce_ok'])for(const v of [false,null])assert.notEqual(verdict({...baseline,[k]:v}),pass);
console.log('PASS_OR_N05');
assert.notEqual(verdict({...baseline,delivery:'PROTECTED_CONTENT_DELIVERED'}),pass);
console.log('PASS_OR_N06');
assert.notEqual(verdict({...baseline,message_class:'OTHER'}),pass);
console.log('PASS_OR_N07');
assert.notEqual(verdict({...baseline,actor_authenticated:false,actor_identity_ok:false,actor_session_ok:false,actor_form_capability:true,actor_full_access:true}),pass);
console.log('PASS_OR_N08');
