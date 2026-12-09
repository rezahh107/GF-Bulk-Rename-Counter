"""Nonpublishing control of the real staged consumer entry point and workflow order.

Tool doubles exercise shell control flow, not dependency authenticity or WordPress.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / '.github/workflows/release-publish.yml'
SCRIPT = ROOT / 'scripts/release/consumer-staged.sh'


class ConsumerPreflight(unittest.TestCase):
    def test_actual_workflow_has_strict_preflight_before_any_publication(self):
        source = WORKFLOW.read_text()
        chunks = re.split(r'(?m)^      - (?=name:|uses:)', source)
        pre = [c for c in chunks if 'consumer-staged.sh prepare' in c]
        publish = [c for c in chunks if 'git push origin "refs/tags/$BRC_TAG"' in c]
        activate = [c for c in chunks if 'consumer-staged.sh activate' in c]
        self.assertEqual((len(pre), len(publish), len(activate)), (1, 1, 1))
        self.assertLess(chunks.index(pre[0]), chunks.index(publish[0]))
        self.assertLess(chunks.index(publish[0]), chunks.index(activate[0]))
        for chunk in (pre[0], publish[0], activate[0]):
            self.assertNotRegex(chunk, r'(?m)^        (if:|continue-on-error:)')
        self.assertNotRegex(source, r'(?m)^    continue-on-error:')
        self.assertIn('set -euo pipefail', pre[0])
        first_effect = re.search(r'(?m)^          (?:git push |gh release (?:create|edit) )', source)
        self.assertIsNotNone(first_effect)
        self.assertLess(source.index('consumer-staged.sh prepare'), first_effect.start())
        self.assertIn('cmp "$RUNNER_TEMP/release/$zname" "$dest/$zname"', activate[0])
        self.assertIn('consumer-staged.sh activate "$dest/$zname" "$BRC_VERSION"', activate[0])
        self.assertNotIn('curl ', SCRIPT.read_text().split('  activate)\n', 1)[1])

    def test_missing_dependency_blocks_simulated_publication_and_stage_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_path = root / 'bin'
            bin_path.mkdir()
            log = root / 'calls'
            # Fail the BDFGF download only; all preceding operations are inert doubles.
            mocks = {
                'curl': '''#!/bin/bash
set -eu
printf 'curl %s\\n' "${*: -1}" >> "$CALLS"
[[ "${*: -1}" != *bulk-download-for-gravity-forms.4.2.0.zip || "$FAIL_BULK" != 1 ]] || exit 22
while [[ "$1" != -o ]]; do shift; done
shift
printf 'fixture' > "$1"
if [[ "$1" == *gf-authentic.zip ]]; then truncate -s 5300290 "$1"; fi
''',
                'php': '''#!/bin/bash
set -eu
printf 'php %s\\n' "$*" >> "$CALLS"
case "$*" in
  *'core version'*) echo 6.8.3;;
  *'plugin get gravityforms --field=version'*) echo 3.1.1.1;;
  *'plugin get bulk-download-for-gravity-forms --field=version'*) echo 4.2.0;;
  *'plugin get gf-bulk-rename-counter --field=version'*) echo 2.4.1;;
  *'--field=status'*) echo active;;
esac
''',
                'sha256sum': '''#!/bin/bash
set -eu
if [[ "$*" == '-c -' ]]; then read -r digest filename; test -s "$filename"; else exec /usr/bin/sha256sum "$@"; fi
''',
                'unzip': '#!/bin/bash\nexit 0\n',
                'python3': '''#!/bin/bash
set -eu
[[ "$1" == scripts/release/bdfgf_identity.py && "$2" == */bulk-authentic.zip ]]
test -f "$2"
printf 'shared-admission %s\\n' "$*" >> "$CALLS"
''',
                'git': '#!/bin/bash\n[[ "$1" == hash-object ]] || exit 90\necho 77df109a1ad6d74c019f37bd419d178cae64d9e5\n',
            }
            for name, body in mocks.items():
                path = bin_path / name
                path.write_text(body)
                path.chmod(0o700)
            env = dict(os.environ, PATH=str(bin_path)+os.pathsep+os.environ['PATH'], CALLS=str(log), FAIL_BULK='1')
            for case in ('reject', 'accept'):
                runner = root / case
                runner.mkdir()
                env.update(RUNNER_TEMP=str(runner), FAIL_BULK='1' if case == 'reject' else '0')
                marker = runner / 'simulated-publication'
                result = subprocess.run(['/bin/bash', '-e', '-c', 'bash "$1" prepare\ntouch "$2"', 'control', str(SCRIPT), str(marker)], env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode == 0, case == 'accept', result.stderr)
                self.assertEqual(marker.exists(), case == 'accept')
                self.assertEqual((runner/'brc-consumer-stage/admitted.sha256').exists(), case == 'accept')
                if case == 'accept':
                    downloaded = runner / 'public.zip'
                    downloaded.write_bytes(b'synthetic public package')
                    before = log.read_text().count('curl ')
                    self.assertEqual(log.read_text().count('shared-admission '), 2)
                    result = subprocess.run(['/bin/bash', str(SCRIPT), 'activate', str(downloaded), '2.4.1'], env=env, capture_output=True, text=True, timeout=20)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(log.read_text().count('curl '), before)
                    self.assertEqual(log.read_text().count('shared-admission '), 3)
                    self.assertIn('plugin install '+str(downloaded)+' --activate', log.read_text())
                    (runner/'brc-consumer-stage/bulk-authentic.zip').write_bytes(b'changed')
                    result = subprocess.run(['/bin/bash', str(SCRIPT), 'activate', str(downloaded), '2.4.1'], env=env, capture_output=True, text=True, timeout=20)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(log.read_text().count('plugin install '+str(downloaded)+' --activate'), 1)


if __name__ == '__main__':
    unittest.main()
