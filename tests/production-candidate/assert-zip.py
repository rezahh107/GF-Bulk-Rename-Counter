#!/usr/bin/env python3
"""Independent ZIP acceptance for the bounded synthetic Legacy fixtures.

Input authority: pre-plan GF Entry snapshots and original upload manifest;
never product plan, source resolver or ZIP-derived expectations.
"""
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

COUNTS = dict(one=1, n99=99, n100=100, n101=101, multiple=3, shared=2,
              sanitized_equal=2, multi_entry_files=5, host_folder_collision=2,
              zero_counter=1, empty_counter=1, repeated_physical=3, previously_deleted=1,
              missing_counter=1, malformed_counter=1, natural_reserved=3,
              casefold_collision=2, global154=155, global_filtered=78)


def expected_members(manifest, case, rows, name):
    uploads = {}
    for scenario in manifest.values():
        for upload in scenario['uploads']:
            url = upload['url']
            record = (Path(upload['path']).name, upload['size'], upload['sha256'])
            assert url not in uploads or uploads[url] == record, 'conflicting fixture provenance'
            uploads[url] = record
    ids = case['entry_ids']
    assert len(set(ids)) == len(ids) and set(rows) == {str(i) for i in ids}
    occurrences = []
    for eid in ids:
        row = rows[str(eid)]
        assert row['form_id'] == case['form_id']
        excluded = row['deleted']
        if excluded in (None, False, ''):
            excluded = []
        assert isinstance(excluded, list) and all(isinstance(u, str) for u in excluded)
        assert bool(excluded) == row['deleted_flag']
        counter = row['5']
        seen = set()
        for field in ('1', '2'):
            raw = row[field]
            if raw in (None, ''):
                continue
            urls = [raw] if field == '1' else json.loads(raw)
            assert isinstance(urls, list) and all(isinstance(u, str) for u in urls)
            for slot, url in enumerate(urls):
                seen.add(url)
                if url in excluded:
                    continue
                basename, size, digest = uploads[url]
                assert re.fullmatch(r'[A-Za-z0-9._-]+\.jpg', basename)
                assert isinstance(size, int) and size >= 0 and re.fullmatch(r'[0-9a-f]{64}', digest)
                if counter in (None, '', '0', 0):
                    natural = basename
                else:
                    value = str(counter).replace('?', '')
                    assert re.fullmatch(r'[A-Za-z0-9-]+', value), 'outside bounded Legacy fixture'
                    natural = 'd' + value + '.jpg'
                occurrences.append((eid, field, slot, natural, size, digest))
        assert set(excluded) <= seen
    assert len(occurrences) == COUNTS[name], 'fixture occurrence count changed'
    # Documented Legacy-style suffix policy: reserve all natural names first.
    reserved = {o[3].casefold() for o in occurrences}
    assigned = {}
    used = set()
    for eid, field, slot, natural, size, digest in occurrences:
        candidate = natural
        if candidate.casefold() in used:
            stem = natural[:-4] + '-' + str(eid)
            for n in range(len(occurrences) + 1):
                candidate = stem + (f'-{n}' if n else '') + '.jpg'
                if candidate.casefold() not in reserved | used:
                    break
            else:
                raise AssertionError('no valid fixture suffix')
        used.add(candidate.casefold())
        assigned[candidate] = (size, digest)
    return assigned


def check_archive(archive, expected):
    assert archive.stat().st_size > 100, 'empty ZIP response'
    actual = {}
    seen = set()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name = info.filename
            assert '/' not in name and '\\' not in name and name not in ('', '.', '..')
            assert name.casefold() not in seen, 'duplicate portable path'
            seen.add(name.casefold())
            digest = hashlib.sha256()
            total = 0
            with z.open(info) as member:
                while chunk := member.read(65536):
                    digest.update(chunk)
                    total += len(chunk)
            assert total == info.file_size
            actual[name] = (total, digest.hexdigest())
    assert actual == expected, 'wrong name/size/bytes association or occurrence count'
    return list(actual)


def main():
    manifest_path, case_path, name, archive = sys.argv[1:]
    case_path = Path(case_path)
    manifest = json.loads(Path(manifest_path).read_text())['scenarios']
    case = json.loads(case_path.read_text())['cases'][name]
    rows = json.loads(case_path.with_name('independent-snapshots.json').read_text())[name]
    expected = expected_members(manifest, case, rows, name)
    paths = check_archive(Path(archive), expected)
    print(json.dumps({'state': 'PASS_INDEPENDENT_FLAT_ZIP', 'case': name, 'count': len(paths),
                      'bytes': Path(archive).stat().st_size, 'member_names': paths[:5]}))


if __name__ == '__main__':
    main()
