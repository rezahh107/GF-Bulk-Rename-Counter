set -euo pipefail
name="brc-a02-db-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
if docker container inspect "$name" >/dev/null 2>&1; then
  docker rm -f "$name" >/dev/null
fi
rm -f "$RUNNER_TEMP/brc-a02-db.env" "$RUNNER_TEMP/brc-a02-db.password"
echo 'Disposable DB cleanup completed; raw container logs withheld.'
