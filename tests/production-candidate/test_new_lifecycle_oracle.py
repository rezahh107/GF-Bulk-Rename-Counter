"""Local falsifiers only: not evidence of actual migration/runtime behavior."""
from copy import deepcopy
from new_lifecycle_oracle import assert_expected, assert_preserved, assert_preserved_forms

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
    ('coverage-bool-schema', ('coverage','schema'), True),
    ('coverage-float-schema', ('coverage','schema'), 1.0),
    ('coverage-text-schema', ('coverage','schema'), '1'),
    ('pending-float-schema', ('pending','v'), 2.0),
    ('pending-text-schema', ('pending','v'), '2'),
    ('pending-malformed-status', ('pending','status'), []),
    ('pending-conflicting-id-hash', ('pending','id_hash'), 'f' * 64),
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

# Same semantic preservation requirement for both independently identified forms.
browser = deepcopy(baseline)
browser['form'] = 8
browser['entry_sha256'] = '9' * 64
browser['pending']['form'] = 8
browser['pending']['status'] = 'acknowledged'
browser['coverage'] = {'schema': 1, 'rev': 2, 'known': [[10, 13]], 'covered': [[10, 10], [12, 13]]}
browser['base_matches_coverage'] = False
upgrade = deepcopy(baseline)
upgrade['form'] = 7
upgrade['entry_sha256'] = '8' * 64
forms = {'browser': browser, 'upgrade': upgrade}
assert_preserved_forms(forms, deepcopy(forms))
print('PASS two-form acknowledged and ready preservation')
for label in forms:
    for path, value in [
        (('coverage','schema'), 1.0), (('coverage',), 'damaged history'),
        (('coverage','known'), [[10, 99]]), (('coverage','covered'), [[11, 11]]),
        (('pending','v'), 2.0), (('pending','id'), 'f' * 32),
        (('pending','user'), 99), (('pending','form'), 99),
        (('pending','expires'), 1800000001), (('pending','all'), [10, 11, 12, 13, 99]),
        (('pending','ids'), [13, 12]), (('pending','fingerprint'), 'e' * 64),
        (('pending','zip_sha'), 'e' * 64), (('pending','status'), 'prepared'),
        (('entry_sha256',), 'f' * 64),
    ] + ([(('pending','base'), 'e' * 64)] if label == 'browser' else [(('base_matches_coverage',), False)]):
        changed = deepcopy(forms)
        if len(path) == 2:
            changed[label][path[0]][path[1]] = value
        else:
            changed[label][path[0]] = value
        try:
            assert_preserved_forms(forms, changed)
        except AssertionError:
            print('PASS rejected', label, '.'.join(path))
        else:
            raise AssertionError('false pass: ' + label + ' ' + '.'.join(path))
