set -euo pipefail
# Version-controlled scenario entrypoint; edit on a dedicated experiment branch.
php -l tests/lab/scenario.php
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval-file tests/lab/scenario.php
