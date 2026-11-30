"""Invoke accepted independent comparator, not formal browser qualification."""
import importlib.util,json,os,hashlib
from pathlib import Path
lab=Path(os.environ['BRC_LAB_DIR'])
private=lab/'deletion-private'
report=lab/'focused-result.json'
data=json.loads(report.read_text())
path=Path('tests/production-candidate/recent-assert.py')
raw=path.read_bytes()
if hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!='5a6d6cab9e4b01467ea03246e1209b7d83919bb4':
    raise RuntimeError('accepted comparator changed')
spec=importlib.util.spec_from_file_location('recent_assert',path)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
bad=False
for case in ('A','B','C','D'):
    z=private/(case+'.zip'); expected=private/(case+'.json')
    r={'case':case,'stage':'COMPARATOR'}
    if not expected.is_file():
        r['result']='MISSING_ORACLE';bad=True
    elif not z.is_file():
        r['result']='NO_PRODUCT_ARCHIVE'
    else:
        try:
            occ=json.loads(expected.read_text())
            for item in occ:
                item['member_name']=item['candidate']
            checked=m.verify_archive(z,occ)
            r.update(result='PASS',count=checked['observed_members'],archive_sha256=checked['archive_sha256'].upper())
        except m.OracleError:
            r['result']='REJECTED';bad=True
        finally:
            z.unlink(missing_ok=True)
    data['cases'].append(r)
    report.write_text(json.dumps(data,separators=(',',':')))
if bad:
    raise RuntimeError('comparator incomplete')
