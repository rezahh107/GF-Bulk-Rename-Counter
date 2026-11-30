set -euo pipefail
exec 3>&1
exec >"$BRC_LAB_DIR/private-step-logs/wordpress.log" 2>&1
trap 'rc=$?; printf "%s %s\n" "$LINENO" "$rc" > "$BRC_LAB_DIR/private-step-logs/wordpress.failure"; exit "$rc"' ERR
# Existing WordPress install uses the already verified WP-CLI PHAR.
test "$(command -v php)" = "$BRC_PHP_BIN"
test "$(php -r 'echo PHP_VERSION, "|", realpath(PHP_BINARY), "|", hash_file("sha256", PHP_BINARY);')" = "$BRC_PHP_ID"
read -r dbpass < "$RUNNER_TEMP/brc-a02-db.password"
adminpass=$(openssl rand -hex 24)
printf '::add-mask::%s\n::add-mask::%s\n' "$dbpass" "$adminpass" >&3
php "$BRC_WP_CLI" core download --path="$BRC_WP_PATH" --version=6.8.3 --force
php "$BRC_WP_CLI" config create --path="$BRC_WP_PATH" --dbname=wordpress --dbuser=root --dbpass="$dbpass" --dbhost=127.0.0.1:3306 --skip-check
chmod 600 "$BRC_WP_PATH/wp-config.php"
rm -f "$RUNNER_TEMP/brc-a02-db.password"
php "$BRC_WP_CLI" core install --path="$BRC_WP_PATH" --url="$BRC_BASE_URL" --title="Synthetic BRC Lab" --admin_user=bootstrap_admin --admin_password="$adminpass" --admin_email="bootstrap@example.invalid" --skip-email
unset dbpass adminpass
# WP-CLI installed this path-based sandbox with /brc-wordpress/
# appended to home/siteurl, while the HTTP document root is /.
# Pin both genuine WP URL options to the actual sandbox origin.
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" option update siteurl "$BRC_BASE_URL"
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" option update home "$BRC_BASE_URL"
test "$(php "$BRC_WP_CLI" --path="$BRC_WP_PATH" option get siteurl)" = "$BRC_BASE_URL"
test "$(php "$BRC_WP_CLI" --path="$BRC_WP_PATH" option get home)" = "$BRC_BASE_URL"
test "$(php "$BRC_WP_CLI" core version --path="$BRC_WP_PATH")" = "6.8.3"
# Verify the actual WP-CLI consumer and the same HTTP server used by later tests.
code='echo PHP_VERSION, "|", realpath(PHP_BINARY), "|", hash_file("sha256", PHP_BINARY);'
test "$(php "$BRC_WP_CLI" --quiet --path="$BRC_WP_PATH" eval "$code")" = "$BRC_PHP_ID"
printf 'PHP_PREFLIGHT_WPCLI_WP=%s\nWP_PREFLIGHT_VERSION=6.8.3\n' "$BRC_PHP_ID" >&3
db=$(php "$BRC_WP_CLI" --quiet --path="$BRC_WP_PATH" eval 'global $wpdb; echo $wpdb->get_var("SELECT VERSION()");')
[[ "$db" =~ ^11\.4\.8([-+][A-Za-z0-9.+-]+)?$ ]]
printf 'WP_DB_PREFLIGHT_VERSION=%s\n' "$db" >&3
probe="$BRC_WP_PATH/brc-runtime-preflight.php"
test ! -e "$probe"
trap 'rm -f "$probe"' EXIT
printf '%s\n' "<?php $code" > "$probe"
php -S 127.0.0.1:8080 -t "$BRC_WP_PATH" >"$BRC_LAB_DIR/http-server.log" 2>&1 &
pid=$!
printf '%s\n' "$pid" > "$BRC_LAB_DIR/http-server.pid"
for i in $(seq 1 30); do
  if http_id=$(curl -fsS --max-time 3 "$BRC_BASE_URL/brc-runtime-preflight.php" 2>/dev/null); then break; fi
  sleep 1
done
test "$http_id" = "$BRC_PHP_ID"
test "$(readlink -f "/proc/$pid/exe")" = "$BRC_PHP_BIN"
test "$(sha256sum "/proc/$pid/exe" | cut -d' ' -f1)" = "${BRC_PHP_ID##*|}"
rm -f "$probe"
trap - EXIT
printf 'PHP_PREFLIGHT_HTTP_WORKER=%s\n' "$BRC_PHP_ID" >&3
