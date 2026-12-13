set -euo pipefail
# H1 reference digest from the independently received 16-member product ZIP.
h1=1efe4108c43df0312120564171565085f9ba78c8
test "$(git rev-parse "$h1^{tree}")" = 2bc1352f80fbf80b9bed74f0a22965a27213f501
test "$(git diff --name-only "$h1" HEAD | LC_ALL=C sort)" = $'tests/lab/entry-review.cjs\ntests/lab/scenario.php\ntests/lab/scenario.sh'
test "$(sha256sum "$BRC_TARGET_ZIP" | cut -d' ' -f1)" = ebd838a0016c3d02c0b47371a5cd7051e1b9bd339fd9da7ed2ea198c687c1e3b
python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ['BRC_LAB_DIR']) / 'focused-identity.json'
d = json.loads(p.read_text())
assert d['installed_members'] == 16
assert d['package_sha256'] == 'ebd838a0016c3d02c0b47371a5cd7051e1b9bd339fd9da7ed2ea198c687c1e3b'
PY
php -l tests/lab/scenario.php
node --check tests/lab/entry-review.cjs
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/lab/scenario.php
npm install --no-save --ignore-scripts --no-audit --package-lock=false playwright-core@1.55.0
chrome="$(command -v google-chrome || command -v google-chrome-stable || command -v chromium)"
BRC_CHROME="$chrome" node tests/lab/entry-review.cjs
