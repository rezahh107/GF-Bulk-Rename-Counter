set -euo pipefail
umask 077
exec 3>&1
exec >"$BRC_LAB_DIR/private-step-logs/php_setup.log" 2>&1
stage=prepare
trap 'rc=$?; printf "PHP_PROVISIONING_FAILURE stage=%s rc=%s\n" "$stage" "$rc" >&3; exit "$rc"' ERR
started=$SECONDS
host_php=$(command -v php || true)
prefix=$(realpath -m "$RUNNER_TEMP/brc-php-8.2.35")
build=$(mktemp -d "$RUNNER_TEMP/brc-php-source.XXXXXX")
trap 'rm -rf "$build"' EXIT
test ! -e "$prefix"
cd "$build"
stage=official_source
curl -fsSL --retry 3 --max-time 120 -o php-8.2.35.tar.gz https://www.php.net/distributions/php-8.2.35.tar.gz
printf '%s  %s\n' 9db4204f0a2d1911277ae832185e07bb4c3b3559772753a70d2968ca346d6910 php-8.2.35.tar.gz | sha256sum -c -
printf 'PHP_SOURCE_SHA256=%s\n' "$(sha256sum php-8.2.35.tar.gz | cut -d' ' -f1)" >&3
tar -xzf php-8.2.35.tar.gz
stage=build_dependencies
sudo apt-get update -q
sudo apt-get install -y -q --no-install-recommends build-essential pkg-config autoconf bison re2c libxml2-dev libssl-dev libcurl4-openssl-dev zlib1g-dev libzip-dev libonig-dev libsqlite3-dev libicu-dev libpng-dev libjpeg-dev libfreetype6-dev libsodium-dev
stage=configure
cd php-8.2.35
CFLAGS='-O2 -g0' ./configure --prefix="$prefix" --with-config-file-path="$prefix/etc" --with-config-file-scan-dir="$prefix/etc/conf.d" --disable-cgi --disable-phpdbg --without-pear --with-openssl --with-curl --with-zlib --with-zip --enable-mbstring --enable-gd --with-jpeg --with-freetype --enable-intl --enable-exif --with-mysqli=mysqlnd --with-pdo-mysql=mysqlnd --with-sodium --enable-opcache --enable-pcntl --enable-bcmath
stage=compile
make -j"$(nproc)"
stage=install
make install
mkdir -p "$prefix/etc/conf.d"
cp php.ini-production "$prefix/etc/php.ini"
printf '%s\n' 'zend_extension=opcache' 'opcache.enable_cli=0' 'memory_limit=-1' 'date.timezone=UTC' 'openssl.cafile=/etc/ssl/certs/ca-certificates.crt' 'curl.cainfo=/etc/ssl/certs/ca-certificates.crt' > "$prefix/etc/conf.d/brc-lab.ini"
export PATH="$prefix/bin:$PATH" PHPRC="$prefix/etc/php.ini" PHP_INI_SCAN_DIR="$prefix/etc/conf.d"
export BRC_PHP_BIN="$prefix/bin/php"
stage=version_gate
version_guard() { "$1" -n -r 'exit(PHP_VERSION === "8.2.35" ? 0 : 1);'; }
test "$(command -v php)" = "$BRC_PHP_BIN"
version_guard "$BRC_PHP_BIN"
# Exercise the same gate against the runner's prior interpreter, if different.
if test -n "$host_php"; then
  prior=$("$host_php" -n -r 'echo PHP_VERSION;')
  if test "$prior" != 8.2.35; then
    if version_guard "$host_php"; then exit 1; fi
    printf 'PHP_WRONG_PATCH_REJECTED=%s\n' "$prior" >&3
  fi
