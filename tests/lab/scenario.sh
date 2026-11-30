set -euo pipefail
php -l tests/lab/scenario.php
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/lab/scenario.php
python3 tests/lab/deletion-compare.py
