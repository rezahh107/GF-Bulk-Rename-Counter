#!/usr/bin/env python3
"""Stage only inspected synthetic NC evidence, not arbitrary lab files/logs.
Unknown or unsafe raw evidence stays in the disposable lab; record safe hashes.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

LAB=Path('/tmp/brc-lab/nc02')
OUT=Path('/tmp/brc-lab/nc02-public')
HEX=re.compile(r'[a-f0-9]{64}\Z')
HEX40=re.compile(r'[a-f0-9]{40}\Z')
NAME=re.compile(r'[a-zA-Z0-9_-]+\.txt\Z')
SOURCE=re.compile(rb'Recent N synthetic source (recent-(?:[1-9]|[1-9][0-9]|[1-4][0-9]{2}|50[01])|extra)\n\Z')
REASON=re.compile(r'^[A-Z][A-Z0-9_]{2,100}')

def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok,reason):
    if not ok: raise RuntimeError(reason)
def digest(p):
    require(p.is_file() and not p.is_symlink() and p.resolve()==p,'UNSAFE_EVIDENCE_FILE')
    require(p.stat().st_size<=5_000_000,'EVIDENCE_SIZE_LIMIT')
    b=p.read_bytes(); return {'sha256':sha(b),'bytes':len(b)}
def reason(v):
    m=REASON.match(v) if isinstance(v,str) else None
    return m.group() if m and (m.group() in {'OCCURRENCE_MISMATCH','INVALID_EVIDENCE','INVALID_ZIP','MISSING_ARCHIVE','INVALID_BROWSER_RECEIPT','MISSING_BROWSER_RECEIPT','NO_SUBJECT','COMMAND_FAILED'} or m.group().startswith(('NC02_','NC08_','INVALID_','UNSAFE_','NON_SYNTHETIC_','MISSING_','INCOMPLETE_','EVIDENCE_','FIXTURE_','UNEXPECTED_'))) else 'UNCLASSIFIED_FAILURE'
def safe_fields(record,keys):
    result={}
    for k in keys:
        if k not in record: continue
        v=record[k]
        if k in ('head','tree'):
            require(isinstance(v,str) and HEX40.fullmatch(v),'INVALID_GIT_ID')
        elif k.endswith('sha256') or k.endswith('_sha'):
            require(isinstance(v,str) and HEX.fullmatch(v),'INVALID_DIGEST')
        elif k in ('run','attempt','run_id','attempt_id'):
            require(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v),'INVALID_RUN_ID')
        elif k in ('status','evidence_class','kind','control','optimization','producer','phase','case_id','label'):
            require(isinstance(v,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,90}',v),'INVALID_ENUM')
        elif k in ('archive_name','download_file_name','member_name','name'):
            require(isinstance(v,str) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,180}',v) and '..' not in v,'INVALID_NAME')
        elif k in ('source_restored','bad_phase_complete'):
            require(type(v) is bool,'INVALID_BOOLEAN')
        else:
            require(type(v) is int and 0<=v<=5_000_000,'INVALID_NUMERIC_FIELD')
        result[k]=v
    return result

def safe_zip(p):
    info=digest(p)
    raw=p.read_bytes()
    # Do not publish ZIPs with arbitrary comments, prefix or trailer bytes.
    require(raw.startswith(b'PK\x03\x04') and raw[-22:-18]==b'PK\x05\x06' and raw[-2:]==b'\0\0','UNSAFE_ZIP_ENVELOPE')
    with zipfile.ZipFile(p) as z:
        items=z.infolist()
        require(0<len(items)<=3000 and z.comment==b'' and items[0].header_offset==0,'UNSAFE_ZIP_STRUCTURE')
        require(z.testzip() is None,'INVALID_ZIP_CRC')
        for i in items:
            require(NAME.fullmatch(i.filename) and not i.is_dir() and not i.flag_bits&1 and not i.comment and not i.extra and i.file_size<=100,'UNSAFE_ZIP_MEMBER')
            require(SOURCE.fullmatch(z.read(i)),'NON_SYNTHETIC_ZIP_MEMBER_BYTES')
    return info

# Required evidence is a contract, not a count of successful copies.
NC_REQUIRED = {
    'nc02-result.json', 'nc02-bad-receipt.json', 'recent-download-50.json',
    'nc08-result.json', 'derived-normal.json', 'derived-optimized.json',
    'nc02-bad.zip', 'recent-50.zip', 'plans.jsonl', 'recent-fixture.json',
    'recent-oracle-fixture.sha256', 'nc02-bad-oracle.json', 'recent-oracle-50.json',
}
LABELS = ('50', '100', '200', '500', 'exact500', 'after-ack')

def bound(r, identity):
    require(r.get('head') == identity['head'] and
            r.get('run', r.get('run_id')) == identity['run'] and
            r.get('attempt', r.get('attempt_id')) == identity['attempt'], 'EVIDENCE_BINDING_MISMATCH')
    if 'tree' in r:
        require(r['tree'] == identity['tree'], 'EVIDENCE_TREE_MISMATCH')

def complete_registry(registry, required):
    present = {r['file'] for r in registry['files']}
    registry['missing'] = sorted(set(required) - present)
    registry['status'] = 'COMPLETE' if not registry['missing'] and not registry['not_published'] else 'INCOMPLETE'
    return registry['status'] == 'COMPLETE'

def oracle_report(r, identity):
    bound(r, identity)
    d = safe_fields(r, ['head','run_id','attempt_id','label','status','evidence_class','archive_sha256','receipt_sha256','observed_members','expected_occurrences','expected_entries_with_files'])
    require(d.get('status') in ('PASS','FAIL') and d.get('label') in LABELS, 'INVALID_ORACLE_RESULT')
    if 'expected_entry_ids' in r:
        ids = r['expected_entry_ids']
        require(isinstance(ids,list) and 0<len(ids)<=501 and all(type(i) is int and i>0 for i in ids), 'INVALID_EXPECTED_IDS')
        d['expected_entry_ids'] = ids
    if d['status'] == 'FAIL':
        d['reason_code'] = reason(r.get('reason'))
    else:
        require(d.get('evidence_class')=='AUTHENTIC_CHROMIUM' and all(k in d for k in ('archive_sha256','receipt_sha256','observed_members','expected_occurrences','expected_entry_ids')), 'INCOMPLETE_ORACLE_RESULT')
    return d

def receipt_report(r, identity):
    bound(r, identity)
    d = safe_fields(r,['evidence_class','producer','case_id','control','phase','head','run_id','attempt_id','download_file_name','archive_name','archive_sha256','archive_bytes','preview_http_status','preview_entries','preview_files'])
    require(d.get('evidence_class')=='AUTHENTIC_CHROMIUM' and d.get('producer')=='playwright-download-event' and d.get('case_id') in LABELS and all(k in d for k in ('archive_name','download_file_name','archive_sha256','archive_bytes')), 'INCOMPLETE_BROWSER_RECEIPT')
    require(d['archive_name']=='recent-'+d['case_id']+'.zip' and re.fullmatch(r'gfbrc-recent-(50|100|200|500)-[1-9][0-9]*-[1-9][0-9]*-entries-[1-9][0-9]*-files\.zip',d['download_file_name']),'INVALID_RECEIPT_NAMES')
    for k in ('chromium_version','playwright_version'):
        if k in r:
            require(isinstance(r[k],str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,4}',r[k]), 'INVALID_BROWSER_VERSION')
            d[k]=r[k]
    return d

def main():
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')=='rezahh107/GF-Bulk-Rename-Counter','CI_CONTEXT_REQUIRED')
    require(not OUT.exists(),'STAGE_ALREADY_EXISTS'); OUT.mkdir(mode=0o700)
    identity={'head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(), 'tree':subprocess.check_output(['git','rev-parse','HEAD^{tree}'],text=True).strip(), 'run':os.environ['GITHUB_RUN_ID'], 'attempt':os.environ['GITHUB_RUN_ATTEMPT']}
    safe_fields(identity,['head','tree','run','attempt'])
    registry={'evidence_class':'BOUND_SAFE_PROJECTION','identity':identity,'files':[], 'not_published':[]}
    def project(path,name,fn):
        if not path.exists(): return
        meta=None
        try:
            meta=digest(path)
            raw=json.loads(path.read_text())
            bound(raw,identity)
            data=fn(raw)
            q=OUT/name; q.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
            registry['files'].append({'file':name,'original':meta,'projected':digest(q)})
        except Exception as exc:
            registry['not_published'].append({'file':name,'original':meta,'reason':reason(str(exc))})
    def nc02(r):
        d=safe_fields(r,['control','head','tree','run','attempt','status','evidence_class','form','source_before_sha256','source_mutated_sha256','restored_sha256','expected_sha256','source_restored','full_count','bad_count','plan_observations','bad_phase_complete','target_package_sha256','installed_file_count'])
        if 'db_version' in r:
            require(isinstance(r['db_version'],str) and re.fullmatch(r'11\.4\.8(?:[-+.a-zA-Z0-9]{0,80})',r['db_version']),'INVALID_DB_VERSION')
            d['db_version']=r['db_version']
        if 'target' in r:d['target']=safe_fields(r['target'],['entry_id','field_id','slot','form_id','member_name','size','sha256'])
        for phase in ['normal','optimized']:
            if phase in r:d[phase]={'exit':r[phase]['exit'],'reason_code':reason(r[phase]['reason'])}
        if 'missing' in r:
            n,size,h=r['missing']; d['missing']=safe_fields({'name':n,'size':size,'sha256':h},['name','size','sha256'])
        if 'failure_stage' in r:d['failure_code']=reason(r['failure_stage'])
        for k in ['state_before','state_after']:
            if k in r:d[k]={'gf':safe_fields(r[k]['gf'],['entry_count','entry_sha256','oracle_sha256']), 'new_state':safe_fields(r[k],['new_state_sha'])}
        if 'bad_archive' in r:d['bad_archive']=safe_fields(r['bad_archive'],['sha256','bytes'])
        if 'bad_receipt' in r:d['bad_receipt']=safe_fields(r['bad_receipt'],['receipt_sha256'])
        if 'healthy' in r:d['healthy']=safe_fields(r['healthy'],['status','head','run_id','attempt_id','label','archive_sha256','receipt_sha256','observed_members','expected_occurrences'])
        return d
    project(LAB/'reports/nc02-result.json','nc02-result.json',nc02)
    for name in ['nc02-bad-receipt','recent-download-50']:
        project(LAB/'reports'/f'{name}.json',f'{name}.json',lambda r:receipt_report(r,identity))
    for name in ['nc02-bad-oracle','recent-oracle-50']:
        project(LAB/'reports'/f'{name}.json',f'{name}.json',lambda r:oracle_report(r,identity))
    project(LAB/'reports/nc08-result.json','nc08-result.json',lambda r:safe_fields(r,['control','head','run','attempt','evidence_class','status','baseline_status','injected_status','kind','expected_status']))
    for mode in ['normal','optimized']:
        def derived(r):
            d=safe_fields(r,['evidence_class','head','tree','run','attempt','optimization','source_archive_sha256','source_receipt_sha256','expected_fixture_sha256'])
            d['results']=[]
            for row in r['results']:
                v=safe_fields(row,['control','status','subject_sha256','subject_bytes']) if row['subject_sha256'] is not None else safe_fields(row,['control','status'])
                require(row.get('case') in ('omitted-occurrence','omitted-entry','lost-repeated-source','correct-count-wrong-name','same-size-byte-change','invalid-zip','evidence-digest-mismatch','insufficient-evidence','missing-subject','no-labels'),'INVALID_DERIVED_CASE')
                v['case']=row['case'];v['reason_code']=reason(row['reason']);d['results'].append(v)
            require(len(d['results'])==10 and len({row['case'] for row in d['results']})==10,'INCOMPLETE_DERIVED_RESULTS')
            return d
        project(LAB/f'derived-{mode}/results.json',f'derived-{mode}.json',derived)
    # Raw browser subjects are eligible only after verifying synthetic member bytes.
    for name in ['nc02-bad.zip','recent-50.zip']:
        p=LAB/name
        if not p.exists():continue
        try:
            meta=safe_zip(p); q=OUT/name; shutil.copyfile(p,q)
            require(digest(q)==meta,'COPY_MISMATCH');registry['files'].append({'file':name,'original':meta,'projected':meta})
        except Exception as exc: registry['not_published'].append({'file':name,'original':digest(p),'reason':reason(str(exc))})
    # Plan projection retains exact entry IDs and complete before/after member identities.
    plan_path=LAB/'plans.jsonl'
    if plan_path.exists():
        meta=digest(plan_path)
        try:
            rows=[]
            for line in plan_path.read_text().splitlines():
                r=json.loads(line)
                require(set(r)=={'ids','before','after'},'UNEXPECTED_PLAN_SCHEMA')
                require(isinstance(r['ids'],list) and len(r['ids'])==50 and all(type(i) is int and i>0 for i in r['ids']),'INVALID_PLAN_IDS')
                for key in ['before','after']:
                    require(isinstance(r[key],list) and 0<len(r[key])<=3000,'INVALID_PLAN_COUNT')
                    for item in r[key]:
                        require(set(item)=={'entry_id','field_id','name','size','sha256'},'UNEXPECTED_PLAN_ITEM_SCHEMA')
                        safe_fields(item,['entry_id','field_id','name','size','sha256'])
                        require(NAME.fullmatch(item['name']),'INVALID_PLAN_NAME')
                rows.append(r)
            require(3<=len(rows)<=20,'INVALID_PLAN_OBSERVATIONS')
            q=OUT/'plans.jsonl';shutil.copyfile(plan_path,q);registry['files'].append({'file':q.name,'original':meta,'projected':digest(q)})
        except Exception as exc:registry['not_published'].append({'file':'plans.jsonl','original':meta,'reason':reason(str(exc))})
    def stage_fixture(lab,out,prefix):
        fixture=lab/'recent-fixture.json'
        if fixture.exists():
            meta=digest(fixture)
            try:
                d=json.loads(fixture.read_text());o=d['oracle'];root='/tmp/brc-wordpress/wp-content/uploads/gfbrc-recent-fixture'
                require(set(d)=={'form','small','empty','zero','trashed','trashed_entry','entries','small_source','race_source','missing_source','oracle'},'UNEXPECTED_FIXTURE_SCHEMA')
                require(all(type(d[k]) is int and d[k]>0 for k in ['form','small','empty','zero','trashed','trashed_entry']),'INVALID_FIXTURE_IDS')
                require(len(d['entries'])==501 and all(set(x)=={'id'} and type(x['id']) is int and x['id']>0 for x in d['entries']),'INVALID_ENTRY_LIST')
                def source(path,url,size,h):
                    require(isinstance(path,str) and path.startswith(root+'/') and NAME.fullmatch(Path(path).name) and str(Path(path).parent)==root,'INVALID_SOURCE_PATH')
                    require(url=='http://127.0.0.1:8080/wp-content/uploads/gfbrc-recent-fixture/'+Path(path).name,'INVALID_SOURCE_URL')
                    p=Path(path); require(p.resolve()==p and p.is_file() and not p.is_symlink(),'INVALID_SOURCE_FILE')
                    b=p.read_bytes(); require(SOURCE.fullmatch(b) and len(b)==size and sha(b)==h,'NON_SYNTHETIC_SOURCE')
                for k in ['small_source','race_source','missing_source']:
                    v=d[k];require(set(v)=={'path','url','sha','bytes'},'INVALID_SOURCE_SCHEMA');source(v['path'],v['url'],v['bytes'],v['sha'])
                require(set(o)=={'schema','evidence_class','repo','baseline','main_form_id','small_form_id','source_root','head','case_id','run_id','attempt_id','lab_id','wordpress_version','php_version','bulk_version','dependency_identity_report','main','small'},'UNEXPECTED_ORACLE_SCHEMA')
                require(o['schema']==2 and o['evidence_class']=='AUTHENTIC_GF' and o['repo']=='rezahh107/GF-Bulk-Rename-Counter' and o['baseline']=='dd4e91abb3388a96fb5fc5d0bbe63d2d80cafc1f' and o['source_root']==root and o['case_id']=='recent-501-gf-original-before-mutation' and o['lab_id']=='native-wordpress-gf-browser-recent-501' and o['wordpress_version']=='6.8.3' and o['php_version']=='8.2.35' and o['bulk_version']=='4.2.0' and o['dependency_identity_report']=='reports/package-identities.txt','INVALID_ORACLE_METADATA')
                safe_fields(o,['head','run_id','attempt_id','main_form_id','small_form_id']);bound(o,identity)
                require(o['main_form_id']==d['form'] and o['small_form_id']==d['small'],'FORM_MISMATCH')
                for key,count in [('main',501),('small',6)]:
                    require(len(o[key])==count,'INVALID_FIXTURE_COUNT')
                    for row in o[key]:
                        require(set(row)=={'form_id','id','occurrences'},'UNEXPECTED_ENTRY_SCHEMA');safe_fields(row,['form_id','id'])
                        for v in row['occurrences']:
                            require(set(v)=={'form_id','entry_id','field_id','slot','url','source_path','size','sha256','candidate'},'UNEXPECTED_OCCURRENCE_SCHEMA')
                            safe_fields(v,['form_id','entry_id','field_id','slot','size','sha256']);require(NAME.fullmatch(v['candidate']),'INVALID_CANDIDATE_NAME')
                            source(v['source_path'],v['url'],v['size'],v['sha256'])
                checksum=lab/'recent-oracle-fixture.sha256';require(checksum.read_text().strip()==meta['sha256'],'FIXTURE_CHECKSUM_MISMATCH')
                for p in [fixture,checksum]:
                    q=out/p.name;shutil.copyfile(p,q);registry['files'].append({'file':prefix+q.name,'original':digest(p),'projected':digest(q)})
            except Exception as exc:registry['not_published'].append({'file':prefix+'recent-fixture.json','original':meta,'reason':reason(str(exc))})
    stage_fixture(LAB,OUT,'')
    mainlab=LAB.parent
    mainout=OUT/'main'; mainout.mkdir()
    stage_fixture(mainlab,mainout,'main/')
    required=set(NC_REQUIRED)|{'main/recent-fixture.json','main/recent-oracle-fixture.sha256'}
    for label in LABELS:
        for stem,fn in [('recent-download-',receipt_report),('recent-oracle-',oracle_report)]:
            name=stem+label+'.json'; required.add('main/'+name)
            project(mainlab/'reports'/name,'main/'+name,lambda r,fn=fn:fn(r,identity))
        name='recent-'+label+'.zip'; required.add('main/'+name); p=mainlab/name
        if p.exists():
            try:
                meta=safe_zip(p); q=mainout/name; shutil.copyfile(p,q)
                require(digest(q)==meta,'COPY_MISMATCH'); registry['files'].append({'file':'main/'+name,'original':meta,'projected':meta})
            except Exception as exc:registry['not_published'].append({'file':'main/'+name,'reason':reason(str(exc))})
    # Preserve the exact synthetic source bytes used by both fixtures, no arbitrary uploads.
    root=Path('/tmp/brc-wordpress/wp-content/uploads/gfbrc-recent-fixture'); sources=OUT/'sources';sources.mkdir()
    for stem in ['recent-'+str(i) for i in range(1,502)]+['extra']:
        name=stem+'.txt'; p=root/name; required.add('sources/'+name)
        if p.exists():
            try:
                meta=digest(p);require(p.read_bytes()==('Recent N synthetic source '+stem+'\n').encode(),'NON_SYNTHETIC_SOURCE')
                q=sources/name;shutil.copyfile(p,q);require(digest(q)==meta,'COPY_MISMATCH')
                registry['files'].append({'file':'sources/'+name,'original':meta,'projected':meta})
            except Exception as exc:registry['not_published'].append({'file':'sources/'+name,'reason':reason(str(exc))})
    # These pre-existing diagnostics have free-form fields or screenshots. Record bounded identities,
    # never upload their unreviewed content; do not declare their material evidence complete.
    legacy=['reports/native-script-fidelity.json','reports/qf-runtime-results.json','reports/qf-meta-lock-results.json','reports/qf-status-ack-cutoff.json','reports/package-identities.txt','reports/recent-browser.txt','reports/recent-zero-browser.txt','recent-zero-cache.jsonl','reports/recent-zip.txt','reports/recent-oracle-local-tests.txt','reports/recent-oracle-binding-local-tests.txt','binding-tests/a02-binding-results.json','reports/recent-rejection-local-tests.txt','reports/recent-producer-isolated-test.txt','local-oracle-tests/local-results.json']
    rejection_labels=('same-session replay','forged count','different valid count','forged token','bad nonce','checked-row conflict','filter conflict','ALL conflict','reverse mode conflict','out of range','GET download','unauthenticated ZIP','unauthenticated preview','signed-in without Entry permission','viewer uses another session preview','denied uses another session preview','other form with its own nonce','expired preview','changed status','short-selection','meta-read','memory','same-size source changed before ZIP','same-size source changed after ZIP','missing source','committed file-free members')
    legacy += ['reports/recent-rejection-'+re.sub(r'[^a-zA-Z0-9_-]+','_',label)+'.json' for label in rejection_labels]
    for name in legacy:
        p=mainlab/name
        if p.exists():
            try: meta=digest(p)
            except Exception: meta=None
            registry['not_published'].append({'file':'legacy/'+name,'original':meta,'reason':'LEGACY_SCHEMA_REVIEW_REQUIRED'})
        else: registry['not_published'].append({'file':'legacy/'+name,'reason':'MISSING_LEGACY_EVIDENCE'})
    complete_registry(registry,required)
    (OUT/'registry.json').write_text(json.dumps(registry,indent=2,sort_keys=True)+'\n')
    # Refuse a full success claim if necessary NC02 raw/provenance evidence was not staged.
    # This gate deliberately blocks final qualification until the remaining raw GF/Plan schemas are reviewed.
    if registry['status'] != 'COMPLETE':
        raise RuntimeError('NC_EVIDENCE_PARTIAL: unsafe/unreviewed raw inputs withheld')
    print('NC_EVIDENCE_STAGED')

if __name__=='__main__': main()
