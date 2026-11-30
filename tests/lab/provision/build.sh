set -euo pipefail
exec >"$BRC_LAB_DIR/private-step-logs/build.log" 2>&1
trap 'rc=$?; printf "%s %s\n" "$LINENO" "$rc" > "$BRC_LAB_DIR/private-step-logs/build.failure"; exit "$rc"' ERR
python3 scripts/release/release.py build --output-dir "$BRC_LAB_DIR/target-package" --expected-head "$(git rev-parse HEAD)"
target_version="$(python3 scripts/release/release.py version)"
zip="$BRC_LAB_DIR/target-package/gf-bulk-rename-counter-$target_version.zip"
python3 scripts/release/release.py validate --zip "$zip" --checksum "$zip.sha256" --manifest "$zip.manifest.json" --expected-head "$(git rev-parse HEAD)"
echo "BRC_TARGET_ZIP=$zip" >> "$GITHUB_ENV"
echo "BRC_TARGET_VERSION=$target_version" >> "$GITHUB_ENV"
