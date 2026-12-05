set -euo pipefail
php -l tests/lab/scenario.php
python3 -m py_compile tests/lab/batch-b-extra.py
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/lab/scenario.php
python3 tests/lab/batch-b-extra.py