fi
# Also check the exact comparison against the actually observed wrong patch.
php -r 'exit("8.2.36" === "8.2.35" ? 1 : 0);'
code='echo PHP_VERSION, "|", realpath(PHP_BINARY), "|", hash_file("sha256", PHP_BINARY);'
export BRC_PHP_ID="$(php -r "$code")"
test "$BRC_PHP_ID" = "8.2.35|$BRC_PHP_BIN|$(sha256sum "$BRC_PHP_BIN" | cut -d' ' -f1)"
php -r 'foreach (["zip","mysqli","curl","dom","exif","fileinfo","gd","intl","mbstring","openssl","sodium","xml","xmlreader","xmlwriter","zlib","Phar","Zend OPcache"] as $ext) { if (!extension_loaded($ext)) { fwrite(STDERR,"Missing extension: $ext\n"); exit(1); } } foreach (["proc_open","exec","shell_exec"] as $fn) { if (!function_exists($fn)) exit(1); } if (!class_exists("ZipArchive") || !class_exists("mysqli")) exit(1);'
printf 'PHP_PREFLIGHT_CLI=%s\n' "$BRC_PHP_ID" >&3
printf 'PHP_INI_SHA256=%s PHP_CONF_SHA256=%s\n' "$(sha256sum "$PHPRC" | cut -d' ' -f1)" "$(sha256sum "$PHP_INI_SCAN_DIR/brc-lab.ini" | cut -d' ' -f1)" >&3
php -r 'echo "PHP_EXTENSIONS=", implode(",", get_loaded_extensions()), PHP_EOL;' >&3
stage=subprocess
export BRC_PHP_PROBE="$code"
python3 - <<'PY'
import os, shutil, subprocess
if shutil.which('php') != os.environ['BRC_PHP_BIN'] or subprocess.check_output(['php','-r',os.environ['BRC_PHP_PROBE']],text=True) != os.environ['BRC_PHP_ID']:
    raise SystemExit('Python subprocess runtime mismatch')
PY
node -e 'if (require("child_process").execFileSync("php",["-r",process.env.BRC_PHP_PROBE],{encoding:"utf8"}) !== process.env.BRC_PHP_ID) process.exit(1)'
printf 'PHP_PREFLIGHT_PYTHON_CHILD=%s\nPHP_PREFLIGHT_NODE_CHILD=%s\n' "$BRC_PHP_ID" "$BRC_PHP_ID" >&3
stage=wpcli
curl -fsSL --retry 3 --max-time 120 -o "$BRC_WP_CLI" https://github.com/wp-cli/wp-cli/releases/download/v2.12.0/wp-cli-2.12.0.phar
echo "ce34ddd838f7351d6759068d09793f26755463b4a4610a5a5c0a97b68220d85c  $BRC_WP_CLI" | sha256sum -c -
wpinfo=$(php "$BRC_WP_CLI" --info)
test "$(printf '%s\n' "$wpinfo" | awk '$1=="PHP" && $2=="binary:" {print $3}')" = "$BRC_PHP_BIN"
test "$(printf '%s\n' "$wpinfo" | awk '$1=="PHP" && $2=="version:" {print $3}')" = 8.2.35
test "$(php "$BRC_WP_CLI" --version)" = 'WP-CLI 2.12.0'
printf 'PHP_PREFLIGHT_WPCLI_INFO=%s\n' "$BRC_PHP_ID" >&3
printf '%s\n' "$prefix/bin" >> "$GITHUB_PATH"
printf 'PHPRC=%s\nPHP_INI_SCAN_DIR=%s\nBRC_PHP_BIN=%s\nBRC_PHP_ID=%s\n' "$PHPRC" "$PHP_INI_SCAN_DIR" "$BRC_PHP_BIN" "$BRC_PHP_ID" >> "$GITHUB_ENV"
stage=database
# A runner-local container keeps the pinned MariaDB service but avoids the
# Actions service-container provisioner printing the password in docker create.
name="brc-a02-db-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
dbpass=$(openssl rand -hex 24)
printf '::add-mask::%s\n' "$dbpass" >&3
printf '%s\n' "$dbpass" > "$RUNNER_TEMP/brc-a02-db.password"
printf 'MARIADB_ROOT_PASSWORD=%s\nMARIADB_DATABASE=wordpress\n' "$dbpass" > "$RUNNER_TEMP/brc-a02-db.env"
docker run --rm -d --name "$name" --publish 127.0.0.1:3306:3306 --env-file "$RUNNER_TEMP/brc-a02-db.env" mariadb:11.4.8@sha256:bc474f00629f0123c10f9e1bca193a45d18af15a274cf0656acda64f1086c3b6 >/dev/null
rm -f "$RUNNER_TEMP/brc-a02-db.env"
test "$(docker port "$name" 3306/tcp)" = 127.0.0.1:3306
export BRC_DB_PASSWORD="$dbpass"
for i in $(seq 1 60); do
  if db=$(php -r '$db = new mysqli("127.0.0.1", "root", getenv("BRC_DB_PASSWORD"), "wordpress", 3306); echo $db->query("SELECT VERSION()")->fetch_row()[0];' 2>/dev/null); then break; fi
  sleep 1
done
[[ "$db" =~ ^11\.4\.8([-+][A-Za-z0-9.+-]+)?$ ]]
unset BRC_DB_PASSWORD dbpass
printf 'DB_PREFLIGHT_VERSION=%s LISTENER=127.0.0.1:3306\nPHP_PROVISION_SECONDS=%s\n' "$db" "$((SECONDS-started))" >&3
