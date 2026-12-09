set -euo pipefail
exec 3>&1
exec >"$BRC_LAB_DIR/private-step-logs/packages.log" 2>&1
trap 'rc=$?; printf "%s %s\n" "$LINENO" "$rc" > "$BRC_LAB_DIR/private-step-logs/packages.failure"; exit "$rc"' ERR
GF_ZIP=/tmp/brc-gravityforms.zip
BULK_ZIP=/tmp/brc-bulk-download.zip
curl -fsSL --retry 3 -o "$GF_ZIP" "https://raw.githubusercontent.com/rezahh107/Gravity-Presentation-Profiles/$GPP_FIXTURE_COMMIT/tests/fixtures/wu21-packages/gravityforms-3.1.1.1-owner-supplied-source-package.zip"
test "$(stat -c '%s' "$GF_ZIP")" = "$GF_SIZE"
echo "$GF_SHA256  $GF_ZIP" | sha256sum -c -
unzip -tq "$GF_ZIP"
test "$(unzip -p "$GF_ZIP" gravityforms/gravityforms.php | grep -Ec 'Version:[[:space:]]*3[.]1[.]1[.]1')" -eq 1
curl -fsSL --retry 3 --proto '=https' --proto-redir '=https' --max-time 120 --max-filesize 8388608 -o "$BULK_ZIP" "$BULK_ZIP_URL"
python3 scripts/release/bdfgf_identity.py "$BULK_ZIP" --repack-check --extract-to "$BRC_WP_PATH/wp-content/plugins" 2>&3 | tee "$BRC_LAB_DIR/bdfgf-admission.json" >&3
bulk_main="$BRC_WP_PATH/wp-content/plugins/bulk-download-for-gravity-forms/bulk-download-for-gravity-forms.php"
test "$(grep -Ec 'Version:[[:space:]]*4[.]2[.]0' "$bulk_main")" -eq 1
test "$(grep -Fc "define( 'BDFGF_VERSION', '4.2.0' )" "$bulk_main")" -eq 1
test -f "$BRC_WP_PATH/wp-content/plugins/bulk-download-for-gravity-forms/vendor/autoload.php"
{
  echo "Source: $(git rev-parse HEAD)"
  echo "GF fixture: GPP $GPP_FIXTURE_COMMIT / 3.1.1.1 / $(sha256sum "$GF_ZIP" | cut -d' ' -f1)"
  echo "Bulk Download distribution: $BULK_ZIP_URL"
  echo "Bulk Download ZIP sha256: $(sha256sum "$BULK_ZIP" | cut -d' ' -f1)"
  echo "Bulk Download ZIP bytes: $(stat -c '%s' "$BULK_ZIP")"
  echo "Bulk Download content admission: $(cat "$BRC_LAB_DIR/bdfgf-admission.json")"
} | tee "$BRC_LAB_DIR/reports/package-identities.txt"
unzip -q "$GF_ZIP" -d "$BRC_WP_PATH/wp-content/plugins"
host_source="$BRC_WP_PATH/wp-content/plugins/bulk-download-for-gravity-forms/lib/Actions/BulkDownload.php"
test -s "$host_source"
# GitHub blob identity of the exact upstream 4.2.0 source examined.
# Fail closed if the installed WordPress.org distribution differs.
test "$(git hash-object "$host_source")" = "77df109a1ad6d74c019f37bd419d178cae64d9e5"
echo "Installed BulkDownload.php upstream Git blob: $(git hash-object "$host_source")" | tee -a "$BRC_LAB_DIR/reports/package-identities.txt"
echo "Installed BulkDownload.php sha256: $(sha256sum "$host_source" | cut -d' ' -f1)" | tee -a "$BRC_LAB_DIR/reports/package-identities.txt"
