#!/usr/bin/env python3
"""Fail-closed admission of a pinned WordPress.org BDFGF 4.2.0 distribution."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

SLUG = 'bulk-download-for-gravity-forms'
VERSION = '4.2.0'
REFERENCE = 'https://downloads.wordpress.org/plugin-checksums/bulk-download-for-gravity-forms/4.2.0.json'
HOST = 'lib/Actions/BulkDownload.php'
HOST_BLOB = '77df109a1ad6d74c019f37bd419d178cae64d9e5'
MAX_ARCHIVE = 8 * 1024 * 1024
MAX_EXPANDED = 32 * 1024 * 1024
MAX_MEMBER = 8 * 1024 * 1024
MAX_MEMBERS = 200


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, 'duplicate JSON key')
        result[name] = value
    return result


def safe_path(name):
    return (isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_.\-/]{1,240}', name)
            and all(part not in ('', '.', '..') for part in name.split('/')))


def load_contract(raw):
    require(len(raw) <= MAX_ARCHIVE, 'oversized contract')
    contract = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(contract, dict) and set(contract) == {'schema', 'plugin', 'version', 'reference', 'reference_sha256', 'files'}, 'invalid contract schema')
    require(type(contract['schema']) is int and contract['schema'] == 1 and contract['plugin'] == SLUG and contract['version'] == VERSION and contract['reference'] == REFERENCE, 'wrong dependency identity')
    require(isinstance(contract['reference_sha256'], str) and re.fullmatch(r'[0-9a-f]{64}', contract['reference_sha256']), 'invalid reference identity')
    files = contract['files']
    require(isinstance(files, dict) and len(files) == 37 and {HOST, 'readme.txt', SLUG+'.php', 'vendor/autoload.php'} <= set(files), 'wrong reference membership')
    for name, hashes in files.items():
        require(safe_path(name), 'invalid reference member path')
        require(isinstance(hashes, list) and 1 <= len(hashes) <= (2 if name == 'readme.txt' else 1) and all(isinstance(h, str) and re.fullmatch(r'[0-9a-f]{64}', h) for h in hashes) and len(set(hashes)) == len(hashes), 'invalid explicit member hashes')
    return files


def read_archive(archive_path):
    require(archive_path.is_file() and not archive_path.is_symlink() and 0 < archive_path.stat().st_size <= MAX_ARCHIVE, 'invalid archive size/type')
    with archive_path.open('rb') as stream:
        raw = stream.read(MAX_ARCHIVE + 1)
    require(0 < len(raw) <= MAX_ARCHIVE, 'archive resource limit')
    return raw


def admit(archive_path, files, host_blob=HOST_BLOB):
    return admit_bytes(read_archive(archive_path), files, host_blob)


def admit_bytes(raw, files, host_blob=HOST_BLOB):
    """Validate all members before any extraction; return exact verified bytes."""
    require(0 < len(raw) <= MAX_ARCHIVE, 'archive resource limit')
    prefix = SLUG + '/'
    expected = {prefix + name: hashes for name, hashes in files.items()}
    dirs = {str(parent) + '/' for name in expected for parent in Path(name).parents if str(parent) != '.'}
    seen = set()
    payload = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        require(0 < len(infos) <= MAX_MEMBERS and sum(i.file_size for i in infos) <= MAX_EXPANDED, 'archive resource limit')
        for info in infos:
            name = info.filename
            require(name == info.orig_filename and name not in seen and safe_path(name[:-1] if info.is_dir() else name), 'duplicate or unsafe member')
            seen.add(name)
            require(not info.flag_bits & 1 and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), 'unsupported member encoding')
            mode = stat.S_IFMT(info.external_attr >> 16)
            # DOS records can omit Unix modes; extraction below writes only regular files.
            if info.is_dir():
                require(name in dirs and mode in (0, stat.S_IFDIR) and info.file_size == 0 and archive.read(info) == b'', 'invalid directory member')
                continue
            require(name in expected and mode in (0, stat.S_IFREG) and not info.external_attr & 0x10 and 0 <= info.file_size <= MAX_MEMBER, 'unexpected or nonregular member')
            with archive.open(info) as stream:
                data = stream.read(MAX_MEMBER + 1)
            require(len(data) == info.file_size and len(data) <= MAX_MEMBER, 'member size/CRC mismatch')
            require(hashlib.sha256(data).hexdigest() in expected[name], 'member digest mismatch: ' + name)
            payload[name] = data
    require(set(payload) == set(expected), 'missing expected member')
    host = payload[prefix + HOST]
    require(hashlib.sha1(b'blob ' + str(len(host)).encode('ascii') + b'\0' + host).hexdigest() == host_blob, 'upstream host blob mismatch')
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--extract-to', type=Path, help='fresh isolated WordPress plugins directory')
    parser.add_argument('--repack-check', action='store_true', help='nonpublishing identical-content positive control')
    args = parser.parse_args()
    try:
        raw = Path(__file__).with_name('bdfgf-4.2.0.json').read_bytes()
        files = load_contract(raw)
        data = read_archive(args.archive)
        receipt = {'archive_sha256': hashlib.sha256(data).hexdigest(), 'archive_bytes': len(data), 'contract_sha256': hashlib.sha256(raw).hexdigest()}
        print(json.dumps(receipt, sort_keys=True), file=sys.stderr, flush=True)
        payload = admit_bytes(data, files)
        if args.repack_check:
            repack = io.BytesIO()
            with zipfile.ZipFile(repack, 'w', compression=zipfile.ZIP_STORED) as output:
                for name, content in reversed(sorted(payload.items())):
                    info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = (stat.S_IFREG | 0o644) << 16
                    output.writestr(info, content)
            changed = repack.getvalue()
            require(changed != data and admit_bytes(changed, files) == payload, 'identical-content repack control failed')
            receipt['repack_sha256'] = hashlib.sha256(changed).hexdigest()
        if args.extract_to is not None:
            require(args.extract_to.is_dir() and not args.extract_to.is_symlink(), 'invalid extraction root')
            # Never use a second ZIP parser for admitted bytes or overwrite an installation.
            (args.extract_to / SLUG).mkdir()
            for name, data in payload.items():
                target = args.extract_to / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(data)
        receipt.update(status='BDFGF_CONTENT_ADMITTED', files={name: hashlib.sha256(content).hexdigest() for name, content in sorted(payload.items())})
        print(json.dumps(receipt, sort_keys=True))
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError) as error:
        print('BDFGF_ADMISSION_FAILED: ' + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
