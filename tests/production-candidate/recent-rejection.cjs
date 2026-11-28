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
  'unauthenticated ZIP': [403, /Not authorized/],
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
module.exports = {contracts, classify, requireRejection};
