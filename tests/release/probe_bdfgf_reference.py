"""One-time GFBRC-12 evidence probe; never installs or updates dependency pins."""
import datetime
import hashlib
import json
import re
import ssl
import urllib.request

URL = 'https://downloads.wordpress.org/plugin-checksums/bulk-download-for-gravity-forms/4.2.0.json'
LIMIT = 512 * 1024


def unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError('duplicate JSON key')
        result[name] = value
    return result


with urllib.request.urlopen(URL, timeout=30, context=ssl.create_default_context()) as response:
    if response.status != 200 or response.geturl() != URL:
        raise ValueError('unexpected official checksum response identity')
    raw = response.read(LIMIT + 1)
if len(raw) > LIMIT:
    raise ValueError('oversized official checksum response')
print(json.dumps({'source': URL, 'received_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'response_sha256': hashlib.sha256(raw).hexdigest(), 'response_bytes': len(raw)}, sort_keys=True))
record = json.loads(raw, object_pairs_hook=unique)
files = record.get('files')
if not isinstance(files, dict) or not 1 <= len(files) <= 200:
    raise ValueError('unexpected official files schema')
for name, hashes in sorted(files.items()):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_.\-/]{1,240}', name) or any(
            part in ('', '.', '..') for part in name.split('/')):
        raise ValueError('unexpected checksum path')
    if not isinstance(hashes, dict):
        raise ValueError('unexpected file checksum schema')
    sha = hashes.get('sha256')
    if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', sha):
        raise ValueError('official file SHA-256 absent or malformed')
    print(json.dumps({'file': name, 'sha256': sha.lower()}, sort_keys=True))
print('OFFICIAL_REFERENCE_OBSERVED_NOT_ADMITTED', len(files))
