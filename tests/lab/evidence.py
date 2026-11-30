"""Never upload raw scenario logs, dependency packages, cookies or arbitrary files."""
import json, os, re, hashlib
from pathlib import Path
lab=Path('/tmp/brc-lab')
out=lab/'focused-public'
out.mkdir(parents=True,exist_ok=False)
identity=lab/'focused-identity.json'
if not identity.is_file():
    (out/'status.json').write_text('{"classification":"FOCUSED_EXPERIMENT_NOT_FORMAL","status":"SETUP_NOT_PROVEN"}\n')
    raise SystemExit(1)
data=json.loads(identity.read_text())
(out/'identity.json').write_text(json.dumps(data,sort_keys=True)+'\n')
status=os.environ.get('SCENARIO_OUTCOME','')
# Scenario output uses a deliberately bounded numeric/boolean/enumerated schema.
# The scenario itself independently defines and asserts its expected behavior.
# Unknown reports are withheld, never copied blindly.
result=lab/'focused-result.json'
try:
    if not result.is_file() or result.is_symlink() or result.stat().st_size>12288:
        raise ValueError('missing report')
    r=json.loads(result.read_text())
    if set(r)!={'scenario','scenario_source_sha256','cases'} or not re.fullmatch(r'[a-z0-9-]{1,80}',r['scenario']) or not re.fullmatch(r'[a-f0-9]{64}',r['scenario_source_sha256']) or not isinstance(r['cases'],list) or not 1<=len(r['cases'])<=48:
        raise ValueError('invalid report')
    for row in r['cases']:
        if not isinstance(row,dict) or not 1<=len(row)<=24:
            raise ValueError('invalid case')
        for k,v in row.items():
            if not re.fullmatch(r'[a-z][a-z0-9_]{0,39}',k) or not (type(v) is bool or type(v) is int and 0<=v<=10**9 or type(v) is str and re.fullmatch(r'[A-Z0-9_.-]{1,80}',v)):
                raise ValueError('unsafe field')
    (out/'observations.json').write_text(json.dumps(r,sort_keys=True)+'\n')
except (ValueError,OSError,TypeError,KeyError):
    (out/'status.json').write_text('{"classification":"FOCUSED_EXPERIMENT_NOT_FORMAL","status":"OBSERVATIONS_WITHHELD"}\n')
    raise SystemExit(1)
(out/'status.json').write_text(json.dumps({'classification':'FOCUSED_EXPERIMENT_NOT_FORMAL','scenario_outcome':status,'observations_sha256':hashlib.sha256((out/'observations.json').read_bytes()).hexdigest()},sort_keys=True)+'\n')
if status!='success':
    raise SystemExit(1)
