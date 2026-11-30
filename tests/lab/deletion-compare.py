"""Use the unchanged independent comparator on actual coherent ZIPs; negative control with omitted occurrence."""
import importlib.util,json,os,zipfile
from pathlib import Path
lab=Path(os.environ['BRC_LAB_DIR'])
p=Path('tests/production-candidate/recent-assert.py')
spec=importlib.util.spec_from_file_location('accepted_oracle',p)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
report_path=lab/'focused-result.json'
r=json.loads(report_path.read_text())
for label in ('A','B'):
    row=next(x for x in r['cases'] if x['case']==label)
    oracle=json.loads((lab/f'deletion-{label}.json').read_text())
    _,expected=m.expected_occurrences(oracle,'50')
    path=lab/f'deletion-{label}.zip'
    # A deliberately altered expected list must be rejected by actual comparator.
    result=m.verify_archive(path,expected)
    row['comparator_pass']=result['observed_members']==len(expected)
    try:
        m.verify_archive(path,expected[:-1])
    except m.OracleError as e:
        row['comparator_negative']=str(e).startswith('OCCURRENCE_MISMATCH')
    else:row['comparator_negative']=False
    report_path.write_text(json.dumps(r))
    if not row['comparator_pass'] or not row['comparator_negative']:raise RuntimeError('Comparator control failed')
