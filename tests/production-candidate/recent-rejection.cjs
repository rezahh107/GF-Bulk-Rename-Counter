/* Exact, source-backed rejection contracts; no generic non-2xx success. */
'use strict';
const assert = require('node:assert/strict');

// Statuses/messages derive from class-recent_download.php's AJAX error (422),
// class-flat_zip_download.php's fail(status), and the WP AJAX no-priv route.
// Browser integration, including the WP 400/0 route, remains to be verified.
const contracts = Object.freeze({
  'same-session replay': [422, /Recent N changed, expired or was already used/],
  'forged count': [422, /Invalid Recent N request/],
  'different valid count': [422, /Recent N changed, expired or was already used/],
  'forged token': [422, /Recent N changed, expired or was already used/],
  'bad nonce': [403, /Invalid download request/],
  'checked-row conflict': [422, /Invalid Recent N request/],
  'filter conflict': [422, /Invalid Recent N request/],
  'ALL conflict': [422, /Invalid Recent N request/],
  'reverse mode conflict': [400, /Ambiguous Entry selection/],
  'out of range': [422, /Invalid Recent N request/],
  'GET download': [405, /POST required/],
  'unauthenticated preview': [400, /^0\s*$/],
  'signed-in without Entry permission': [422, /Invalid download request/],
  'viewer uses another session preview': [422, /Recent N changed, expired or was already used/],
  'denied uses another session preview': [403, /Not authorized/],
  'other form with its own nonce': [422, /Recent N changed, expired or was already used/],
  'expired preview': [422, /Recent N changed, expired or was already used/],
  'changed status': [422, /Recent N changed, expired or was already used/],
  'short-selection': [422, /Could not verify the complete Recent N selection/],
  'meta-read': [422, /Could not verify the complete Recent N selection/],
  'memory': [422, /exceeds available memory, time or temporary space/],
  'same-size source changed before ZIP': [422, /Recent N changed, expired or was already used/],
  'same-size source changed after ZIP': [422, /Recent N changed, expired or was already used/],
  'missing source': [422, /missing or unreadable/i],
  'committed file-free members': [422, /Recent N changed, expired or was already used/],
});

function classify(label, status, body, contentType) {
  if (label === 'unauthenticated ZIP') return {ok:false,kind:'HOST_CONFIRMATION_REQUIRED'};
  const contract = contracts[label];
  if (!contract) return {ok: false, kind: 'INVALID_TEST_SETUP', reason: `Unspecified rejection contract: ${label}`};
  const [expectedStatus, expectedReason] = contract;
  if (status === 500) return {ok: false, kind: 'UNEXPECTED_HTTP_500', status, expectedStatus};
  if (typeof body !== 'string' || !Number.isInteger(status))
    return {ok: false, kind: 'INVALID_TEST_SETUP', reason: 'Response not captured'};
  const actualReason = body.slice(0, 1000);
  if (status !== expectedStatus || /application\/zip/i.test(contentType || '') ||
      !expectedReason.test(body)) {
    return {ok: false, kind: 'UNEXPECTED_REJECTION', status, expectedStatus,
      expectedReason: String(expectedReason), actualReason};
  }
  return {ok: true, kind: 'EXPECTED_PRODUCT_REJECTION', status, expectedStatus,
    expectedReason: String(expectedReason), actualReason: body.slice(0, 250)};
}

function requireRejection(label, status, body, contentType) {
  const result = classify(label, status, body, contentType);
  assert.equal(result.ok, true, JSON.stringify({label, ...result}));
  return result;
}
// Fixed before the run, independently supported by WP 6.8.3 admin-post.php:47.
const EXPECTED_HOST=Object.freeze({wordpress:'6.8.3',php:'8.2.35',action:'gfbrc_flat_zip_download',request_path:'/wp-admin/admin-post.php',method:'POST',anonymous:true,authenticated_handler:true,nopriv_handler:false,host_blob:'f880c41ac26a0cb35f28c9a1362eb5109886cf5a',die_handler_blob:'ac5650ec5df3c9c17d674d18a1effdf4154ada88',product_blob:'d9cdfa2d565c0379884cf1061c3f1b2ee0a6d3dd',origin:'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER',default_handler:true,actual_status:400,response_type:'HTML',response_reason:'WP_DEFAULT_EMPTY_DIE',delivery:'NO_PROTECTED_CONTENT',observation_stage:'HOST_RESPONSE_OBSERVED',playwright_version:'1.55.0'});
const result=(ok,kind)=>({ok,kind,expected_status:400,expected_origin:EXPECTED_HOST.origin});
function sameIdentity(r,id){return r && id && Object.keys(id).length===6 && ['repo','pr','head','tree','run','attempt'].every(k=>r[k]===id[k]) && id.repo==='rezahh107/GF-Bulk-Rename-Counter' && id.pr===56 && /^[a-f0-9]{40}$/.test(id.head) && /^[a-f0-9]{40}$/.test(id.tree) && /^[1-9][0-9]*$/.test(id.run) && /^[1-9][0-9]*$/.test(id.attempt);}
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
