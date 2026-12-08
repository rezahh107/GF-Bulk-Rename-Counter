"""Bounded semantic state oracle for GFBRC's synthetic upgrade fixture.

Reads independent DB witness snapshots, not product Plan or raw JSON equality.
Versioned against observed v2.3.2 and candidate NEW state schemas 1/2.
"""
import hashlib
import re

MAX_FIXTURE_IDS = 1000


def need(ok, message):
    if not ok:
        raise AssertionError(message)


def identities(ranges):
    need(type(ranges) is list, 'range inventory must be a list')
    result = set()
    last = 0
    for pair in ranges:
        need(type(pair) is list and len(pair) == 2, 'invalid range')
        a, b = pair
        need(type(a) is int and type(b) is int and last < a <= b,
             'invalid or overlapping identity range')
        need(len(result) + b - a + 1 <= MAX_FIXTURE_IDS, 'fixture limit exceeded')
        result.update(range(a, b + 1))
        last = b
    return frozenset(result)


def selected(ids, ordered=False):
    need(type(ids) is list and len(ids) <= MAX_FIXTURE_IDS and
         all(type(i) is int and i > 0 for i in ids) and len(ids) == len(set(ids)),
         'invalid operation membership')
    return tuple(ids) if ordered else frozenset(ids)


def digest(value, allow_empty=False):
    need(type(value) is str and ((allow_empty and value == '') or
         re.fullmatch(r'[0-9a-f]{64}', value)), 'invalid digest')
    return value


def coverage(state):
    need(type(state) is dict and state.get('schema') == 1 and
         type(state.get('rev')) is int and state['rev'] >= 0, 'coverage schema/revision')
    known, covered = identities(state.get('known')), identities(state.get('covered'))
    need(covered <= known, 'covered identities outside known history')
    return state['rev'], known, covered


def pending(state):
    need(type(state) is dict and state.get('v') == 2 and
         state.get('status') in {'prepared', 'ready', 'acknowledged'}, 'pending schema/status')
    fields = ['user', 'form', 'expires', 'files', 'zero_entries']
    need(all(type(state.get(k)) is int and state[k] >= 0 for k in fields), 'pending numeric binding')
    need(state['user'] > 0 and state['form'] > 0 and state['expires'] > 0, 'pending owner/expiry')
    ids, all_ids = selected(state.get('ids'), ordered=True), selected(state.get('all'))
    need(set(ids) <= all_ids and state['zero_entries'] <= len(ids), 'pending membership contradiction')
    need(type(state.get('zero')) is bool and state['zero'] == (state['files'] == 0), 'pending zero semantics')
    need(state['zero'] == (state['zero_entries'] == len(ids)), 'pending zero-entry semantics')
    h = state.get('id_hash')
    if h is None:
        token = state.get('id')
        need(type(token) is str and re.fullmatch(r'[0-9a-f]{32}', token), 'operation identity missing')
        h = hashlib.sha256(token.encode()).hexdigest()
    receipt = digest(state.get('zip_sha'), allow_empty=True)
    if state['status'] == 'prepared' or state['zero']:
        need(receipt == '', 'unexpected pre-receipt binding')
    else:
        need(receipt != '', 'ready/ACK receipt binding missing')
    # The current versions bind a pending operation to current raw coverage.
    # Compare that relationship separately; do not lock raw JSON serialization.
    digest(state.get('base'))
    return (state['status'], digest(h), state['user'], state['form'], state['expires'],
            ids, all_ids, state['files'], state['zero_entries'], state['zero'],
            digest(state.get('fingerprint')), receipt)


def assert_expected(snapshot, *, rev, known, covered, status, ids, all_ids, receipt):
    need(coverage(snapshot['coverage']) == (rev, frozenset(known), frozenset(covered)),
         'independent history/coverage mismatch')
    p = pending(snapshot['pending'])
    need(p[0] == status and p[5] == tuple(ids) and p[6] == frozenset(all_ids) and p[-1] == receipt,
         'independent pending membership/status/receipt mismatch')
    if status in ('prepared', 'ready'):
        need(snapshot.get('base_matches_coverage') is True, 'pending base no longer binds current coverage')
    return p


def assert_preserved(before, after):
    need(coverage(before['coverage']) == coverage(after['coverage']), 'upgrade changed semantic history')
    need(pending(before['pending']) == pending(after['pending']), 'upgrade changed pending semantics')
    if before['pending']['status'] in ('prepared', 'ready'):
        need(before.get('base_matches_coverage') is True and after.get('base_matches_coverage') is True,
             'upgrade lost pending-to-coverage binding')
