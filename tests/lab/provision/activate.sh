set -euo pipefail
exec >"$BRC_LAB_DIR/private-step-logs/activate.log" 2>&1
trap 'rc=$?; printf "%s %s\n" "$LINENO" "$rc" > "$BRC_LAB_DIR/private-step-logs/activate.failure"; exit "$rc"' ERR
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" plugin activate gravityforms bulk-download-for-gravity-forms
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" plugin install "$BRC_TARGET_ZIP" --activate
for spec in "gravityforms 3.1.1.1" "bulk-download-for-gravity-forms 4.2.0" "gf-bulk-rename-counter $BRC_TARGET_VERSION"; do
  read -r slug expected <<< "$spec"
  version="$(php "$BRC_WP_CLI" --path="$BRC_WP_PATH" plugin get "$slug" --field=version)"
  test "$version" = "$expected"
  test "$(php "$BRC_WP_CLI" --path="$BRC_WP_PATH" plugin get "$slug" --field=status)" = active
  echo "$slug activated: $version"
done
