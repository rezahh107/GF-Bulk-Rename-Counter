set -euo pipefail
php -l tests/lab/scenario.php
# WP-CLI eval-file evaluates file contents; use a real require so source identity
# and include location do not depend on eval's __DIR__ / __FILE__.
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval 'require getenv("GITHUB_WORKSPACE")."/tests/lab/scenario.php";'
python3 tests/lab/deletion-comparator.py
