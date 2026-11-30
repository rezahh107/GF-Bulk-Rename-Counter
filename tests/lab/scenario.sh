set -euo pipefail
export BRC_REPO_ROOT="$(pwd -P)"
export BRC_SCENARIO_SOURCE_SHA="$(sha256sum tests/lab/scenario.php | cut -d' ' -f1)"
# Pre-execution witness is independent of PHP bootstrap and valid even on fatal/parse error.
phase=PHP_LINT
diagnostic="$BRC_LAB_DIR/private-step-logs/deletion-private.log"
retain_failure() {
  local rc=$?
  export BRC_FAILURE_PHASE="$phase" BRC_FAILURE_RC="$rc"
  python3 - <<'PY'
import hashlib,json,os,re
from pathlib import Path
lab=Path(os.environ['BRC_LAB_DIR']); p=lab/'focused-result.json'
digest=os.environ['BRC_SCENARIO_SOURCE_SHA']
r={'scenario':'deletion-contract-qualification','scenario_source_sha256':digest,'cases':[]}
# Retain only safe observations from the real scenario, not unrestricted output.
try:
    prev=json.loads(p.read_text())
    if prev.get('scenario_source_sha256')==digest and prev.get('scenario')==r['scenario']:
        for row in prev['cases']:
            if isinstance(row,dict) and 1<=len(row)<=24 and all(re.fullmatch(r'[a-z][a-z0-9_]{0,39}',k) and (type(v) is bool or type(v) is int and 0<=v<=10**9 or type(v) is str and re.fullmatch(r'[A-Z0-9_.-]{1,80}',v)) for k,v in row.items()):
                r['cases'].append(row)
except (OSError,ValueError,TypeError,KeyError):pass
raw=(lab/'private-step-logs/deletion-private.log').read_text(errors='replace') if (lab/'private-step-logs/deletion-private.log').is_file() else ''
categories=[('PARSE_ERROR',r'Parse error|syntax error'),('FUNCTION_REDECLARED',r'Cannot redeclare'),('MISSING_FILE',r'Failed opening required|No such file or directory|failed to open stream'),('TYPE_ERROR',r'TypeError|must be of type'),('UNDEFINED_FUNCTION',r'undefined function'),('UNDEFINED_CLASS',r'Class .* not found'),('CONTROLLED_ASSERTION',r'Failed controlled assertion|Setup witness retained|Case witnesses retained'),('PHP_FATAL_OTHER',r'Fatal error|Uncaught')]
kind=next((k for k,pat in categories if re.search(pat,raw,re.I)),'NO_CLASSIFIED_ERROR')
failure={'case':'EXECUTION_FAILURE','stage':os.environ['BRC_FAILURE_PHASE'],'error_class':kind,'exit_code':int(os.environ['BRC_FAILURE_RC'])}
if kind=='PARSE_ERROR':
    match=re.search(r'(?i)(?:on line|:\s*line)\s+(\d{1,6})',raw)
    if match: failure['parse_line']=int(match.group(1))
r['cases'].append(failure)
while len(json.dumps(r))>3900 and len(r['cases'])>1:
    r['cases'].pop(0)
p.write_text(json.dumps(r))
PY
  exit "$rc"
}
trap retain_failure ERR
php -l tests/lab/scenario.php >"$diagnostic" 2>&1
phase=WPCLI_REQUIRE
export BRC_SCENARIO_FILE="$BRC_REPO_ROOT/tests/lab/scenario.php"
php "$BRC_WP_CLI" --path="$BRC_WP_PATH" --user=bootstrap_admin eval 'require getenv("BRC_SCENARIO_FILE");' >>"$diagnostic" 2>&1
phase=PYTHON_COMPARATOR
python3 tests/lab/deletion-compare.py >>"$diagnostic" 2>&1
