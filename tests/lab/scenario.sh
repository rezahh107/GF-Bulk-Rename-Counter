set -euo pipefail
# Only the relevant NEW browser fixture and lifecycle driver, not full PR CI.
test "$GITHUB_REPOSITORY" = "rezahh107/GF-Bulk-Rename-Counter"
test "$GITHUB_WORKFLOW" = "Focused WordPress engineering laboratory"
test "$GITHUB_EVENT_NAME" = push
test "$GITHUB_REF" = "refs/heads/experiment/gfbrc-9-s02-lifecycle-diagnosis-20261209"
test "$BRC_LAB_DIR" = /tmp/brc-lab
test "$BRC_WP_PATH" = /tmp/brc-wordpress
stage=SETUP
trap 'rc=$?; if [[ ! -f "$BRC_LAB_DIR/focused-result.json" ]]; then python3 -c '"'"'import os,json,hashlib,sys; from pathlib import Path; Path(os.environ["BRC_LAB_DIR"],"focused-result.json").write_text(json.dumps({"scenario":"gfbrc9-s02-lifecycle-diagnosis","scenario_source_sha256":hashlib.sha256(Path("tests/lab/scenario.py").read_bytes()).hexdigest(),"cases":[{"case":"SETUP_FAILED","stage":sys.argv[1],"exit":int(sys.argv[2])}]}))'"'"' "$stage" "$rc"; fi; exit "$rc"' ERR
php -l tests/production-candidate/new-mutate.php
node --check tests/production-candidate/new-browser.cjs
python3 -m py_compile tests/lab/scenario.py tests/production-candidate/new-lifecycle-upgrade.py
stage=FIXTURES
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/integration/setup.php
mkdir -p "$BRC_WP_PATH/wp-content/mu-plugins"
cp tests/production-candidate/LabPaging.php "$BRC_WP_PATH/wp-content/mu-plugins/gfbrc-lab-paging.php"
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/production-candidate/prepare.php
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/integration/create-http-auth.php
stage=BROWSER
export BRC_CHROME="$(command -v google-chrome || command -v google-chrome-stable || command -v chromium)"
test -n "$BRC_CHROME"
npm install --no-save --ignore-scripts --no-audit --package-lock=false playwright-core@1.55.0
node tests/production-candidate/new-browser.cjs
stage=SETTINGS_SEED
GFBRC_LIFECYCLE_PHASE=seed php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/production-candidate/settings-lifecycle.php
stage=PUBLISHED_PACKAGES
old="$BRC_LAB_DIR/published-2.3.2.zip"
latest="$BRC_LAB_DIR/published-2.4.0.zip"
curl -fsSL --retry 2 --max-time 120 -o "$old" https://github.com/rezahh107/GF-Bulk-Rename-Counter/releases/download/v2.3.2/gf-bulk-rename-counter-2.3.2.zip
test "$(stat -c '%s' "$old")" = 82200
echo "3908e30c9e137bc502f3c22e12865ecdb48edd05fdbd46f1f584771e0e61406a  $old" | sha256sum -c -
unzip -tq "$old"
curl -fsSL --retry 2 --max-time 120 -o "$latest" https://github.com/rezahh107/GF-Bulk-Rename-Counter/releases/download/v2.4.0/gf-bulk-rename-counter-2.4.0.zip
test "$(stat -c '%s' "$latest")" = 98416
echo "9a7017689562ae17e2934494e3bc581ad2a3c50811447b4d2d264e5846735648  $latest" | sha256sum -c -
unzip -tq "$latest"
stage=DRIVER
python3 tests/lab/scenario.py
