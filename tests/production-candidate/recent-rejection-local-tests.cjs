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
