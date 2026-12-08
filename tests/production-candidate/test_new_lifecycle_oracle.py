"""Local falsifiers only: not evidence of actual migration/runtime behavior."""
from copy import deepcopy
from new_lifecycle_oracle import assert_expected, assert_preserved

baseline = {
    'coverage': {'schema': 1, 'rev': 1, 'known': [[10, 11]], 'covered': [[10, 10]]},
    'pending': {'v': 2, 'id': 'a' * 32, 'status': 'ready', 'user': 2, 'form': 7,
                'expires': 1800000000, 'base': 'b' * 64, 'all': [10, 11, 12, 13],
                'ids': [12, 13], 'files': 1, 'zero_entries': 1, 'zero': False,
                'fingerprint': 'c' * 64, 'zip_sha': 'd' * 64},
    'base_matches_coverage': True,
}
assert_expected(baseline, rev=1, known=[10, 11], covered=[10], status='ready',
                ids=[12, 13], all_ids=[10, 11, 12, 13], receipt='d' * 64)
assert_preserved(baseline, deepcopy(baseline))
print('PASS healthy')
other = deepcopy(baseline)
other['coverage']['known'] = [[10, 10], [11, 11]]
other['pending']['base'] = 'e' * 64
assert_preserved(baseline, other)
print('PASS equivalent ranges and independently rebound raw base')
for label, path, value in [
    ('lost-known', ('coverage','known'), [[10, 10]]),
    ('replaced-known', ('coverage','known'), [[10, 10], [99, 99]]),
    ('wrong-covered', ('coverage','covered'), [[11, 11]]),
    ('changed-revision', ('coverage','rev'), 2),
    ('wrong-pending-membership', ('pending','ids'), [12, 11]),
    ('wrong-generation', ('pending','id'), 'f' * 32),
    ('wrong-receipt', ('pending','zip_sha'), 'f' * 64),
    ('wrong-status', ('pending','status'), 'acknowledged'),
    ('wrong-fingerprint', ('pending','fingerprint'), 'f' * 64),
    ('wrong-user', ('pending','user'), 3),
    ('wrong-expiry', ('pending','expires'), 1800000001),
    ('wrong-counts', ('pending','files'), 2),
    ('lost-binding', ('base_matches_coverage',), False),
]:
    changed = deepcopy(baseline)
    if len(path)==2:
        changed[path[0]][path[1]]=value
    else:
        changed[path[0]]=value
    try:
        assert_preserved(baseline, changed)
    except AssertionError:
        print('PASS rejected', label)
    else:
        raise AssertionError('false pass: '+label)
