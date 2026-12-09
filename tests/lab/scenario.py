"""Focused diagnosis of lifecycle failure, not a formal PR qualification.
No raw state, tokens, logs, paths or licensed sources enter the evidence artifact.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import traceback

lab=Path(os.environ['BRC_LAB_DIR'])
driver=Path('tests/production-candidate/new-lifecycle-upgrade.py').resolve()
oracle=driver.with_name('new_lifecycle_oracle.py')
root=Path.cwd()
branch='refs/heads/experiment/gfbrc-9-s02-lifecycle-diagnosis-20261209'
if not (lab==Path('/tmp/brc-lab') and os.environ.get('GITHUB_WORKFLOW')=='Focused WordPress engineering laboratory'
        and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==branch):
    raise SystemExit('Wrong disposable diagnosis environment')

# Only emit labels already present as fixed source literals. Never emit
# arbitrary exception text or subprocess output.
labels={}
for path in (driver,oracle):
    for n in ast.walk(ast.parse(path.read_text())):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='need' and len(n.args)==2:
            if isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str):
                msg=n.args[1].value
                labels[msg]=re.sub('[^A-Z0-9]+','_',msg.upper()).strip('_')[:80]

rows=[]
events=[]
def safe_write():
    rows_to_write=rows+events[:12]
    report={'scenario':'gfbrc9-s02-lifecycle-diagnosis',
            'scenario_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'cases':rows_to_write}
    (lab/'focused-result.json').write_text(json.dumps(report,sort_keys=True))

def record_snapshot(frame):
    s=frame.f_locals.get('snapshot')
    if not isinstance(s,dict):
        return
    try:
        exp=json.loads((lab/'new-browser-lifecycle-expected.json').read_text())
        c=s['coverage'];p=s['pending']
        def ids(ranges):
            return {i for a,b in ranges for i in range(a,b+1)}
        known=ids(c['known']);covered=ids(c['covered'])
        row={'case':'BROWSER_BASELINE_COMPARISON','revision':c['rev'],
             'known_count':len(known),'covered_count':len(covered),
             'entry_count':len(s['entry_ids']),'revision_matches':c['rev']==exp['rev'],
             'known_matches':known==set(exp['known']),'covered_matches':covered==set(exp['covered']),
             'entry_ids_match':s['entry_ids']==exp['entry_ids'],'form_matches':s['form']==exp['form'],
             'pending_ids_match':p['ids']==exp['ids'],'pending_all_match':set(p['all'])==set(exp['all_ids']),
             'pending_status_matches':p['status']==exp['status'],'operation_matches':p['id_hash']==exp['id_hash'],
             'receipt_matches':p['zip_sha']==exp['receipt'],'user_matches':p['user']==exp['user'],
             'pending_form_matches':p['form']==exp['form'],'counts_match':(p['files'],p['zero_entries'],p['zero'])==(1,0,False)}
        if len(rows)<9:
            rows.append(row)
    except (KeyError,TypeError,ValueError):
        rows.append({'case':'BROWSER_BASELINE_COMPARISON','malformed_snapshot':True})

php_labels={
    'Disposable lifecycle witness required':'PHP_WITNESS_CONTEXT',
    'Wrong lifecycle witness form':'PHP_WRONG_FORM',
    'Missing lifecycle history':'PHP_MISSING_HISTORY',
    'Invalid lifecycle state or operation identity':'PHP_INVALID_STATE_OR_IDENTITY',
    'Invalid fixture table':'PHP_INVALID_TABLE',
    'Incomplete lifecycle Entry inventory':'PHP_INCOMPLETE_ENTRIES',
    'Wrong lifecycle Entry identity':'PHP_WRONG_ENTRY',
    'Disposable authentic lifecycle lab required':'PHP_LIFECYCLE_CONTEXT',
    'Lifecycle fixture identity changed':'PHP_FIXTURE_IDENTITY',
}
def trace(frame,event,arg):
    path=Path(frame.f_code.co_filename)
    if path not in (driver,oracle):
        return None
    if event=='call' and frame.f_code.co_name=='browser_expected':
        record_snapshot(frame)
    if event=='exception' and len(events)<12:
        kind,exc,_=arg
        if kind not in (StopIteration,GeneratorExit):
            label=labels.get(str(exc),'UNCLASSIFIED')
            caller=frame.f_back
            row={'case':'EXCEPTION','file':'DRIVER' if path==driver else 'ORACLE',
                 'line':frame.f_lineno,'exception_type':kind.__name__.upper(),'predicate':label}
            if caller and Path(caller.f_code.co_filename) in (driver,oracle):
                row['caller_line']=caller.f_lineno
            if frame.f_code.co_name=='cli':
                result=frame.f_locals.get('result')
                if result is not None:
                    row['exit']=max(0,result.returncode)
                    stderr=result.stderr or ''
                    row['php_reason']=next((code for message,code in php_labels.items() if message in stderr),'PHP_UNCLASSIFIED')
            if row not in events:
                events.append(row)
    return trace

rows.append({'case':'AUTHENTIC_BROWSER_FIXTURE','completed':True})
sys.path.insert(0,str(driver.parent))
sys.argv=[str(driver),str(lab/'published-2.3.2.zip'),str(lab/'published-2.4.0.zip')]
try:
    sys.settrace(trace)
    runpy.run_path(str(driver),run_name='__main__')
except BaseException as exc:
    sys.settrace(None)
    frames=[f for f in traceback.extract_tb(exc.__traceback__) if Path(f.filename) in (driver,oracle)]
    terminal=frames[-1] if frames else None
    row={'case':'DIAGNOSIS_TERMINAL','completed':False,'exception_type':type(exc).__name__.upper(),
         'predicate':labels.get(str(exc),'UNCLASSIFIED')}
    if terminal:
        row['line']=terminal.lineno
        row['file']='DRIVER' if Path(terminal.filename)==driver else 'ORACLE'
    rows.append(row)
    safe_write()
    raise SystemExit(1)
finally:
    sys.settrace(None)
rows.append({'case':'DIAGNOSIS_TERMINAL','completed':True})
safe_write()
