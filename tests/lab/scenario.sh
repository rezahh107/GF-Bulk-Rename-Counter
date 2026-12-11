set -euo pipefail
# Existing isolated lab only. Verify exact product bytes before browser exercise.
test "$(sha256sum "$BRC_TARGET_ZIP" | cut -d' ' -f1)" = "9f34362879ec002b2ae879a5c43ba5a64841c072487519634271ab243259d417"
php -l tests/lab/scenario.php
node --check tests/lab/entry-review.cjs
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/lab/scenario.php
npm install --no-save --ignore-scripts --no-audit --package-lock=false playwright-core@1.55.0
chrome="$(command -v google-chrome || command -v google-chrome-stable || command -v chromium)"
BRC_CHROME="$chrome" node tests/lab/entry-review.cjs
