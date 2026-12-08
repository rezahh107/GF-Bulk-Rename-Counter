#!/usr/bin/env python3
"""Synthetic negative/positive controls of the actual independent reader."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ORACLE = Path(__file__).with_name('assert-zip.py')


def run():
    a, b = b'AAAA', b'BBBB'  # same size, different bytes
    u, v = 'https://fixture.invalid/a.jpg', 'https://fixture.invalid/b.jpg'
    def upload(url, payload):
        return {'url': url, 'path': '/synthetic/' + url.rsplit('/', 1)[1],
                'size': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}
    def row(url, multi=None):
        return {'form_id': 9, '1': url, '2': multi, '5': '125', 'deleted': None, 'deleted_flag': False}
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        manifest = p / 'manifest.json'
        cases = p / 'independent.json'
        manifest.write_text(json.dumps({'scenarios': {'shared': {'uploads': [upload(u, a), upload(v, b)]}, 'single': {'uploads': [upload(u, a)]}}}))
        cases.write_text(json.dumps({'cases': {'shared': {'form_id': 9, 'entry_ids': [11, 12]}, 'repeated_physical': {'form_id': 9, 'entry_ids': [11]}}}))
        (p / 'independent-snapshots.json').write_text(json.dumps({'shared': {'11': row(u), '12': row(v)}, 'repeated_physical': {'11': row(u, json.dumps([u, u]))}}))
        def check(label, name, members, accepted):
            archive = p / 'received.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                for path, data in members:
                    z.writestr(path, data)
            result = subprocess.run([sys.executable, str(ORACLE), str(manifest), str(cases), name, str(archive)], capture_output=True, text=True)
            assert (result.returncode == 0) == accepted, (label, result.stdout, result.stderr)
            print('PASS', label)
        good = [('d125.jpg', a), ('d125-12.jpg', b)]
        check('valid_collision', 'shared', good, True)
        check('same_size_swapped_bytes', 'shared', [('d125.jpg', b), ('d125-12.jpg', a)], False)
        check('wrong_name', 'shared', [('d125.jpg', a), ('wrong.jpg', b)], False)
        check('omitted', 'shared', good[:1], False)
        check('extra', 'shared', good + [('extra.jpg', a)], False)
        repeated = [('d125.jpg', a), ('d125-11.jpg', a), ('d125-11-1.jpg', a)]
        check('valid_repeated_occurrences', 'repeated_physical', repeated, True)
        check('duplicate_loss', 'repeated_physical', repeated[:-1], False)


if __name__ == '__main__':
    run()
