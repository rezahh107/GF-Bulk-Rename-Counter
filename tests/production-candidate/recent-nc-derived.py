#!/usr/bin/env python3
"""Falsify the accepted Oracle against mutations of an actual browser subject.
Derived test ZIPs are NOT new browser receipts; source provenance is kept separate.
Run twice (normal Python and python -O) only after NC02 restored/healthy PASS.
"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parent

def load(name, filename):
    spec=importlib.util.spec_from_file_location(name,ROOT/filename)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

nc=load('nc02','recent-nc02.py')

def check_failure(func, accepted_reason, name):
    try: func()
    except Exception as exc:
        # Rejection must originate at accepted Oracle, not arbitrary setup failures.
        nc.require(isinstance(exc, accepted_reason[0]) and str(exc).startswith(accepted_reason[1]), 'UNEXPECTED_NEGATIVE_RESULT '+name)
        return str(exc)
    raise nc.ControlError('FALSE_GREEN '+name)

def main():
    lab=Path('/tmp/brc-lab/nc02')
    nc.require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')=='rezahh107/GF-Bulk-Rename-Counter','REAL_CI_REQUIRED')
    nc.require(os.environ.get('BRC_NC02_DISPOSABLE')=='1','DISPOSABLE_GUARD_REQUIRED')
    head=nc.git('rev-parse','HEAD'); tree=nc.git('rev-parse','HEAD^{tree}')
    nc.require(os.environ.get('BRC_CANDIDATE_HEAD')==head,'HEAD_MISMATCH')
    os.environ['BRC_TRUSTED_SOURCE_ROOT']='/tmp/brc-wordpress/wp-content/uploads/gfbrc-recent-fixture'
    oracle=load('accepted_recent_oracle','recent-assert.py')
    report=json.loads((lab/'reports/nc02-result.json').read_text())
    nc.require(report.get('status')=='PASS' and report.get('source_restored') is True and report['head']==head and report['tree']==tree and report['run']==os.environ.get('GITHUB_RUN_ID') and report['attempt']==os.environ.get('GITHUB_RUN_ATTEMPT'),'NC02_HEALTHY_BASELINE_REQUIRED')
    o,_=oracle.read_evidence(lab,'authentic')
    ids,expected=oracle.expected_occurrences(o,'50')
    archive=lab/'recent-50.zip'; verified=oracle.verify_archive(archive,expected)
    receipt=oracle.verify_browser_receipt(lab,'50',o,archive,verified,'authentic')
    nc.require(len(ids)==50 and len(expected)>2,'INSUFFICIENT_GENUINE_SUBJECT')
    with zipfile.ZipFile(archive) as z:
        original=[(i.filename,z.read(i)) for i in z.infolist()]
    byname=dict(original)
    nc.require(len(byname)==len(original),'BASELINE_MEMBER_NAMES_NOT_UNIQUE')
    mode='optimized' if sys.flags.optimize else 'normal'
    output=lab/f'derived-{mode}'; output.mkdir(mode=0o700)
    results=[]
    def record(control, name, reason, subject, detail=None):
        results.append({'control':control,'case':name,'status':'PASS_EXPECTED_REJECTION', 'reason':reason,
                        'subject_sha256':nc.sha(subject.read_bytes()) if subject.is_file() else None,
                        'subject_bytes':subject.stat().st_size if subject.is_file() else None,'detail':detail})
    def altered(control,name,members,detail=None):
        p=output/(name+'.zip')
        with zipfile.ZipFile(p,'w') as z:
            for n,b in members:z.writestr(n,b)
        reason=check_failure(lambda:oracle.verify_archive(p,expected),(oracle.OracleError,'OCCURRENCE_MISMATCH'),name)
        record(control,name,reason,p,detail)
    target=expected[-1]['member_name']
    altered('NC01','omitted-occurrence',[(n,b) for n,b in original if n!=target],{'missing':target})
    distinct=next(r for r in reversed(expected) if sum(q['entry_id']==r['entry_id'] for q in expected)==1)
    wrong_ids=[i for i in ids if i!=distinct['entry_id']]
    nc.require(len(wrong_ids)==49 and wrong_ids!=ids,'NC03_ENTRY_WINDOW_NOT_CHALLENGED')
    altered('NC03','omitted-entry',[(n,b) for n,b in original if n!=distinct['member_name']],{'expected_ids':ids,'wrong_window_ids':wrong_ids,'missing_entry':distinct['entry_id']})
    repeated=next(r for r in expected if any(q['source_path']==r['source_path'] and q['member_name']!=r['member_name'] for q in expected))
    altered('NC04','lost-repeated-source',[(n,b) for n,b in original if n!=repeated['member_name']],{'missing_occurrence':repeated['member_name'],'source_sha256':repeated['sha256']})
    wrong='nc05-substitution.txt'; nc.require(wrong not in byname,'NC05_NAME_COLLISION')
    altered('NC05','correct-count-wrong-name',[(wrong if n==target else n,b) for n,b in original])
    nc.require(len(byname[target])>0,'NC06_EMPTY_TARGET')
    altered('NC06','same-size-byte-change',[(n,bytes([b[0]^1])+b[1:] if n==target else b) for n,b in original])
    invalid=output/'invalid.zip'; invalid.write_bytes(b'NC07 intentionally invalid ZIP\n')
    record('NC07','invalid-zip',check_failure(lambda:oracle.verify_archive(invalid,expected),(oracle.OracleError,'INVALID_ZIP'),'invalid-zip'),invalid)
    # Malformed evidence and checksum mismatch are distinct fail-closed checks.
    ev=output/'evidence'; ev.mkdir()
    f=ev/'recent-fixture.json'; checksum=ev/'recent-oracle-fixture.sha256'
    f.write_bytes((lab/'recent-fixture.json').read_bytes()); checksum.write_text('0'*64+'\n')
    record('NC07','evidence-digest-mismatch',check_failure(lambda:oracle.read_evidence(ev,'authentic'),(oracle.OracleError,'INVALID_EVIDENCE'),'digest-mismatch'),f)
    bad=copy.deepcopy(json.loads(f.read_text())); bad['oracle']['main']=[]
    f.write_text(json.dumps(bad)); checksum.write_text(nc.sha(f.read_bytes())+'\n')
    record('NC07','insufficient-evidence',check_failure(lambda:oracle.read_evidence(ev,'authentic'),(oracle.OracleError,'INVALID_EVIDENCE missing 501'),'insufficient-evidence'),f)
    absent=output/'not-executed.zip'
    record('NC10','missing-subject',check_failure(lambda:oracle.verify_archive(absent,expected),(oracle.OracleError,'MISSING_ARCHIVE'),'missing-subject'),absent)
    record('NC10','no-labels',check_failure(lambda:oracle.run(lab,[],'authentic'),(oracle.OracleError,'INVALID_EVIDENCE no valid required labels'),'no-labels'),absent)
    # NC09 is established by both separate executions and explicit optimization mode.
    wanted={'NC01','NC03','NC04','NC05','NC06','NC07','NC10'}
    nc.require({r['control'] for r in results}==wanted and len(results)==10,'MANDATORY_NEGATIVES_MISSING')
    nc.write_json(output/'results.json',{'evidence_class':'ACTUAL_CI_DERIVED_COMPONENT','head':head,'tree':tree,
      'run':os.environ['GITHUB_RUN_ID'],'attempt':os.environ['GITHUB_RUN_ATTEMPT'],'optimization':mode,
      'source_archive_sha256':verified['archive_sha256'],'source_receipt_sha256':receipt['receipt_sha256'],
      'expected_fixture_sha256':nc.sha((lab/'recent-fixture.json').read_bytes()),'results':results,
      'limitations':'Derived ZIP copies are not fresh browser-received ZIPs. NC03 simulates an omitted Entry output, not an actual production selection mutation.'})
    print('PASS_NC_DERIVED '+mode)

if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('NC_DERIVED_FAILED: '+(str(exc) if isinstance(exc,nc.ControlError) else type(exc).__name__),file=sys.stderr); sys.exit(1)
