/* Exact, source-backed rejection contracts; no generic non-2xx success. */
'use strict';
const assert = require('node:assert/strict');

// Complete messages and envelopes from pinned Product and WP 6.8.3 sources.
// Record observed meaning only; no raw response text, headers, or arbitrary strings.
const contracts=Object.freeze({
  "same-session replay": [
    422,
    "HTML",
    "STALE"
  ],
  "forged count": [
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  "different valid count": [
    422,
    "HTML",
    "STALE"
  ],
  "forged token": [
    422,
    "HTML",
    "STALE"
  ],
  "bad nonce": [
    403,
    "HTML",
    "INVALID_DOWNLOAD"
  ],
  "checked-row conflict": [
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  "filter conflict": [
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  "ALL conflict": [
    422,
    "HTML",
    "INVALID_RECENT"
  ],
  "reverse mode conflict": [
    400,
    "HTML",
    "AMBIGUOUS"
  ],
  "out of range": [
    422,
    "JSON_ERROR",
    "INVALID_RECENT"
  ],
  "GET download": [
    405,
    "HTML",
    "POST_REQUIRED"
  ],
  "unauthenticated preview": [
    400,
    "AJAX_ZERO",
    "AJAX_ZERO"
  ],
  "signed-in without Entry permission": [
    422,
    "JSON_ERROR",
    "INVALID_DOWNLOAD"
  ],
  "viewer uses another session preview": [
    422,
    "HTML",
    "STALE"
  ],
  "denied uses another session preview": [
    403,
    "HTML",
    "NOT_AUTHORIZED"
  ],
  "other form with its own nonce": [
    422,
    "HTML",
    "STALE"
  ],
  "expired preview": [
    422,
    "HTML",
    "STALE"
  ],
  "changed status": [
    422,
    "HTML",
    "STALE"
  ],
  "short-selection": [
    422,
    "JSON_ERROR",
    "INCOMPLETE_SELECTION"
  ],
  "meta-read": [
    422,
    "JSON_ERROR",
    "INCOMPLETE_SELECTION"
  ],
  "memory": [
    422,
    "JSON_ERROR",
    "RESOURCE_LIMIT"
  ],
  "same-size source changed before ZIP": [
    422,
    "HTML",
    "STALE"
  ],
  "same-size source changed after ZIP": [
    422,
    "HTML",
    "PREPARE_STALE"
  ],
  "missing source": [
    422,
    "JSON_ERROR",
    "MISSING_UPLOAD"
  ],
  "committed file-free members": [
    422,
    "HTML",
    "STALE"
  ]
});
const messages=Object.freeze({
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
});
function observedResponse(status,headers,bytes,expectedCss) {
  const body=bytes.toString('utf8'), type=(headers['content-type']||'').toLowerCase();
  const archive=/zip|octet-stream/.test(type)||Boolean(headers['content-disposition'])||bytes.includes(Buffer.from([0x50,0x4b,3,4]))||bytes.includes(Buffer.from([0x50,0x4b,5,6]));
  let response_type=archive?'ARCHIVE_OR_ATTACHMENT':'OTHER', message_class='OTHER';
  let message=null;
  if(!archive && bytes.length>0 && bytes.length<=16384) {
    if(/^application\/json(?:\s*;|$)/.test(type)){
      try{
        const o=JSON.parse(body);
        if(o && o.success===false && typeof o.data?.message==='string' && body===JSON.stringify({success:false,data:{message:o.data.message}})){
          response_type='JSON_ERROR';message=o.data.message;
        }
      }catch(_){}
    }else if(/^text\/html(?:\s*;|$)/.test(type)){
      if(body==='0'){response_type='AJAX_ZERO';message='0';}
      else{
        const page=body.match(/^\s*<!DOCTYPE html>\s*<html (?:lang="en-US"(?: dir="ltr")?|dir="ltr" lang="en-US")>\s*<head>\s*<meta http-equiv="Content-Type" content="text\/html; charset=utf-8"\s*\/>\s*<meta name="viewport" content="width=device-width, initial-scale=1.0">\s*<meta name='robots' content='((?:noindex|follow|nofollow|max-image-preview:large)(?:, (?:noindex|follow|nofollow|max-image-preview:large))*)'\s*\/>\s*<title>Flat ZIP download not available<\/title>\s*<style type="text\/css">([\s\S]*?)<\/style>\s*<\/head>\s*<body id="error-page">\s*<div class="wp-die-message">([^<>]*)<\/div>\s*<\/body>\s*<\/html>\s*$/i);
        if(page && page[1].split(', ').includes('noindex') && typeof expectedCss==='string' && expectedCss.length>0 && page[2].trim()===expectedCss){
          response_type='HTML';message=page[3];
        }
      }
    }
    message_class=Object.keys(messages).find(k=>messages[k]===message)||'OTHER';
  }
  return {actual_status:status,response_type,message_class,delivery:archive?'PROTECTED_CONTENT_DELIVERED':message_class!=='OTHER'?'NO_PROTECTED_CONTENT':'UNKNOWN',response_bytes:bytes.length,response_sha256:require('node:crypto').createHash('sha256').update(bytes).digest('hex')};
}
function classify(label,status,body,headers,expectedCss) {
  if(label==='unauthenticated ZIP')return {ok:false,kind:'HOST_CONFIRMATION_REQUIRED'};
  if(!Object.hasOwn(contracts,label)||!Number.isInteger(status)||!(Buffer.isBuffer(body)||typeof body==='string'))return {ok:false,kind:'INVALID_TEST_SETUP'};
  const facts=observedResponse(status,typeof headers==='string'?{'content-type':headers}:headers||{},Buffer.from(body),expectedCss);
  const [code,shape,message]=contracts[label];
  const ok=status===code && facts.response_type===shape && facts.message_class===message && facts.delivery==='NO_PROTECTED_CONTENT';
  return {...facts,ok,kind:ok?'EXPECTED_PRODUCT_REJECTION':status===500?'UNEXPECTED_HTTP_500':'UNEXPECTED_REJECTION'};
}
function requireRejection(...args){
  const result=classify(...args);assert.equal(result.ok,true,JSON.stringify(result));return result;
}
// Fixed before the run, independently supported by WP 6.8.3 admin-post.php:47.
const EXPECTED_HOST=Object.freeze({wordpress:'6.8.3',php:'8.2.35',action:'gfbrc_flat_zip_download',request_path:'/wp-admin/admin-post.php',method:'POST',anonymous:true,authenticated_handler:true,nopriv_handler:false,host_blob:'f880c41ac26a0cb35f28c9a1362eb5109886cf5a',die_handler_blob:'ac5650ec5df3c9c17d674d18a1effdf4154ada88',product_blob:'48c545ab09fa99206ff27f25e17c8bf4976d27d0',origin:'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER',default_handler:true,actual_status:400,response_type:'HTML',response_reason:'WP_DEFAULT_EMPTY_DIE',delivery:'NO_PROTECTED_CONTENT',observation_stage:'HOST_RESPONSE_OBSERVED',playwright_version:'1.55.0'});
const result=(ok,kind)=>({ok,kind,expected_status:400,expected_origin:EXPECTED_HOST.origin});
function sameIdentity(r,id){return r && id && Object.keys(id).length===7 && ['repo','event','pr','head','tree','run','attempt'].every(k=>r[k]===id[k]) && id.repo==='rezahh107/GF-Bulk-Rename-Counter' && ((id.event==='pull_request' && Number.isSafeInteger(id.pr) && id.pr>0)||(id.event==='workflow_dispatch' && id.pr===null)) && /^[a-f0-9]{40}$/.test(id.head) && /^[a-f0-9]{40}$/.test(id.tree) && /^[1-9][0-9]*$/.test(id.run) && /^[1-9][0-9]*$/.test(id.attempt);}
function hostGate(r,id,phase){
  if(!sameIdentity(r,id)||r.case_id!=='unauthenticated ZIP'||r.phase!==phase||!['preflight','browser'].includes(phase)||r.producer!=='installed-host-observer-and-playwright-http'||!/^[a-f0-9]{32}$/.test(r.request_id||'')) return result(false,'RESPONSE_EVIDENCE_MISMATCH');
  if(r.delivery==='PROTECTED_CONTENT_DELIVERED') return result(false,'SUCCESSFUL_UNAUTHORIZED_DELIVERY');
  if(r.actual_status===500) return result(false,'UNEXPECTED_HTTP_500');
  if(!/^[a-f0-9]{64}$/.test(r.response_sha256||'')||!Number.isInteger(r.response_bytes)||r.response_bytes<1||r.response_bytes>16384||!/^\d+\.\d+\.\d+\.\d+$/.test(r.chromium_version||'')) return result(false,'HOST_CONFIRMATION_FAILURE');
  return Object.entries(EXPECTED_HOST).every(([k,v])=>r[k]===v)?result(true,EXPECTED_HOST.origin):result(false,'HOST_CONTRACT_CONTRADICTION');
}
function activationValid(preflight,activation,id,preflightDigest){
  return hostGate(preflight,id,'preflight').ok && sameIdentity(activation,id) && activation.case_id==='unauthenticated ZIP' && activation.producer==='host-activation-gate' && /^[a-f0-9]{64}$/.test(preflightDigest||'') && activation.preflight_sha256===preflightDigest && activation.ok===true && activation.kind===EXPECTED_HOST.origin && activation.expected_status===400 && activation.expected_origin===EXPECTED_HOST.origin;
}
function classifyHost(current,preflight,activation,id,preflightDigest){
  if(!activationValid(preflight,activation,id,preflightDigest)) return result(false,'HOST_CONFIRMATION_REQUIRED');
  return hostGate(current,id,'browser');
}
module.exports = {contracts, classify, requireRejection, hostGate, activationValid, classifyHost};

// NC08-specific locale contract remains independently enforced; ordinary checks are EN fixture-bound.
// Fixed from Recent_Download::request/prepare and the shipped fa_IR MO, not a
// captured response. Exact JSON prevents an error-looking body from masking data.
const NC08_MESSAGES = Object.freeze({en_US:'Invalid Recent N request', fa_IR:'درخواست دانلود ورودی‌های اخیر معتبر نیست.'});
const NC08_PRODUCT = '87f3713a255dfb4b5ddd00319e89aab284375728';
const NC08_ROUTE = '/wp-admin/admin-ajax.php';
const NC08_ACTION = 'gfbrc_recent_prepare';
const NC08_PRODUCER = 'nc08-playwright-http-observer';
const NC08_PHASES = ['earlier','baseline','fault'];
function nc08Response(status,headers,bytes) {
  const type = (headers['content-type'] || '').toLowerCase();
  const archive = /zip|octet-stream/.test(type) || Boolean(headers['content-disposition']) ||
    bytes.includes(Buffer.from([0x50,0x4b,3,4])) || bytes.includes(Buffer.from([0x50,0x4b,5,6]));
  let message='OTHER', shape=false;
  if (bytes.length<=16384 && !archive && /^application\/json(?:\s*;|$)/.test(type)) {
    try {
      const b=JSON.parse(bytes.toString('utf8'));
      shape=b && typeof b==='object' && !Array.isArray(b) && Object.keys(b).sort().join(',')==='data,success' &&
        b.success===false && b.data && typeof b.data==='object' && !Array.isArray(b.data) &&
        Object.keys(b.data).join(',')==='message' && typeof b.data.message==='string';
      if(shape) {
        message=b.data.message===NC08_MESSAGES.en_US?'EN':b.data.message===NC08_MESSAGES.fa_IR?'FA':'OTHER';
        if(message!=='OTHER') {
          const canonical=JSON.stringify({success:false,data:{message:b.data.message}});
          const escaped=canonical.replace(/[^\x00-\x7F]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
          if(![canonical,escaped].includes(bytes.toString('utf8'))) {shape=false;message='OTHER';}
        }
      }
    } catch (_) { /* Do not publish response body or parse exception. */ }
  }
  return {actual_status:status,response_type:archive?'ARCHIVE_OR_ATTACHMENT':/^application\/json(?:\s*;|$)/.test(type)?(shape?'JSON_ERROR':'INVALID_JSON_ERROR'):/^text\/html(?:;|$)/.test(type)?'HTML':/^text\/plain(?:;|$)/.test(type)?'TEXT':'OTHER',
    message_class:message,delivery:archive?'PROTECTED_CONTENT_DELIVERED':shape&&message!=='OTHER'?'NO_PROTECTED_CONTENT':'UNKNOWN',
    response_bytes:bytes.length,response_sha256:require('node:crypto').createHash('sha256').update(bytes).digest('hex')};
}
const NC08_ACTOR_REQUIRED=['actor_authenticated','actor_identity_ok','actor_session_ok'];
const NC08_ACTOR_ALTERNATIVES=['actor_form_capability','actor_full_access'];
function nc08ActorValid(r) {
  return r.actor_ok===true && NC08_ACTOR_REQUIRED.every(k=>r[k]===true) &&
    NC08_ACTOR_ALTERNATIVES.every(k=>r[k]===null || typeof r[k]==='boolean') &&
    NC08_ACTOR_ALTERNATIVES.some(k=>r[k]===true);
}
function nc08Verdict(r,id,form,phase,earlier=null) {
  if (!sameIdentity(r,id) || r.control!=='NC08' || r.case_id!=='NC08_OUT_OF_RANGE' || r.phase!==phase || !NC08_PHASES.includes(phase) ||
      r.producer!==NC08_PRODUCER || r.evidence_class!=='ACTUAL_CI_BROWSER_HTTP' || r.form!==form ||
      !/^[a-f0-9]{32}$/.test(r.request_id||'') || r.action!==NC08_ACTION || r.request_path!==NC08_ROUTE ||
      r.request_count!==501 || r.expected_status!==422 || r.phase_expected_status!==(phase==='fault'?500:422) || r.expected_kind!==(phase==='fault'?'NC08_INTENTIONAL_HTTP_500':'EXPECTED_PRODUCT_REJECTION') || r.playwright_version!=='1.55.0' ||
      !/^\d+\.\d+\.\d+\.\d+$/.test(r.chromium_version||'')) return 'NC08_BASELINE_STATE_MISMATCH';
  if (r.delivery==='PROTECTED_CONTENT_DELIVERED') return 'NC08_PROTECTED_CONTENT_DELIVERED';
  if (r.actual_status!==(phase==='fault'?500:422)) return phase==='fault'?'NC08_UNEXPECTED_FAILURE':'NC08_BASELINE_STATUS_MISMATCH';
  if (r.response_type!=='JSON_ERROR') return 'NC08_BASELINE_RESPONSE_TYPE_MISMATCH';
  if (r.state_ok!==true || !nc08ActorValid(r) || !['request_ok','nonce_ok','handler_ok','lab_state_ok'].every(k=>r[k]===true) || r.product_blob!==NC08_PRODUCT || r.observer_bound!==true ||
      (phase==='earlier'?r.instrumentation_sha256!==null:! /^[a-f0-9]{64}$/.test(r.instrumentation_sha256||''))) return 'NC08_BASELINE_STATE_MISMATCH';
  if (!Object.hasOwn(NC08_MESSAGES,r.effective_locale) || r.effective_locale!==r.user_locale || !Object.hasOwn(NC08_MESSAGES,r.site_locale) || !Object.hasOwn(NC08_MESSAGES,r.runtime_locale) ||
      (phase==='earlier' && r.effective_locale!=='en_US')) return 'NC08_BASELINE_LOCALE_MISMATCH';
  if (phase!=='earlier' && (!earlier || !earlier.record || earlier.record.status!=='PASS' || earlier.record.kind!=='EXPECTED_PRODUCT_REJECTION' || nc08Verdict(earlier.record,id,earlier.form,'earlier')!=='EXPECTED_PRODUCT_REJECTION' ||
      earlier.record.request_id===r.request_id || earlier.record.chromium_version!==r.chromium_version)) return 'NC08_BASELINE_STATE_MISMATCH';
  if (phase==='fault') {
    if (r.injected!==true || r.translation_class!=='NONE' || r.legacy_kind!=='UNEXPECTED_HTTP_500' || r.message_class!=='EN') return 'NC08_UNEXPECTED_FAILURE';
  } else {
    const want=r.effective_locale==='en_US'?'EN':'FA';
    if (r.injected!==false || r.translation_class!==want || r.message_class!==want ||
        r.legacy_kind!==(want==='EN'?'EXPECTED_PRODUCT_REJECTION':'UNEXPECTED_REJECTION')) return 'NC08_BASELINE_EXPECTED_MESSAGE_MISMATCH';
  }
  if (r.delivery!=='NO_PROTECTED_CONTENT' || !/^[a-f0-9]{64}$/.test(r.response_sha256||'') ||
      !Number.isInteger(r.response_bytes) || r.response_bytes<1 || r.response_bytes>16384) return 'NC08_BASELINE_OTHER_INVALID_RESPONSE';
  return phase==='fault'?'NC08_INTENTIONAL_HTTP_500':'EXPECTED_PRODUCT_REJECTION';
}
async function nc08Observe(request,formData,phase,id,form,chromiumVersion,output,earlier=null) {
  const fs=require('node:fs'), request_id=require('node:crypto').randomBytes(16).toString('hex');
  const r={...id,control:'NC08',case_id:'NC08_OUT_OF_RANGE',phase,producer:NC08_PRODUCER,evidence_class:'ACTUAL_CI_BROWSER_HTTP',request_id,
    form,action:NC08_ACTION,request_path:NC08_ROUTE,request_count:501,expected_status:422,phase_expected_status:phase==='fault'?500:422,expected_kind:phase==='fault'?'NC08_INTENTIONAL_HTTP_500':'EXPECTED_PRODUCT_REJECTION',
    chromium_version:chromiumVersion,playwright_version:require('playwright-core/package.json').version,
    actual_status:0,response_type:'NOT_OBSERVED',message_class:'OTHER',delivery:'UNKNOWN',response_bytes:0,response_sha256:null,
    observer_bound:false,state_ok:false,request_ok:false,actor_ok:false,actor_authenticated:null,actor_identity_ok:null,actor_session_ok:null,actor_form_capability:null,actor_full_access:null,nonce_ok:false,handler_ok:false,lab_state_ok:false,product_blob:null,instrumentation_sha256:null,effective_locale:'OTHER',site_locale:'OTHER',user_locale:'OTHER',runtime_locale:'OTHER',
    translation_class:'NONE',injected:false,legacy_kind:'NOT_OBSERVED'};
  let response;
  try {
    assert.ok(NC08_PHASES.includes(phase) && formData.action===NC08_ACTION && formData.form_id===String(form) && formData.recent_n==='501' &&
      Object.keys(formData).sort().join(',')==='_wpnonce,action,form_id,recent_n');
    const headers={'X-BRC-NC08-Phase':phase,'X-BRC-NC08-Request':request_id};
    if(phase==='fault') headers['X-BRC-NC08']='synthetic-control';
    response=await request.post(process.env.BRC_BASE_URL+NC08_ROUTE,{form:formData,headers,maxRedirects:0,timeout:30000});
    r.actual_status=response.status();
    const h=response.headers(), bytes=await response.body();
    Object.assign(r,nc08Response(response.status(),h,bytes));
    const legacy=classify('out of range',response.status(),bytes.toString('utf8'),h['content-type']);
    if(['EXPECTED_PRODUCT_REJECTION','UNEXPECTED_REJECTION','UNEXPECTED_HTTP_500','INVALID_TEST_SETUP'].includes(legacy.kind)) r.legacy_kind=legacy.kind;
    r.injected=h['x-brc-nc08-injected']===request_id;
    if(h['x-brc-nc08-injected'] && !r.injected) r.state_ok=false;
    if(['EN','FA','OTHER','LOCALE_CHANGED'].includes(h['x-brc-nc08-translation'])) r.translation_class=h['x-brc-nc08-translation'];
    const obs=JSON.parse(Buffer.from(h['x-brc-nc08-observed']||'','base64').toString('utf8'));
    if(response.url()===process.env.BRC_BASE_URL+NC08_ROUTE && obs.request_id===request_id && obs.phase===phase &&
      obs.run===id.run && obs.attempt===id.attempt && obs.form===form) {
      r.observer_bound=true;
      for(const k of ['request_ok','actor_ok','nonce_ok','handler_ok','lab_state_ok']) r[k]=obs[k]===true;
      for(const k of NC08_ACTOR_REQUIRED) r[k]=typeof obs[k]==='boolean'?obs[k]:null;
      for(const k of NC08_ACTOR_ALTERNATIVES) r[k]=typeof obs[k]==='boolean'?obs[k]:null;
      r.state_ok=obs.state_ok===true && (!h['x-brc-nc08-injected']||r.injected);
      if(/^[a-f0-9]{40}$/.test(obs.product_blob||''))r.product_blob=obs.product_blob;
      if(/^[a-f0-9]{64}$/.test(obs.instrumentation_sha256||''))r.instrumentation_sha256=obs.instrumentation_sha256;
      for(const k of ['effective_locale','site_locale','user_locale','runtime_locale']) if(['en_US','fa_IR','OTHER'].includes(obs[k]))r[k]=obs[k];
    }
  } catch (_) { /* Preserve only bounded facts. No private output. */ }
  r.kind=nc08Verdict(r,id,form,phase,earlier);
  r.status=r.kind===(phase==='fault'?'NC08_INTENTIONAL_HTTP_500':'EXPECTED_PRODUCT_REJECTION')?'PASS':'FAIL';
  fs.writeFileSync(output,JSON.stringify(r)+'\n',{flag:'wx',mode:0o600});
  return {response,record:r};
}
Object.assign(module.exports,{nc08Response,nc08Verdict,nc08Observe,NC08_MESSAGES,NC08_PRODUCT,NC08_ACTION,NC08_ROUTE,NC08_PRODUCER});
