"""Self-contained, dependency-independent NC01–NC10 Oracle falsification.

Synthetic subjects demonstrate ONLY the local validator/rejection classifier,
not genuine GF, Chromium, installed WP plugin, or CI collection behaviour.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import warnings
import zipfile

ROOT = Path(__file__).resolve().parent
VALIDATOR = ROOT / "recent-assert.py"
BASE = "dd4e91abb3388a96fb5fc5d0bbe63d2d80cafc1f"
SHA = BASE  # Genuine upstream reference; no local candidate Git commit is asserted.


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(lab: Path):
    sources = lab / "original-synthetic-files"
    sources.mkdir(parents=True, exist_ok=True)
    main = []
    for i in range(501, 0, -1):
        entry_id = 10000 + i
        name = f"recent-{i}"
        content = f"Independent synthetic source {i}\n".encode()
        src = sources / f"{name}.txt"
        src.write_bytes(content)
        fields = []
        if i not in (499, 500):
            fields.append((1, 0, src, name + '.txt', content))
        if i == 501:
            extra = sources / "extra.txt"
            extra.write_bytes(b"Extra source repeated across GF field slots\n")
            # Two distinct occurrences referencing the exact same original file.
            fields.extend((2, slot, extra, name + '.txt', extra.read_bytes()) for slot in (0, 1))
        occurrences = [dict(form_id=10, entry_id=entry_id, field_id=field, slot=slot,
                            url=f"http://example.invalid/wp-content/uploads/gfbrc-recent-fixture/{src.name}",
                            source_path=str(src), candidate=candidate,
                            sha256=sha(data), size=len(data)) for field, slot, src, candidate, data in fields]
        main.append({"form_id": 10, "id": entry_id, "occurrences": occurrences})
    small = []
    for index in (500, 400, 300, 200, 100, 1):
        entry_id = 20000 + index
        occurrences = []
        if index == 1:
            data = (sources / "recent-1.txt").read_bytes()
            occurrences.append(dict(form_id=11, entry_id=entry_id, field_id=1, slot=0,
                url="http://example.invalid/wp-content/uploads/gfbrc-recent-fixture/recent-1.txt",
                source_path=str(sources / "recent-1.txt"), candidate="recent-1.txt",
                sha256=sha(data), size=len(data)))
        small.append({"form_id": 11, "id": entry_id, "occurrences": occurrences})
    oracle = dict(schema=2, repo="rezahh107/GF-Bulk-Rename-Counter", baseline=BASE,
                  head=SHA, evidence_class="SYNTHETIC_COMPONENT", main_form_id=10, small_form_id=11, source_root=str(sources), case_id="local-synthetic-501-boundary", run_id="local",
                  attempt_id="local", lab_id="python-stdlib-synthetic",
                  wordpress_version="NOT_RUN", php_version="NOT_RUN",
                  bulk_version="NOT_RUN", dependency_identity_report="NOT_RUN", main=main, small=small)
    write_fixture(lab, {"oracle": oracle})
    return oracle


def write_fixture(lab, fixture):
    data = json.dumps(fixture, indent=2).encode('utf-8')
    (lab / 'recent-fixture.json').write_bytes(data)
    (lab / 'recent-oracle-fixture.sha256').write_text(sha(data) + '\n')


def rows(oracle, label):
    if label == 'after-ack':
        return [("recent-1.txt", (Path(oracle['small'][-1]['occurrences'][0]['source_path'])).read_bytes())]
    entries = oracle['main'][1:] if label == 'exact500' else oracle['main'][:int(label)]
    result = []
    for entry in entries:
        for occ in entry['occurrences']:
            name = occ['candidate']
            if entry['id'] == 10501 and occ['field_id'] == 2:
                name = f"recent-501-{entry['id']}" + ("-1" if occ['slot'] else "") + ".txt"
            result.append((name, Path(occ['source_path']).read_bytes()))
    return result


def write_zip(lab, label, contents):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with zipfile.ZipFile(lab / f"recent-{label}.zip", 'w', compression=zipfile.ZIP_STORED) as z:
            for name, data in contents:
                z.writestr(name, data)


def check(lab, labels=("50",), optimize=False):
    cmd = [sys.executable, *(['-O'] if optimize else []), str(VALIDATOR), str(lab),
           '--mode', 'synthetic', '--labels', *labels]
    env = {**os.environ, "BRC_TRUSTED_SOURCE_ROOT": str(lab / "original-synthetic-files")}
    p = subprocess.run(cmd, text=True, capture_output=True, check=False, env=env)
    return {'argv': cmd, 'exit': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr}


def main():
    work = Path(os.environ.get('BRC_LOCAL_TEST_DIR', tempfile.mkdtemp(prefix='brc-oracle-a01-')))
    work.mkdir(exist_ok=True, parents=True)
    print('LOCAL_EVIDENCE_DIR', work)
    lab = work / 'lab'
    lab.mkdir(exist_ok=True)
    oracle = build(lab)
    results = []

    def record(case, exp_pass, got, reason=None):
        observed = got['exit'] == 0
        diagnostic = got['stderr'] + got['stdout']
        good = observed == exp_pass and (reason is None or reason in diagnostic)
        results.append({'id': case, 'expected': 'PASS' if exp_pass else 'REJECT',
                        'exit': got['exit'], 'observed': 'PASS' if observed else 'REJECT',
                        'diagnostic': diagnostic[-1300:], 'check': 'PASS' if good else 'FAIL',
                        'command': got['argv']})
        print('PASS' if good else 'FAIL', case, 'exit', got['exit'], 'reason', reason or '-')
        if not good:
            raise RuntimeError(f'Control {case} failed: {diagnostic}')

    def preserve(case, *, fixture=False):
        directory = work / 'negative'
        directory.mkdir(exist_ok=True)
        archive = lab / 'recent-50.zip'
        if archive.exists():
            dest = directory / (case + '.zip')
            shutil.copyfile(archive, dest)
            (directory / (case + '.sha256')).write_text(sha(dest.read_bytes()) + '\n')
        if fixture:
            shutil.copyfile(lab / 'recent-fixture.json', directory / (case + '.fixture.json'))
            shutil.copyfile(lab / 'recent-oracle-fixture.sha256',
                            directory / (case + '.expected-sha256'))

    for label in ('50', '100', '200', '500', 'exact500', 'after-ack'):
        write_zip(lab, label, rows(oracle, label))
    for optimized in (False, True):
        record('POSITIVE_ALL' + ('_O' if optimized else ''), True,
               check(lab, ('50', '100', '200', '500', 'exact500', 'after-ack'), optimized))
    clean = rows(oracle, '50')

    def reject(case, modified, reason, optimize=False):
        write_zip(lab, '50', modified)
        archive = lab / 'recent-50.zip'
        dest = work / 'negative'
        dest.mkdir(exist_ok=True)
        shutil.copyfile(archive, dest / (case + '.zip'))
        copy = dest / (case + '.zip')
        (dest / (case + '.sha256')).write_text(sha(copy.read_bytes()) + '\n')
        shutil.copyfile(lab / 'recent-oracle-fixture.sha256', dest / (case + '.expected-sha256'))
        record(case + ('_O' if optimize else ''), False, check(lab, optimize=optimize), reason)
        shutil.copyfile(lab / 'reports/recent-oracle-50.json', dest / (case + '.result.json'))
        write_zip(lab, '50', clean)

    reject('NC01_missing_occurrence', clean[1:], 'OCCURRENCE_MISMATCH')
    # Producer Plan deliberately lies: comparator never reads it.
    fixture_path = lab / 'recent-fixture.json'
    fixture = json.loads(fixture_path.read_text())
    fixture['production_plan'] = [{'member': name} for name, _ in clean[1:]]
    # Bad producer Plan is deliberately separate from the independent fixture.
    (lab / 'untrusted-production-plan.json').write_text(json.dumps(fixture.pop('production_plan')))
    reject('NC02_bad_plan_matches_bad_zip', clean[1:], 'OCCURRENCE_MISMATCH')
    (lab / 'untrusted-production-plan.json').unlink()
    reject('NC03_missing_eligible_entry', clean[3:], 'OCCURRENCE_MISMATCH')
    reject('NC04_same_source_multiplicity_loss', clean[:2] + clean[3:], 'OCCURRENCE_MISMATCH')
    reject('NC05_correct_count_wrong_name', [('wrong-entry.txt', data) if idx == 1 else (name, data)
                                             for idx, (name, data) in enumerate(clean)], 'OCCURRENCE_MISMATCH')
    name, data = clean[2]
    changed = bytes([data[0] ^ 1]) + data[1:]
    assert len(changed) == len(data) and sha(changed) != sha(data)
    reject('NC06_same_size_corruption', clean[:2] + [(name, changed)] + clean[3:], 'OCCURRENCE_MISMATCH')
    # Source trust-boundary negative: a self-consistent, re-hashed fixture
    # must not authorize reading an arbitrary absolute host file.
    original_fixture_file = (lab / 'recent-fixture.json').read_text()
    out_of_root = json.loads(original_fixture_file)
    source = out_of_root['oracle']['main'][0]['occurrences'][0]
    arbitrary = lab / 'outside-controlled-root.txt'
    arbitrary.write_bytes(b'outside fixture root')
    source['source_path'] = str(arbitrary)
    source['size'] = arbitrary.stat().st_size
    source['sha256'] = sha(arbitrary.read_bytes())
    write_fixture(lab, out_of_root)
    record('NC07_outside_root_source', False, check(lab), 'INVALID_EVIDENCE')
    write_fixture(lab, json.loads(original_fixture_file))

    # Cross-form and wrong occurrence attribution must fail even if names,
    # hashes, cardinality and source bytes are unchanged.
    bad_form = json.loads(original_fixture_file)
    bad_form['oracle']['main'][0]['occurrences'][0]['form_id'] = bad_form['oracle']['small_form_id']
    write_fixture(lab, bad_form)
    record('NC05_wrong_form_identity', False, check(lab), 'INVALID_EVIDENCE')
    write_fixture(lab, json.loads(original_fixture_file))

    # Invalid ZIP and malformed independent expected-source evidence are separate subjects.
    (lab / 'recent-50.zip').write_bytes(b'not a ZIP')
    preserve('NC07_invalid_zip')
    record('NC07_invalid_zip', False, check(lab), 'INVALID_ZIP')
    write_zip(lab, '50', clean)
    original_fixture = fixture_path.read_text()
    broken = json.loads(original_fixture)
    del broken['oracle']['main'][0]['occurrences'][0]['slot']
    write_fixture(lab, broken)  # Invalid schema, even with an internally consistent digest
    preserve('NC07_malformed_evidence', fixture=True)
    record('NC07_malformed_evidence', False, check(lab), 'INVALID_EVIDENCE')
    write_fixture(lab, json.loads(original_fixture))
    fixture_path.write_text(original_fixture + ' ')  # No sidecar update: tampered bytes
    preserve('NC07_evidence_digest_mismatch', fixture=True)
    record('NC07_evidence_digest_mismatch', False, check(lab), 'INVALID_EVIDENCE')
    write_fixture(lab, json.loads(original_fixture))
    write_zip(lab, '50', clean[1:])
    preserve('NC09_optimized_validator')
    record('NC09_optimized_validator', False, check(lab, optimize=True), 'OCCURRENCE_MISMATCH')
    write_zip(lab, '50', clean)
    preserve('NC10_no_subject', fixture=True)
    record('NC10_no_subject', False, check(lab, labels=()), 'expected at least one argument')
    # Empty expected occurrences cannot silently PASS when actual ZIP is nonempty.
    truncated_fixture = json.loads(original_fixture)
    for row in truncated_fixture['oracle']['main'][:50]:
        row['occurrences'] = []
    write_fixture(lab, truncated_fixture)  # A malicious/incomplete self-consistent producer
    preserve('NC10_skipped_occurrence_checks', fixture=True)
    record('NC10_skipped_occurrence_checks', False, check(lab), 'NO_SUBJECT')
    write_fixture(lab, json.loads(original_fixture))

    # Direct comparator discrimination: duplicate physical ZIP member names are
    # distinct ZipInfo occurrences (a name-based archive.read(name) would collapse).
    spec = importlib.util.spec_from_file_location('recent_oracle', VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    dup = lab / 'duplicate-names.zip'
    write_zip(lab, '50', [('same.txt', b'z'), ('same.txt', b'z')])
    expected = [{'member_name': 'same.txt', 'size': 1, 'sha256': sha(b'z'), 'entry_id': 1},
                {'member_name': 'same.txt', 'size': 1, 'sha256': sha(b'z'), 'entry_id': 2}]
    preserve('NC04_same_name_duplicate_members')
    observed = module.verify_archive(lab / 'recent-50.zip', expected)
    if observed['observed_members'] != 2 or not observed['observable_identity_limit']:
        raise RuntimeError('Duplicate-name positive not preserved')
    results.append({'id':'NC04_same_name_positive', 'check':'PASS', 'observed':observed})
    try:
        module.verify_archive(lab / 'recent-50.zip', expected[:1])
    except module.OracleError as exc:
        if 'OCCURRENCE_MISMATCH' not in str(exc):
            raise
        results.append({'id':'NC04_same_name_loss', 'check':'PASS', 'observed':str(exc)})
    else:
        raise RuntimeError('Wrongly accepted additional same-name ZIP occurrence')
    write_zip(lab, '50', clean)

    (work / 'local-results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print('LOCAL_CASES', len(results), 'ALL_PASS', all(r['check']=='PASS' for r in results))
    return 0


if __name__ == '__main__':
    sys.exit(main())
