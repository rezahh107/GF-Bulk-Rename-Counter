#!/usr/bin/env bash
# Stage dependencies before publication; activate only the downloaded public ZIP afterwards.
set -euo pipefail
mode="${1:?prepare or activate required}"
root="${RUNNER_TEMP:?}/brc-consumer-stage"
wp_path="$root/wordpress"
wp_cli="$root/wp-cli.phar"
gf="$root/gf-authentic.zip"
bulk="$root/bulk-authentic.zip"
check_wp_cli() {
  echo "ce34ddd838f7351d6759068d09793f26755463b4a4610a5a5c0a97b68220d85c  $wp_cli" | sha256sum -c -
}
check_packages() {
  test "$(stat -c '%s' "$gf")" = 5300290
  echo "542f56ae0747f3661d1474996527298027db3fb8ed3e6469a6391aaabf61069b  $gf" | sha256sum -c -
  # Preserve the old strict admission pending independent distribution provenance.
  echo "f42355c61535c9408c2668081f86e542912752b98ea1f301aa967f91c18592a4  $bulk" | sha256sum -c -
  unzip -tq "$gf"
  unzip -tq "$bulk"
}
check_host() {
  test "$(php "$wp_cli" core version --path="$wp_path")" = 6.8.3
  for spec in "gravityforms 3.1.1.1" "bulk-download-for-gravity-forms 4.2.0"; do
    read -r slug expected <<< "$spec"
    test "$(php "$wp_cli" --path="$wp_path" plugin get "$slug" --field=version)" = "$expected"
    test "$(php "$wp_cli" --path="$wp_path" plugin get "$slug" --field=status)" = active
  done
  test "$(git hash-object "$wp_path/wp-content/plugins/bulk-download-for-gravity-forms/lib/Actions/BulkDownload.php")" = 77df109a1ad6d74c019f37bd419d178cae64d9e5
  php "$wp_cli" --path="$wp_path" eval 'if (!class_exists("GFAPI") || !defined("BDFGF_VERSION") || BDFGF_VERSION !== "4.2.0") { exit(1); }'
}
php -r 'exit((PHP_MAJOR_VERSION === 8 && PHP_MINOR_VERSION === 2) ? 0 : 1);'
case "$mode" in
  prepare)
    test "$#" -eq 1
    umask 077
    mkdir "$root"
    mkdir "$wp_path"
    curl -fsSL --retry 3 -o "$wp_cli" https://github.com/wp-cli/wp-cli/releases/download/v2.12.0/wp-cli-2.12.0.phar
    check_wp_cli
    php "$wp_cli" core download --path="$wp_path" --version=6.8.3 --force
    php "$wp_cli" core verify-checksums --path="$wp_path" --version=6.8.3
    curl -fsSL --retry 3 -o "$gf" https://raw.githubusercontent.com/rezahh107/Gravity-Presentation-Profiles/fd661f562e52b68542ea12126842709ea8916114/tests/fixtures/wu21-packages/gravityforms-3.1.1.1-owner-supplied-source-package.zip
    curl -fsSL --retry 3 -o "$bulk" https://downloads.wordpress.org/plugin/bulk-download-for-gravity-forms.4.2.0.zip
    check_packages
    php "$wp_cli" config create --path="$wp_path" --dbname=wordpress --dbuser=root --dbpass=brc-consumer-ci-only --dbhost=127.0.0.1:3306 --skip-check
    php "$wp_cli" core install --path="$wp_path" --url=http://127.0.0.1:8080 --title="BRC Consumer Verification" --admin_user=bootstrap_admin --admin_password=brc-ci-only-2026 --admin_email=bootstrap@example.invalid --skip-email
    unzip -q "$gf" -d "$wp_path/wp-content/plugins"
    unzip -q "$bulk" -d "$wp_path/wp-content/plugins"
    php "$wp_cli" --path="$wp_path" plugin activate gravityforms bulk-download-for-gravity-forms
    check_host
    sha256sum "$wp_cli" "$gf" "$bulk" > "$root/admitted.sha256"
    echo 'PASS_CONSUMER_DEPENDENCIES_STAGED_BEFORE_PUBLICATION'
    ;;
  activate)
    test "$#" -eq 3
    zip="$2"
    version="$3"
    test -f "$zip"
    test -f "$root/admitted.sha256"
    sha256sum -c "$root/admitted.sha256"
    check_wp_cli
    check_packages
    check_host
    php "$wp_cli" --path="$wp_path" plugin install "$zip" --activate
    test "$(php "$wp_cli" --path="$wp_path" plugin get gf-bulk-rename-counter --field=version)" = "$version"
    test "$(php "$wp_cli" --path="$wp_path" plugin get gf-bulk-rename-counter --field=status)" = active
    php "$wp_cli" --path="$wp_path" eval 'if (!class_exists("GFAPI") || !defined("BDFGF_VERSION") || !has_filter("bdfgf_entry_filename") || !defined("GFBULKRENAME_VERSION")) { exit(1); } echo "Real dependencies and release plugin hook active\n";'
    ;;
  *) exit 2 ;;
esac
