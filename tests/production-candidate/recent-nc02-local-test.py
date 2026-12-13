"""Component controls only; no WordPress, GF, real CI, or browser claims."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
import zipfile
import subprocess
import os
from unittest.mock import patch
from textwrap import dedent

spec = importlib.util.spec_from_file_location('nc02', Path(__file__).with_name('recent-nc02.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
stage_spec=importlib.util.spec_from_file_location('stage',Path(__file__).with_name('recent-nc-stage.py'))
stage=importlib.util.module_from_spec(stage_spec);stage_spec.loader.exec_module(stage)

def oracle_case_rows():
    rows=[]
    for case in sorted(stage.ORACLE_CASES):
        row={'id':case,'check':'PASS'}
        if case=='NC04_same_name_positive':
            row['observed']={'observed_members':2,'expected_entries_with_files':2,'expected_occurrences':2,'observable_identity_limit':True,'archive_sha256':'a'*64}
        elif case=='NC04_same_name_loss':
            row['observed']=f"OCCURRENCE_MISMATCH missing={{}} extra={ {('same.txt',1,m.sha(b'z')):1} }"
        else:
            expected='PASS' if case in ('POSITIVE_ALL','POSITIVE_ALL_O') else 'REJECT'
            row.update(expected=expected,observed=expected,exit=0 if expected=='PASS' else 1)
        rows.append(row)
    return rows

class Controls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.a = dict(entry_id=9, field_id=1, member_name='a.txt',size=1,sha256=m.sha(b'a'))
        self.b = dict(entry_id=8, field_id=2, member_name='b.txt',size=1,sha256=m.sha(b'b'))
        self.exp = [self.a,self.b]
        def asplan(r): return {**{k:v for k,v in r.items() if k!='member_name'},'field_id':str(r['field_id']),'name':r['member_name']}
        self.good = [asplan(r) for r in self.exp]
        self.bad = self.good[:1]
        self.ids = [9,8]
        self.archive = self.dir/'bad.zip'
        self.plan = {'ids':self.ids,'before':self.good,'after':self.bad}
        self.write([('a.txt',b'a')])
    def write(self,members):
        with zipfile.ZipFile(self.archive,'w') as z:
            for name,data in members: z.writestr(name,data)
    def test_browser_failure_projection_is_bounded_and_not_raw(self):
        raw = (
            'Error: private example response body\n'
            '    at open (/home/runner/work/repo/repo/tests/production-candidate/new-browser.cjs:144:28)\n'
            '    at /home/runner/work/repo/repo/tests/production-candidate/browser.cjs:395:5\n'
            '    at /home/runner/work/repo/repo/tests/production-candidate/browser.cjs:395:5\n'
            '    at /tmp/private.cjs:42:1\n'
            '    at /tmp/tests/production-candidate/browser.cjs:0:1\n'
            '    at /tmp/tests/production-candidate/browser.cjs:22:3 arbitrary raw data\n'
        )
        self.assertEqual(stage.browser_failure_locations(raw), [
            {'test':'tests/production-candidate/new-browser.cjs','line':144,'column':28},
            {'test':'tests/production-candidate/browser.cjs','line':395,'column':5},
        ])
        many = '\n'.join(f'    at /tmp/tests/production-candidate/browser.cjs:{i}:1' for i in range(1,30))
        self.assertEqual(len(stage.browser_failure_locations(many)),12)
        self.assertEqual(stage.browser_failure_locations('Error: no safe frame'),[])

    def test_positive_discriminator(self):
        result = m.reconcile([self.plan]*3,self.ids,self.exp,self.b,self.archive)
        self.assertEqual((result['full_count'],result['bad_count'],result['missing'][0]),(2,1,'b.txt'))
    def test_incomplete_plan_observation(self):
        with self.assertRaisesRegex(m.ControlError,'MISSING_PREVIEW'): m.reconcile([self.plan],self.ids,self.exp,self.b,self.archive)
    def test_wrong_entry_window(self):
        with self.assertRaisesRegex(m.ControlError,'WRONG_ENTRY_WINDOW'): m.reconcile([{**self.plan,'ids':[9,7]}]*3,self.ids,self.exp,self.b,self.archive)
    def test_wrong_plan_removal(self):
        with self.assertRaisesRegex(m.ControlError,'NOT_EXACT_TARGET'): m.reconcile([{**self.plan,'after':self.good[1:]}]*3,self.ids,self.exp,self.b,self.archive)
    def test_unmutated_plan_already_incomplete(self):
        with self.assertRaisesRegex(m.ControlError,'UNMUTATED_PLAN_NOT_COMPLETE'): m.reconcile([{**self.plan,'before':self.bad}]*3,self.ids,self.exp,self.b,self.archive)
    def test_wrong_identity_same_archive(self):
        wrong=[{**self.good[0],'entry_id':77},self.good[1]]
        with self.assertRaisesRegex(m.ControlError,'IDENTITY_MISMATCH'): m.reconcile([{**self.plan,'before':wrong}]*3,self.ids,self.exp,self.b,self.archive)
    def test_complete_zip_must_not_pass_negative_control(self):
        self.write([('a.txt',b'a'),('b.txt',b'b')])
        with self.assertRaisesRegex(m.ControlError,'ZIP_DOES_NOT_MATCH'): m.reconcile([self.plan]*3,self.ids,self.exp,self.b,self.archive)
    def test_wrong_bytes(self):
        self.write([('a.txt',b'c')])
        with self.assertRaisesRegex(m.ControlError,'ZIP_DOES_NOT_MATCH'): m.reconcile([self.plan]*3,self.ids,self.exp,self.b,self.archive)
    def test_malformed_zip(self):
        self.archive.write_bytes(b'invalid')
        with self.assertRaises(zipfile.BadZipFile): m.reconcile([self.plan]*3,self.ids,self.exp,self.b,self.archive)
    def test_safe_synthetic_zip_stage(self):
        self.write([('a.txt',b'Recent N synthetic source recent-1\n')])
        self.assertEqual(stage.safe_zip(self.archive)['sha256'],m.sha(self.archive.read_bytes()))
    def test_stage_rejects_nonsynthetic_bytes(self):
        self.write([('a.txt',b'not synthetic')])
        with self.assertRaisesRegex(RuntimeError,'NON_SYNTHETIC'): stage.safe_zip(self.archive)
    def test_stage_rejects_uninspected_trailer(self):
        self.write([('a.txt',b'Recent N synthetic source recent-1\n')])
        with self.archive.open('ab') as f:f.write(b'trailer')
        with self.assertRaisesRegex(RuntimeError,'UNSAFE_ZIP_ENVELOPE'): stage.safe_zip(self.archive)
    def test_atomic_restoration(self):
        p=self.dir/'source.php'; p.write_bytes(b'original'); p.chmod(0o640)
        m.atomic_write(p,b'mutation'); self.assertEqual(p.read_bytes(),b'mutation')
        m.atomic_write(p,b'original'); self.assertEqual(p.read_bytes(),b'original'); self.assertEqual(p.stat().st_mode&0o777,0o640)
    def test_atomic_write_failure_cleanup(self):
        for target in ('os.fsync','os.replace'):
            with self.subTest(target=target):
                p=self.dir/'source.php';p.write_bytes(b'original');p.chmod(0o640)
                with patch(target,side_effect=OSError('synthetic write failure')):
                    with self.assertRaises(OSError):m.atomic_write(p,b'candidate')
                self.assertEqual(p.read_bytes(),b'original')
                self.assertEqual(p.stat().st_mode&0o777,0o640)
                self.assertEqual(list(self.dir.glob('.nc02-*')),[])
    def test_recent_setup_cleanup(self):
        workflow=Path(__file__).resolve().parents[2]/'.github/workflows/native-zip-integration.yml'
        lines=workflow.read_text().splitlines()
        start=lines.index('          mu="$BRC_WP_PATH/wp-content/mu-plugins/gfbrc-recent-lab.php"')
        end=next(i for i in range(start,len(lines)) if lines[i].startswith('          BRC_CHROME="$chrome" node tests/production-candidate/recent-browser.cjs'))
        script='set -euo pipefail\n'+dedent('\n'.join(lines[start:end]))+'\n'
        for second,existing in ((True,False),(False,False),(True,True)):
            with self.subTest(second=second,existing=existing), tempfile.TemporaryDirectory(dir=self.dir) as d:
                root=Path(d);wp=root/'wp';fixture=root/'tests/production-candidate';fixture.mkdir(parents=True)
                (fixture/'recent-mu.php').write_text('synthetic first')
                if second:(fixture/'recent-host-observer.php').write_text('synthetic second')
                mu=wp/'wp-content/mu-plugins/gfbrc-recent-lab.php';observer=mu.with_name('gfbrc-host-observer.php')
                if existing:
                    mu.parent.mkdir(parents=True);observer.write_text('preexisting')
                result=subprocess.run(['bash','-c',script],cwd=root,env={**os.environ,'BRC_WP_PATH':str(wp)},capture_output=True,text=True)
                self.assertEqual(result.returncode==0,second and not existing)
                self.assertFalse(mu.exists())
                self.assertEqual(observer.read_text() if observer.exists() else None,'preexisting' if existing else None)
    def test_case_results_semantics(self):
        rows=oracle_case_rows()
        self.assertEqual(len(stage.case_results(rows,stage.ORACLE_CASES,'id','check')),18)
        for case,updates,remove in (
            ('POSITIVE_ALL',{'expected':'REJECT','observed':'REJECT','exit':1},()),
            ('NC01_missing_occurrence',{'expected':'PASS','observed':'PASS','exit':0},()),
            ('POSITIVE_ALL',{},('exit','expected','observed')),
            ('NC04_same_name_positive',{'observed':{'observed_members':1}},()),
            ('NC04_same_name_loss',{'observed':'INVALID_ZIP'},()),
            ('NC04_same_name_loss',{'observed':'OCCURRENCE_MISMATCH missing={} extra={}'},()),
            ('NC04_same_name_positive',{},('observed',))):
            with self.subTest(case=case,updates=updates,remove=remove):
                rows=oracle_case_rows();row=next(r for r in rows if r['id']==case);row.update(updates)
                for k in remove:row.pop(k)
                with self.assertRaisesRegex(RuntimeError,'COMPONENT_(DIRECT_COMPARATOR|RESULT)_MISMATCH'):
                    stage.case_results(rows,stage.ORACLE_CASES,'id','check')
    def test_mutation_source_guard(self):
        with self.assertRaisesRegex(m.ControlError,'BLOB_MISMATCH'): m.mutation(b'wrong',1,self.b,Path('/tmp/brc-lab/nc02/armed'),Path('/tmp/brc-lab/nc02/plans.jsonl'))
    def test_TC_P01_valid_producer_representation(self):
        for raw,expected in [('1',1),('2',2)]:
            self.assertEqual(m.producer_field_id(raw),expected)
            self.assertEqual(m.oracle_field_id(expected),expected)
        result=m.reconcile([self.plan]*3,self.ids,self.exp,self.b,self.archive)
        self.assertEqual((result['full_count'],result['bad_count']),(2,1))
        self.assertEqual(self.good[0]['field_id'],'1')
    def test_TC_N01_wrong_field(self):
        for key,idx in [('before',0),('after',0)]:
            wrong=[dict(x) for x in self.plan[key]];wrong[idx]['field_id']='2'
            with self.assertRaisesRegex(m.ControlError,'IDENTITY_MISMATCH'):
                m.reconcile([{**self.plan,key:wrong}]*3,self.ids,self.exp,self.b,self.archive)
    def test_TC_N02_invalid_ambiguous_field(self):
        for raw in [1,2,True,False,None,0,1.0,[],{},'', '0','3','01','02','+1','-1','1.0','1e0',' 1','1 ','1\n','۱','١','1\x00','9999999999999999999999999999']:
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(m.ControlError,'INVALID_PLAN_FIELD_ID'):m.producer_field_id(raw)
                wrong=[{**self.good[0],'field_id':raw},self.good[1]]
                with self.assertRaisesRegex(m.ControlError,'INVALID_PLAN_FIELD_ID'):
                    m.reconcile([{**self.plan,'before':wrong}]*3,self.ids,self.exp,self.b,self.archive)
        for raw in ['1','2',True,False,0,3,1.0,None]:
            with self.assertRaisesRegex(m.ControlError,'INVALID_ORACLE_FIELD_ID'):m.oracle_field_id(raw)
    def execute_instrumentation(self, rows):
        # Exercise the actual generated PHP block. Only two fixed lab filenames
        # are relocated to this test's temporary directory. No installed WP code.
        original=b'<?php\nfunction manifest($form,$n,$ids,$plan) {\n'+m.SEAM+b'\n}\n'
        old=m.SOURCE_BLOB; m.SOURCE_BLOB=m.blob(original)
        try:
            changed=m.mutation(original,1,self.b,Path('/tmp/brc-lab/nc02/armed'),Path('/tmp/brc-lab/nc02/plans.jsonl'))
        finally:m.SOURCE_BLOB=old
        marker=self.dir/'armed'; marker.touch(); planfile=self.dir/'plans.jsonl';planfile.unlink(missing_ok=True)
        changed=changed.replace(b'/tmp/brc-lab/nc02/armed',str(marker).encode()).replace(b'/tmp/brc-lab/nc02/plans.jsonl',str(planfile).encode())
        driver=b"""function get_bloginfo($k) { return 'Synthetic BRC Lab'; }
function home_url() { return 'http://127.0.0.1:8080'; }
function wp_json_encode($v) { return json_encode($v); }
try { $plan = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
    echo json_encode(manifest(1, 50, [9,8], $plan));
} catch (RuntimeException $e) { fwrite(STDERR, $e->getMessage()); exit(7); }
"""
        p=self.dir/'test.php';p.write_bytes(changed+driver)
        lint=subprocess.run(['php','-l',str(p)],capture_output=True,text=True)
        self.assertEqual(lint.returncode,0,lint.stderr)
        result=subprocess.run(['php',str(p)],input=json.dumps(rows),capture_output=True,text=True)
        return result,planfile
    def test_TC_P02_generated_php_selects_exact_target(self):
        result,planfile=self.execute_instrumentation(self.good)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout),[self.ids,self.bad])
        self.assertEqual(json.loads(planfile.read_text()),self.plan)
    def test_TC_N03_generated_php_zero_hit(self):
        result,planfile=self.execute_instrumentation(self.bad)
        self.assertEqual(result.returncode,7);self.assertEqual(result.stderr,'NC02 target mismatch');self.assertFalse(planfile.exists())
    def test_TC_N04_generated_php_wrong_hit(self):
        for key,value in [('field_id','1'),('entry_id',7),('name','c.txt'),('size',2),('sha256','f'*64)]:
            with self.subTest(key=key):
                result,planfile=self.execute_instrumentation([self.good[0],{**self.good[1],key:value}])
                self.assertEqual(result.returncode,7);self.assertEqual(result.stderr,'NC02 target mismatch');self.assertFalse(planfile.exists())
    def test_TC_N05_generated_php_multiple_hit(self):
        result,planfile=self.execute_instrumentation(self.good+[self.good[1]])
        self.assertEqual(result.returncode,7);self.assertEqual(result.stderr,'NC02 target mismatch');self.assertFalse(planfile.exists())
    def test_TC_N02_generated_php_invalid_fields(self):
        for value in [1,True,None,'01','3',' 2','۲','2.0',[],{}]:
            result,planfile=self.execute_instrumentation([{**self.good[0],'field_id':value},self.good[1]])
            self.assertEqual(result.returncode,7);self.assertEqual(result.stderr,'NC02 invalid Plan field_id');self.assertFalse(planfile.exists())
    def test_TC_N06_reconciliation_exact_entry_field(self):
        for key,value in [('entry_id',77),('field_id','2')]:
            wrong=[{**self.good[0],key:value},self.good[1]]
            with self.assertRaisesRegex(m.ControlError,'IDENTITY_MISMATCH'):
                m.reconcile([{**self.plan,'before':wrong}]*3,self.ids,self.exp,self.b,self.archive)
    def test_TC_N07_reconciliation_multiplicity(self):
        for key,rows in [('before',self.good+[self.good[0]]),('after',self.bad+self.bad)]:
            with self.assertRaisesRegex(m.ControlError,'NOT_COMPLETE|NOT_EXACT_TARGET'):
                m.reconcile([{**self.plan,key:rows}]*3,self.ids,self.exp,self.b,self.archive)
    def test_bounded_command_failure(self):
        import sys
        witness=m.PhaseWitness(); p=self.dir/'witness.json'
        witness.start(p,'a'*40,'b'*40,{'GITHUB_RUN_ID':'5','GITHUB_RUN_ATTEMPT':'2'})
        witness.at('ORACLE_NORMAL')
        try: m.call([sys.executable,'-c','import sys; print("not a retained body",file=sys.stderr);sys.exit(7)'])
        except m.CommandError as exc: witness.failure(exc)
        else:self.fail('Command failure accepted')
        d=json.loads(p.read_text());self.assertEqual(d['status'],'FAIL')
        self.assertEqual(d['failures'],[{'phase':'ORACLE_NORMAL','classification':'INDEPENDENT_ORACLE_REJECTION_MISMATCH','code':'COMMAND_FAILED','executable':'PYTHON','exit_code':7}])
        self.assertNotIn('not a retained body',p.read_text())
        witness.at('FINAL_PRESERVATION')
        with self.assertRaisesRegex(m.ControlError,'WITNESS_NOT_PASS'):witness.success()

class StagingControls(unittest.TestCase):
    def test_missing_required_cannot_complete(self):
        r={'files':[{'file':'a'}],'not_published':[]}
        self.assertFalse(stage.complete_registry(r,{'a','b'})); self.assertEqual(r['missing'],['b']); self.assertEqual(r['status'],'INCOMPLETE')
    def test_empty_staging_cannot_complete(self):
        r={'files':[],'not_published':[]}
        self.assertFalse(stage.complete_registry(r,stage.NC_REQUIRED)); self.assertEqual(set(r['missing']),stage.NC_REQUIRED)
    def test_withheld_required_cannot_complete(self):
        r={'files':[{'file':'a'}],'not_published':[{'file':'b','reason':'UNSAFE'}]}
        self.assertFalse(stage.complete_registry(r,{'a'}))
    def test_complete_inventory_positive(self):
        r={'files':[{'file':'a'},{'file':'b'}],'not_published':[]}
        self.assertTrue(stage.complete_registry(r,{'a','b'})); self.assertEqual(r['status'],'COMPLETE')
    def test_binding_stale_attempt(self):
        expected={'head':'a'*40,'tree':'b'*40,'run':'5','attempt':'2'}
        with self.assertRaisesRegex(RuntimeError,'BINDING_MISMATCH'): stage.bound({'head':'a'*40,'run_id':'5','attempt_id':'1'},expected)
    def test_binding_accepts_exact_context(self):
        expected={'head':'a'*40,'tree':'b'*40,'run':'5','attempt':'2'}
        stage.bound({'head':'a'*40,'tree':'b'*40,'run_id':'5','attempt_id':'2'},expected)
    def test_receipt_missing_archive_digest(self):
        expected={'head':'a'*40,'tree':'b'*40,'run':'5','attempt':'2'}
        r={'head':'a'*40,'run_id':'5','attempt_id':'2','case_id':'50','producer':'playwright-download-event','evidence_class':'AUTHENTIC_CHROMIUM','archive_name':'recent-50.zip','download_file_name':'gfbrc-recent-50-4-50-entries-50-files.zip','archive_bytes':50}
        with self.assertRaisesRegex(RuntimeError,'INCOMPLETE_BROWSER_RECEIPT'): stage.receipt_report(r,expected)
        r['archive_sha256']='c'*64; self.assertEqual(stage.receipt_report(r,expected)['archive_sha256'],'c'*64)
    def test_receipt_wrong_archive_name(self):
        expected={'head':'a'*40,'tree':'b'*40,'run':'5','attempt':'2'}
        r={'head':'a'*40,'run_id':'5','attempt_id':'2','case_id':'50','producer':'playwright-download-event','evidence_class':'AUTHENTIC_CHROMIUM','archive_name':'other.zip','download_file_name':'gfbrc-recent-50-4-50-entries-50-files.zip','archive_bytes':50,'archive_sha256':'c'*64}
        with self.assertRaisesRegex(RuntimeError,'INVALID_RECEIPT_NAMES'): stage.receipt_report(r,expected)

# Synthetic component inputs exercise the real staging entry point. They are
# never a CI run, actual GF records or actual browser receipts.
class EvidenceBoundaryControls(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.dir=Path(self.tmp.name).resolve();self.mainlab=self.dir/'lab';self.mainlab.mkdir()
        self.lab=self.mainlab/'nc02';self.lab.mkdir();self.out=self.dir/'out';self.root=self.dir/'sources';self.root.mkdir()
        for root in (self.mainlab,self.lab):(root/'reports').mkdir()
        self.identity={'head':'a'*40,'tree':'b'*40,'run':'11','attempt':'2','event_head':'c'*40,'production_recent_sha256':'d'*64,'repository':stage.REPOSITORY,'base':stage.BASE,'accepted_a02':stage.ANCESTOR,'event':'pull_request','pr':56,'workflow':'Native WordPress ZIP qualification','job':'authentic-zip','runner_os':'Linux','runner_arch':'X64'}
        self.outcomes={k:'success' for k in stage.STEP_IDS}
        self.context=patch.multiple(stage,LAB=self.lab,OUT=self.out,SOURCE_ROOT=self.root);self.context.start();self.addCleanup(self.context.stop)
        self.build()
    def json(self,path,data):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,sort_keys=True)+'\n')
    def build(self):
        for name in stage.SYNTHETIC_SOURCE_NAMES:(self.root/name).write_bytes(('Recent N synthetic source '+name[:-4]+'\n').encode())
        def source(name):
            p=self.root/name;b=p.read_bytes();return {'path':str(p),'url':'http://127.0.0.1:8080/wp-content/uploads/gfbrc-recent-fixture/'+name,'sha':m.sha(b),'bytes':len(b)}
        self.meta={'schema':1,'repo':stage.REPOSITORY,'baseline':stage.BASE,'head':self.identity['head'],'run_id':self.identity['run'],'attempt_id':self.identity['attempt'],'case_id':'recent-501-gf-original-before-mutation','lab_id':'native-wordpress-gf-browser-recent-501','wordpress_version':'6.8.3','php_version':'8.2.35','bulk_version':'4.2.0'}
        def fixture(lab,form,offset):
            main=[]; small=[];expected=[]
            def occurrence(form,e,name,candidate,field=1,slot=0):
                s=source(name);return {'form_id':form,'entry_id':e,'field_id':field,'slot':slot,'url':s['url'],'source_path':s['path'],'size':s['bytes'],'sha256':s['sha'],'candidate':candidate}
            for i in range(501,0,-1):
                e=offset+i;name=f'recent-{i}.txt';occ=[] if i in (499,500) else [occurrence(form,e,name,name)]
                if i==501:occ += [occurrence(form,e,'extra.txt',name,2,j) for j in range(2)]
                main.append({'id':e,'form_id':form,'occurrences':occ})
            for i in range(6,0,-1):
                e=offset+600+i; small.append({'id':e,'form_id':form+1,'occurrences':[occurrence(form+1,e,'recent-1.txt','recent-1.txt')] if i==1 else []})
            o={**self.meta,'schema':2,'evidence_class':'AUTHENTIC_GF','source_root':str(self.root),'main_form_id':form,'small_form_id':form+1,'main':main,'small':small,'dependency_identity_report':'reports/package-identities.txt'}
            f={'form':form,'small':form+1,'empty':form+2,'zero':form+3,'trashed':form+4,'trashed_entry':offset+700,'entries':[{'id':r['id']} for r in main],'small_source':source('recent-1.txt'),'race_source':source('extra.txt'),'missing_source':source('recent-501.txt'),'oracle':o}
            self.json(lab/'recent-fixture.json',f);(lab/'recent-oracle-fixture.sha256').write_text(m.sha((lab/'recent-fixture.json').read_bytes())+'\n')
            return o
        # Independent simple fixture mapping (not the accepted Oracle name generator).
        def expectations(o,label):
            rows=o['small'] if label=='after-ack' else o['main'][1:] if label=='exact500' else o['main'][:int(label)]
            expected=[]
            for row in rows:
                for v in row['occurrences']:
                    name=v['candidate']
                    if v['field_id']==2:name='recent-501-'+str(row['id'])+('-1' if v['slot']==1 else '')+'.txt'
                    expected.append({**v,'member_name':name})
            return [r['id'] for r in rows],expected
        def archive(p,expected):
            with zipfile.ZipFile(p,'w') as z:
                for r in expected:z.writestr(r['member_name'],Path(r['source_path']).read_bytes())
            return stage.digest(p)
        def make_receipt(lab,label,o,expected,phase=None):
            ids,full=expectations(o,label);archive_path=lab/('recent-'+label+'.zip');meta=archive(archive_path,expected)
            n=50 if label=='after-ack' else 500 if label=='exact500' else int(label);form=o['small_form_id'] if label=='after-ack' else o['main_form_id']
            receipt={k:self.meta[k] for k in ('head','run_id','attempt_id')};receipt.update(evidence_class='AUTHENTIC_CHROMIUM',producer='playwright-download-event',case_id=label,download_file_name=f'gfbrc-recent-{n}-{form}-{len(ids)}-entries-{len(expected)}-files.zip',archive_name=archive_path.name,archive_sha256=meta['sha256'],archive_bytes=meta['bytes'])
            if phase: receipt.update(control='NC02',phase=phase,preview_http_status=200,preview_entries=50,preview_files=len(expected),opcache_revalidation='invalidated',chromium_version='130.0.0.0',playwright_version='1.55.0')
            receipt_file=lab/'reports'/('recent-download-'+label+'.json');self.json(receipt_file,receipt)
            result={**self.meta,'label':label,'evidence_class':'AUTHENTIC_CHROMIUM','status':'PASS','expected_entry_ids':ids,'expected_occurrences':len(full),'observed_members':len(expected),'expected_entries_with_files':len({r['entry_id'] for r in expected}),'archive_sha256':meta['sha256'],'receipt_sha256':m.sha(receipt_file.read_bytes()),'receipt_path':str(receipt_file),'observable_identity_limit':False}
            return archive_path,receipt_file,result,meta
        main=fixture(self.mainlab,1,1000);nc=fixture(self.lab,10,3000)
        for label in stage.LABELS:
            _,expected=expectations(main,label);_,_,result,_=make_receipt(self.mainlab,label,main,expected);self.json(self.mainlab/'reports'/('recent-oracle-'+label+'.json'),result)
        ids,full=expectations(nc,'50');target=full[-1];bad=full[:-1];p,receipt,result,badmeta=make_receipt(self.lab,'50',nc,bad,'bad');p.rename(self.lab/'nc02-bad.zip');receipt.rename(self.lab/'reports/nc02-bad-receipt.json')
        bad_hash=result['receipt_sha256'];missing=(target['member_name'],target['size'],target['sha256']);reason=f'OCCURRENCE_MISMATCH missing={{ {missing!r}: 1}} extra={{}}'
        failure={**self.meta,'label':'50','evidence_class':'AUTHENTIC_CHROMIUM','status':'FAIL','expected_entry_ids':ids,'reason':reason};self.json(self.lab/'reports/nc02-bad-oracle.json',failure)
        _,_,good,goodmeta=make_receipt(self.lab,'50',nc,full,'healthy');self.json(self.lab/'reports/recent-oracle-50.json',good)
        def plan(rows):return [{'entry_id':r['entry_id'],'field_id':str(r['field_id']),'name':r['member_name'],'size':r['size'],'sha256':r['sha256']} for r in rows]
        plans=[{'ids':ids,'before':plan(full),'after':plan(bad)}]*3;(self.lab/'plans.jsonl').write_text(''.join(json.dumps(p)+'\n' for p in plans))
        state={'gf':{'entry_count':509,'entry_sha256':'1'*64,'oracle_sha256':'2'*64},'new_state_sha':'3'*64,'sources':{p.name:m.sha(p.read_bytes()) for p in self.root.iterdir()}}
        report={'control':'NC02','head':self.identity['head'],'tree':self.identity['tree'],'run':self.identity['run'],'attempt':self.identity['attempt'],'status':'PASS','evidence_class':'AUTHENTIC_INTEGRATED','form':nc['main_form_id'],'source_before_sha256':self.identity['production_recent_sha256'],'source_mutated_sha256':'e'*64,'restored_sha256':self.identity['production_recent_sha256'],'source_git_blob':'aa4e70c6c3b652d0a95d5fb96ee99ef6fbe6e0d3','db_version':'11.4.8-MariaDB','expected_sha256':m.sha((self.lab/'recent-fixture.json').read_bytes()),'source_restored':True,'full_count':len(full),'bad_count':len(bad),'plan_observations':3,'bad_phase_complete':True,'target_package_sha256':'4'*64,'installed_file_count':15,'target':target,'normal':{'exit':1,'reason':reason},'optimized':{'exit':1,'reason':reason},'missing':list(missing),'state_before':state,'state_after':state,'bad_archive':badmeta,'bad_receipt':{'receipt_sha256':bad_hash},'healthy':good}
        report['nc08_instrumentation_sha256']='d'*64
        self.json(self.lab/'reports/nc02-result.json',report)
        self.json(self.mainlab/'reports/nc02-execution.json',{'control':'NC02','producer':'nc02-phase-witness',**{k:self.identity[k] for k in ('head','tree','run','attempt')},'status':'PASS','phase':'FINAL_PRESERVATION','failures':[]})
        # Component-only synthetic observation shapes; not actual CI or HTTP.
        ids08={**{k:self.identity[k] for k in ('head','tree','run','attempt')},'repo':stage.REPOSITORY,'event':self.identity['event'],'pr':self.identity['pr']}
        obs08={}
        for phase,form,locale in [('earlier',main['main_form_id'],'en_US'),('baseline',nc['main_form_id'],'fa_IR'),('fault',nc['main_form_id'],'fa_IR')]:
            fault=phase=='fault';msg='EN' if fault or locale=='en_US' else 'FA'
            text={'EN':'Invalid Recent N request','FA':'درخواست دانلود ورودی‌های اخیر معتبر نیست.'}[msg]
            body=json.dumps({'success':False,'data':{'message':text}},ensure_ascii=True,separators=(',',':')).encode()
            r={**ids08,'control':'NC08','case_id':'NC08_OUT_OF_RANGE','phase':phase,'producer':'nc08-playwright-http-observer','evidence_class':'ACTUAL_CI_BROWSER_HTTP','request_id':{'earlier':'a','baseline':'b','fault':'c'}[phase]*32,'form':form,'action':'gfbrc_recent_prepare','request_path':'/wp-admin/admin-ajax.php','request_count':501,'expected_status':422,'phase_expected_status':500 if fault else 422,'expected_kind':'NC08_INTENTIONAL_HTTP_500' if fault else 'EXPECTED_PRODUCT_REJECTION','chromium_version':'130.0.0.0','playwright_version':'1.55.0','actual_status':500 if fault else 422,'response_type':'JSON_ERROR','message_class':msg,'delivery':'NO_PROTECTED_CONTENT','response_bytes':len(body),'response_sha256':m.sha(body),'observer_bound':True,'state_ok':True,'request_ok':True,'actor_ok':True,'actor_authenticated':True,'actor_identity_ok':True,'actor_session_ok':True,'actor_form_capability':True,'actor_full_access':False,'nonce_ok':True,'handler_ok':True,'lab_state_ok':True,'product_blob':m.SOURCE_BLOB,'instrumentation_sha256':None if phase=='earlier' else 'd'*64,'effective_locale':locale,'site_locale':'en_US','user_locale':locale,'runtime_locale':locale,'translation_class':'NONE' if fault else msg,'injected':fault,'legacy_kind':'UNEXPECTED_HTTP_500' if fault else 'EXPECTED_PRODUCT_REJECTION' if msg=='EN' else 'UNEXPECTED_REJECTION','kind':'NC08_INTENTIONAL_HTTP_500' if fault else 'EXPECTED_PRODUCT_REJECTION','status':'PASS'}
            f=(self.mainlab if phase=='earlier' else self.lab)/'reports'/('nc08-'+phase+'.json');self.json(f,r);obs08[phase+'_sha256']=m.sha(f.read_bytes())
        nc08={'control':'NC08',**ids08,'evidence_class':'ACTUAL_CI_BROWSER_HTTP','status':'PASS_EXPECTED_CLASSIFICATION','baseline_status':422,'injected_status':500,'kind':'UNEXPECTED_HTTP_500','expected_status':422,**obs08,'baseline_locale':'fa_IR','correction':'SOURCE_LOCALE_CONDITIONAL'};self.json(self.lab/'reports/nc08-result.json',nc08)
        def mismatch(a,extra=None):
            k=(a['member_name'],a['size'],a['sha256']); return f'OCCURRENCE_MISMATCH missing={{{k!r}: 1}} extra={{{f"{extra!r}: 1" if extra else ""}}}'
        substituted=('nc05-substitution.txt',target['size'],target['sha256']);source_bytes=Path(target['source_path']).read_bytes();corrupted=(target['member_name'],target['size'],m.sha(bytes([source_bytes[0]^1])+source_bytes[1:]))
        cases=[('NC01','omitted-occurrence',reason),('NC03','omitted-entry',reason),('NC04','lost-repeated-source',mismatch(full[1])),('NC05','correct-count-wrong-name',mismatch(target,substituted)),('NC06','same-size-byte-change',mismatch(target,corrupted)),('NC07','invalid-zip','INVALID_ZIP invalid'),('NC07','evidence-digest-mismatch','INVALID_EVIDENCE invalid'),('NC07','insufficient-evidence','INVALID_EVIDENCE missing 501'),('NC10','missing-subject','MISSING_ARCHIVE absent'),('NC10','no-labels','INVALID_EVIDENCE no valid required labels')]
        results=[]
        for c,label,why in cases:
            row={'control':c,'case':label,'status':'PASS_EXPECTED_REJECTION','reason':why,'subject_sha256':'5'*64 if c!='NC10' else None,'subject_bytes':100 if c!='NC10' else None,'detail':None}
            if c=='NC03':row['detail']={'expected_ids':ids,'wrong_window_ids':ids[:-1],'missing_entry':ids[-1]}
            if c=='NC04':row['detail']={'missing_occurrence':full[1]['member_name'],'source_sha256':full[1]['sha256']}
            results.append(row)
        for mode in ('normal','optimized'):self.json(self.lab/f'derived-{mode}/results.json',{'evidence_class':'ACTUAL_CI_DERIVED_COMPONENT','head':self.identity['head'],'tree':self.identity['tree'],'run':self.identity['run'],'attempt':self.identity['attempt'],'optimization':mode,'source_archive_sha256':goodmeta['sha256'],'source_receipt_sha256':good['receipt_sha256'],'expected_fixture_sha256':report['expected_sha256'],'results':results})
        self.legacy()
    def legacy(self):
        r=self.mainlab/'reports';h=self.identity['event_head']
        self.json(r/'native-script-fidelity.json',{'head':h,'summary':{'script_count':5,'html_as_script':0,'http_failed_scripts':0,'pageerror_count':0,'exceptions_with_urls':0,'new_controls_present':True},'failures':[]})
        statuses={'before':'PRE_FINAL_VALIDATION_REJECTED','during':'PRODUCTION_LOCK_BLOCKED_WRITER_UNTIL_AFTER_ACK_COMMIT','after':'POST_COMMIT_STATUS_MUTATION_CREATION_ONLY'}
        self.json(r/'qf-status-ack-cutoff.json',{'run_head':h,'production_source_restored':True,'package_unchanged':True,'diagnostics':[],'modes':{'candidate':{k:{'outcome':v,'ack':{'success':k!='before'},'final':{'db_status':'spam','gfapi_status':'spam','rev':int(k!='before'),'new_ids':[]},'writer_blocked_before_release':True,'paused':{'db_status':'active'},'at_commit':{'db_status':'active'}} for k,v in statuses.items()}}})
        self.json(r/'qf-meta-lock-results.json',{'head':h,'schema':{'engine':'InnoDB'},'cases':{k:{'blocked_before_release':True,'before':{'value':'before'},'during':{'value':'before'},'after':{'value':'after'},'writer':{'after':'after','queries':[op]}} for k,op in [('existing','UPDATE'),('absent','INSERT')]}})
        outcomes={'pre':'PRE_ACK_MUTATION_REJECTED','during':'REPAIRED_DURING_ACK_MUTATION_REJECTED_NO_COVERAGE','post':'POST_COMMIT_MUTATION_DOES_NOT_REQUEUE_CREATION_ONLY_ENTRY'}
        self.json(r/'qf-runtime-results.json',{'head':h,'installed_source_restored':True,'archive_source_unmodified':True,'errors':[],'qf02':{a+'_'+k:{'outcome':v,'final':{'ack':{'success':k=='post'},'rev':int(k=='post'),'entry':3,'covered':[[3,3]] if k=='post' else [],'next_new':[] if k=='post' else [3]}} for a in ['file','zero'] for k,v in outcomes.items()},'qf01':{'restored_engines':True,'innodb':{'observation':'INNODB_SNAPSHOT_RETAINS_PRE_MUTATION_ACTIVE_ID'},'myisam':{'entry_engine':'MyISAM','options_engine':'InnoDB',**{k:{'rejection':'transactional Gravity Forms'} for k in ['guard','idle','concurrent']}}}})
        # Synthetic staging witness only; no claim of acquiring or installing a dependency.
        contract_raw=(Path(__file__).resolve().parents[2]/'scripts/release/bdfgf-4.2.0.json').read_bytes()
        files={'bulk-download-for-gravity-forms/'+name:hashes[0] for name,hashes in json.loads(contract_raw)['files'].items()}
        admission={'status':'BDFGF_CONTENT_ADMITTED','archive_sha256':'f42355c61535c9408c2668081f86e542912752b98ea1f301aa967f91c18592a4',
                   'archive_bytes':56915,'contract_sha256':m.sha(contract_raw),'repack_sha256':'9'*64,'files':files}
        (r/'package-identities.txt').write_text(f"Source: {self.identity['head']}\nGF fixture: GPP fd661f562e52b68542ea12126842709ea8916114 / 3.1.1.1 / 542f56ae0747f3661d1474996527298027db3fb8ed3e6469a6391aaabf61069b\nBulk Download distribution: https://downloads.wordpress.org/plugin/bulk-download-for-gravity-forms.4.2.0.zip\nBulk Download ZIP sha256: {admission['archive_sha256']}\nBulk Download ZIP bytes: 56915\nBulk Download content admission: {json.dumps(admission)}\nInstalled BulkDownload.php upstream Git blob: 77df109a1ad6d74c019f37bd419d178cae64d9e5\nInstalled BulkDownload.php sha256: {files['bulk-download-for-gravity-forms/lib/Actions/BulkDownload.php']}\n")
        (r/'recent-browser.txt').write_text('PASS_RECENT_DELAYED_COMMIT_AND_BACKDATED_ID_ORDER\nPASS_RECENT_EXACT_NEW_COVERAGE_PENDING_ACK_AND_SETTINGS_NON_MUTATION\nPASS_FILTERED_NEW_501_LIMIT_WITHOUT_COVERAGE_ADVANCE\nPASS_COMBINED_NATIVE_NEW_RECENT_NEW_INTENT_AND_INDEPENDENT_ZIP_STATE\n')
        (r/'recent-zero-browser.txt').write_text('\n'.join('PASS_RECENT_ZERO_CASE '+phase+' '+case+' '+counts for phase in ('baseline','diagnostic') for case,counts in [('A','[50,0,0,0]'),('B','[50,0,0,0]'),('D','[50,1,0,1]')])+'\nPASS_RECENT_ZERO_AUTHENTIC_BASELINE_DIAGNOSTIC_AND_RESTORATION\nPASS_EMPTY_FORM_NEW_INITIAL_REVIEW_AND_ALL_AVAILABLE\n')
        # Synthetic staging inputs: fixed expected source labels, not producer execution.
        logs=self.mainlab/'private-step-logs';logs.mkdir(exist_ok=True)
        for name,calls in [('independent_zip.log',[('en_US','GF_EVALUATOR_REPLAY')]),
                           ('settings.log',[('en_US','SYNTHETIC_REPLAY'),('fa_IR','SYNTHETIC_REPLAY')])]:
            markers=[]
            for locale,source in calls:
                markers += [f'PASS_DIAGNOSTIC_RENDER_{locale}_{key} {source} {source}'
                            for key in ('CONFIRMED','MIXED','UNKNOWN','HEALTHY')]
                markers += [f'PASS_DIAGNOSTIC_RENDER_{locale}_{key} {source} SYNTHETIC_DERIVED'
                            for key in ('EXCLUDED','INVALID','INVALID_DETAIL','TRUNCATED')]
                if source=='SYNTHETIC_REPLAY':
                    markers += [f'PASS_PREPARE_STATE_REPLAY_{locale}_{key}' for key in ('INITIAL_WITHOUT_OP','LATER_EMPTY_WITH_OP')]
            (logs/name).write_text('\n'.join(markers)+'\n')
        (self.mainlab/'recent-zero-cache.jsonl').write_text(''.join(json.dumps({'form':i+1,'ids':v,'defined':False,'type':'undefined','items':None})+'\n' for i,v in enumerate([0,0,1])))
        self.json(self.mainlab/'local-oracle-tests/local-results.json',oracle_case_rows())
        self.json(self.mainlab/'binding-tests/a02-binding-results.json',[{'case':k,'result':'PASS'} for k in sorted(stage.BINDING_CASES)])
        (r/'recent-rejection-local-tests.txt').write_text('PASS_LOCAL_REJECTION_CLASSIFICATION 126 source-backed-contract-test-evaluations\n'+'\n'.join(stage.HR_MARKERS+list(stage.NC08_MARKERS)+['PASS_FORMAL_EVENT_BINDING_COMPONENT','PASS_ORDINARY_SEMANTIC_COMPONENT'])+'\n')
        (r/'recent-producer-isolated-test.txt').write_text('PASS_ISOLATED_PHP_ORACLE_PRODUCER same_url_slots=2 form_identity=verified deleted=1 empty=1 serialization=verified\n')
        import re
        for label,(status,shape,message_class) in stage.LEGACY_CASES.items():
            ids={k:self.identity[k] for k in ('event','pr','head','tree','run','attempt')}
            self.json(r/('recent-rejection-'+re.sub(r'[^a-zA-Z0-9_-]+','_',label)+'.json'),{**ids,'repo':stage.REPOSITORY,'case_id':label,'producer':'recent-browser-http-observation','route':'/wp-admin/admin-post.php' if shape=='HTML' else '/wp-admin/admin-ajax.php','actual_status':status,'response_type':shape,'message_class':message_class,'delivery':'NO_PROTECTED_CONTENT','response_bytes':123,'response_sha256':'b'*64,'ok':True,'kind':'EXPECTED_PRODUCT_REJECTION'})
        # Synthetic component records only; not provider observations.
        hid={k:self.identity[k] for k in ('head','tree','run','attempt')};hid.update(repo=stage.REPOSITORY,event=self.identity['event'],pr=self.identity['pr'],case_id='unauthenticated ZIP')
        obs={**hid,'phase':'preflight','producer':'installed-host-observer-and-playwright-http','request_id':'e'*32,'wordpress':'6.8.3','php':'8.2.35','action':'gfbrc_flat_zip_download','request_path':'/wp-admin/admin-post.php','method':'POST','anonymous':True,'authenticated_handler':True,'nopriv_handler':False,'host_blob':'f880c41ac26a0cb35f28c9a1362eb5109886cf5a','die_handler_blob':'ac5650ec5df3c9c17d674d18a1effdf4154ada88','product_blob':'88d330e452e1306f8fadc7d0f7746fd04dab571a','origin':'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER','default_handler':True,'actual_status':400,'response_type':'HTML','response_reason':'WP_DEFAULT_EMPTY_DIE','delivery':'NO_PROTECTED_CONTENT','response_bytes':4000,'response_sha256':'b'*64,'observation_stage':'HOST_RESPONSE_OBSERVED','chromium_version':'144.0.0.1','playwright_version':'1.55.0'}
        self.json(r/'host-preflight.json',obs); pre=m.sha((r/'host-preflight.json').read_bytes())
        activation={**hid,'producer':'host-activation-gate','preflight_sha256':pre,'ok':True,'kind':'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER','expected_status':400,'expected_origin':'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER'}
        self.json(r/'host-activation.json',activation); self.json(r/'host-browser.json',{**obs,'phase':'browser','request_id':'f'*32})
        self.json(r/'recent-rejection-unauthenticated_ZIP.json',{**activation,'producer':'host-browser-gate','activation_sha256':m.sha((r/'host-activation.json').read_bytes()),'browser_sha256':m.sha((r/'host-browser.json').read_bytes())})
        for label in stage.NATIVE_SCENARIOS:
            scenario='host_folder_collision' if label=='host-only' else label.removeprefix('host-only-'); diagnostic=scenario in ('host_folder_collision','default_equal_within_entry','entry_folder_equal_within_entry','shared_sanitized_upload_collision');self.json(r/(label+'.json'),{'scenario':scenario,'count':1,'required_source_count':2 if diagnostic else 1,'archive_sha256':'7'*64,'state':'NATIVE_ZIP_INTEGRITY_VIOLATION_OBSERVED' if diagnostic else 'PASS_NATIVE_ZIP','diagnostic_only':diagnostic,'negative_wrong_checksum_rejected':not diagnostic,'members':{'d125.jpg':'8'*64}})
        # Raw optional duplicate deliberately withheld; contents never copied.
        (r/'recent-zip.txt').write_text('optional raw diagnostic withheld\n')
    def run_stage(self,complete=True):
        if complete:stage.stage_evidence(self.identity,self.outcomes)
        else:
            with self.assertRaisesRegex(RuntimeError,'NC_EVIDENCE_PARTIAL'):stage.stage_evidence(self.identity,self.outcomes)
        registry=json.loads((self.out/'registry.json').read_text());self.assertEqual(registry['status'],'COMPLETE' if complete else 'INCOMPLETE');return registry
    def test_EB_P01_complete_with_optional_withheld(self):
        r=self.run_stage();self.assertTrue(any(x.get('classification')=='OPTIONAL_DIAGNOSTIC' and x.get('state')=='WITHHELD_SAFE' for x in r['not_published']));self.assertEqual(r['mandatory_blockers'],[])
        self.assertTrue(all(stage.digest(self.out/x['file'])==x['projected'] for x in r['files']))
    def test_diagnostic_projection_rejects_missing_duplicate_or_wrong_origin(self):
        _,project=stage.projection_specs(self.identity,self.identity['event_head'])['private-step-logs/independent_zip.log']
        raw=(self.mainlab/'private-step-logs/independent_zip.log').read_text()
        expected='PASS_DIAGNOSTIC_RENDER_en_US_CONFIRMED GF_EVALUATOR_REPLAY GF_EVALUATOR_REPLAY'
        result=project(raw+'\nUNRELATED_PRIVATE_TEXT\n')
        self.assertEqual(len(result),8);self.assertIs(result[expected],True)
        self.assertNotIn('UNRELATED_PRIVATE_TEXT',result)
        for invalid in [raw.replace(expected+'\n',''),raw+expected+'\n',
                        raw.replace(expected,expected.replace('GF_EVALUATOR_REPLAY','SYNTHETIC_REPLAY'))]:
            with self.assertRaisesRegex(RuntimeError,'MISSING_OR_AMBIGUOUS_CONTROL_MARKER'):project(invalid)
    def test_dependency_admission_receipt_rejects_missing_or_wrong_member(self):
        p=self.mainlab/'reports/package-identities.txt';original=p.read_text()
        prefix='Bulk Download content admission: '
        for case in ('missing','wrong','contract','repack'):
            with self.subTest(case=case):
                lines=original.splitlines()
                i=next(i for i,line in enumerate(lines) if line.startswith(prefix))
                receipt=json.loads(lines[i][len(prefix):])
                if case=='missing':receipt['files'].pop('bulk-download-for-gravity-forms/vendor/autoload.php')
                elif case=='wrong':receipt['files']['bulk-download-for-gravity-forms/readme.txt']='0'*64
                elif case=='contract':receipt['contract_sha256']='0'*64
                else:receipt['repack_sha256']=receipt['archive_sha256']
                lines[i]=prefix+json.dumps(receipt);p.write_text('\n'.join(lines)+'\n')
                reg=self.run_stage(False);self.assertIn('preservation/reports__package-identities.txt.json',reg['mandatory_blockers'])
                p.write_text(original);__import__('shutil').rmtree(self.out)
    def test_EB_N01_missing_mandatory(self):
        (self.mainlab/'reports/qf-runtime-results.json').unlink();r=self.run_stage(False);self.assertIn('preservation/reports__qf-runtime-results.json.json',r['mandatory_blockers'])
    def test_EB_N02_unsafe_mandatory(self):
        p=self.mainlab/'recent-50.zip';p.write_bytes(b'not an admissible archive');r=self.run_stage(False);self.assertIn('main/recent-50.zip',r['mandatory_blockers']);self.assertFalse((self.out/'main/recent-50.zip').exists())
    def test_EB_N03_stale_execution_identity(self):
        for field,value in [('head','f'*40),('run_id','99'),('attempt_id','9')]:
            with self.subTest(field=field):
                p=self.mainlab/'reports/recent-download-50.json';original=p.read_bytes();d=json.loads(original);d[field]=value;self.json(p,d);r=self.run_stage(False);self.assertIn('main/recent-download-50.json',r['mandatory_blockers']);p.write_bytes(original);__import__('shutil').rmtree(self.out)
    def test_EB_N04_optional_does_not_mask_missing(self):
        (self.mainlab/'reports/recent-zip.txt').unlink();(self.mainlab/'reports/native-script-fidelity.json').unlink();r=self.run_stage(False);self.assertIn('preservation/reports__native-script-fidelity.json.json',r['mandatory_blockers']);self.assertTrue(any(x.get('state')=='WITHHELD_SAFE' for x in r['not_published']))
    def test_EB_P02_nc02_complete_attribution(self):
        r=self.run_stage();w=json.loads((self.out/'nc02-attribution.json').read_text());self.assertEqual(w['status'],'PASS');self.assertEqual(w['head'],self.identity['head']);self.assertEqual(w['run'],self.identity['run']);self.assertEqual(w['attempt'],self.identity['attempt']);self.assertEqual(w['bad_archive'],stage.digest(self.out/'nc02-bad.zip'));self.assertTrue(w['source_restored']);self.assertIn('nc02-attribution.json',{f['file'] for f in r['files']})
    def test_EB_N05_nc02_witness_missing(self):
        for name in ['reports/nc02-bad-receipt.json','plans.jsonl','reports/nc02-bad-oracle.json','reports/recent-oracle-50.json']:
            with self.subTest(name=name):
                p=self.lab/name;original=p.read_bytes();p.unlink();r=self.run_stage(False);self.assertIn('nc02-attribution.json',r['mandatory_blockers']);p.write_bytes(original);__import__('shutil').rmtree(self.out)
        p=self.lab/'reports/nc02-result.json';d=json.loads(p.read_text());d.pop('restored_sha256');self.json(p,d);r=self.run_stage(False);self.assertIn('nc02-attribution.json',r['mandatory_blockers'])
    def test_HR_failure_retained_but_blocked(self):
        p=self.mainlab/'reports/host-preflight.json';r=json.loads(p.read_text());r['actual_status']=500;r['response_reason']='OTHER_RESPONSE';r['delivery']='UNKNOWN';self.json(p,r)
        a=self.mainlab/'reports/host-activation.json';d=json.loads(a.read_text());d.update(ok=False,kind='UNEXPECTED_HTTP_500',preflight_sha256=m.sha(p.read_bytes()));self.json(a,d)
        reg=self.run_stage(False);self.assertIn('host-contract-result.json',reg['mandatory_blockers']);self.assertEqual(json.loads((self.out/'host-preflight.json').read_text())['actual_status'],500);self.assertFalse(json.loads((self.out/'host-activation.json').read_text())['ok'])
    def test_HR_missing_or_mismatched_confirmation(self):
        p=self.mainlab/'reports/host-preflight.json';original=p.read_bytes();p.unlink();reg=self.run_stage(False);self.assertIn('host-preflight.json',reg['mandatory_blockers']);__import__('shutil').rmtree(self.out)
        r=json.loads(original);r['run']='99';self.json(p,r);reg=self.run_stage(False);self.assertIn('host-preflight.json',reg['mandatory_blockers']);self.assertFalse((self.out/'host-preflight.json').exists())
    def test_formal_binding_distinguishes_events_and_pr(self):
        r=json.loads((self.mainlab/'reports/host-preflight.json').read_text())
        for event,pr in [('pull_request',71),('workflow_dispatch',None)]:
            identity={**self.identity,'event':event,'pr':pr}
            current={**r,'event':event,'pr':pr}
            stage.host_observation(current,identity,'preflight')
            for invalid in [{**current,'event':'push'},{**current,'pr':56},{**current,'run':'99'}]:
                with self.assertRaisesRegex(RuntimeError,'HOST_RESPONSE_EVIDENCE_MISMATCH|EVIDENCE_BINDING_MISMATCH'):
                    stage.host_observation(invalid,identity,'preflight')
    def test_ordinary_rejection_requires_observed_semantics(self):
        p=self.mainlab/'reports/recent-rejection-out_of_range.json'
        raw=p.read_bytes()
        for field,value in [('message_class','STALE'),('response_type','HTML'),('delivery','UNKNOWN'),('response_sha256',None),('run','99'),('event','push'),('actual_status',500)]:
            with self.subTest(field=field):
                r=json.loads(raw);r[field]=value;self.json(p,r)
                reg=self.run_stage(False);self.assertIn('preservation/reports__recent-rejection-out_of_range.json.json',reg['mandatory_blockers'])
                p.write_bytes(raw);__import__('shutil').rmtree(self.out)
    def test_HR_failed_response_cannot_be_promoted(self):
        p=self.mainlab/'reports/host-browser.json';r=json.loads(p.read_text());r.update(actual_status=403,origin='OTHER_WP_DIE');self.json(p,r)
        q=self.mainlab/'reports/recent-rejection-unauthenticated_ZIP.json';d=json.loads(q.read_text());d['browser_sha256']=m.sha(p.read_bytes());self.json(q,d)
        reg=self.run_stage(False);self.assertIn('host-contract-result.json',reg['mandatory_blockers']);self.assertEqual(json.loads((self.out/'host-browser.json').read_text())['actual_status'],403)
    def test_TC_P03_stage_preserves_exact_raw_plan(self):
        p=self.lab/'plans.jsonl';raw=p.read_bytes();self.run_stage()
        self.assertEqual((self.out/'plans.jsonl').read_bytes(),raw)
        self.assertEqual(json.loads(raw.splitlines()[0])['before'][0]['field_id'],'1')
    def test_TC_N08_stage_invalid_field_representation(self):
        p=self.lab/'plans.jsonl';rows=[json.loads(x) for x in p.read_text().splitlines()]
        rows[0]['before'][0]['field_id']='01';p.write_text(''.join(json.dumps(x)+'\n' for x in rows))
        r=self.run_stage(False);self.assertIn('plans.jsonl',r['mandatory_blockers']);self.assertFalse((self.out/'plans.jsonl').exists())
    def test_TC_N08_stage_wrong_valid_field_identity(self):
        p=self.lab/'plans.jsonl';rows=[json.loads(x) for x in p.read_text().splitlines()]
        rows[0]['before'][0]['field_id']='2';p.write_text(''.join(json.dumps(x)+'\n' for x in rows))
        r=self.run_stage(False);self.assertIn('nc02-attribution.json',r['mandatory_blockers'])
    def test_phase_failure_witness_retained_but_not_pass(self):
        p=self.mainlab/'reports/nc02-execution.json';d=json.loads(p.read_text());d.update(status='FAIL',phase='RESTORATION',failures=[{'phase':'BROWSER_BAD','classification':'BROWSER_OR_HTTP_PHASE_FAILURE','code':'COMMAND_FAILED','executable':'NODE_BROWSER','exit_code':1,'browser':{'phase':'bad','stage':'PREVIEW_HTTP','http_status':422}}]);self.json(p,d)
        reg=self.run_stage(False);self.assertEqual(json.loads((self.out/'nc02-execution.json').read_text()),d);self.assertIn('nc02-attribution.json',reg['mandatory_blockers']);self.assertEqual(reg['failure_class'],'EVIDENCE_STAGING_FAILURE')
    def test_phase_witness_mismatched_binding(self):
        p=self.mainlab/'reports/nc02-execution.json';d=json.loads(p.read_text());d['run']='999';self.json(p,d)
        reg=self.run_stage(False);self.assertIn('nc02-execution.json',reg['mandatory_blockers']);self.assertFalse((self.out/'nc02-execution.json').exists())
    def test_provider_step_skip_blocks(self):
        self.outcomes['lifecycle']='skipped';r=self.run_stage(False);self.assertIn('execution.json',r['mandatory_blockers']);self.assertEqual(json.loads((self.out/'execution.json').read_text())['failed_or_unexecuted'],['lifecycle'])

    def test_NC08_staged_exact_contract_and_distinct_fixtures(self):
        r=self.run_stage(); self.assertEqual(r['status'],'COMPLETE')
        for phase in stage.NC08_PHASES:
            name='nc08-'+phase+'.json';source=(self.mainlab if phase=='earlier' else self.lab)/'reports'/name
            self.assertEqual((self.out/name).read_bytes(),source.read_bytes())
        self.assertNotEqual(json.loads((self.out/'nc08-earlier.json').read_text())['form'],json.loads((self.out/'nc08-baseline.json').read_text())['form'])
    def test_NC08_staging_rejects_rehashed_false_pass(self):
        result=json.loads((self.lab/'reports/nc08-result.json').read_text())
        paths={p:(self.mainlab if p=='earlier' else self.lab)/'reports'/('nc08-'+p+'.json') for p in stage.NC08_PHASES}
        original={p:json.loads(f.read_text()) for p,f in paths.items()}
        for field,value in [('actual_status',500),('response_type','HTML'),('message_class','EN'),('effective_locale','en_US'),('user_locale','OTHER'),('state_ok',False),('request_ok',False),('actor_ok',False),('actor_authenticated',False),('actor_authenticated',None),('actor_identity_ok',False),('actor_identity_ok',None),('actor_session_ok',False),('actor_session_ok',None),('actor_form_capability',False),('actor_form_capability',None),('nonce_ok',False),('handler_ok',False),('lab_state_ok',False),('form',1),('injected',True),('evidence_class','COMPONENT'),('delivery','PROTECTED_CONTENT_DELIVERED'),('run','999'),('response_sha256','f'*64),('instrumentation_sha256','e'*64),('request_id',original['earlier']['request_id'])]:
            with self.subTest(field=field):
                obs={p:dict(v) for p,v in original.items()};obs['baseline'][field]=value
                digests={p:m.sha(json.dumps(v,sort_keys=True).encode()) for p,v in obs.items()};r={**result,**{p+'_sha256':h for p,h in digests.items()}}
                with self.assertRaisesRegex(RuntimeError,'NC08_EVIDENCE_MISMATCH|EVIDENCE_BINDING_MISMATCH'):
                    stage.nc08_verify(obs,r,self.identity,1,10,'d'*64,digests)
    def test_NC08_alternative_capability_and_missing_optional_route(self):
        result=json.loads((self.lab/'reports/nc08-result.json').read_text())
        paths={p:(self.mainlab if p=='earlier' else self.lab)/'reports'/('nc08-'+p+'.json') for p in stage.NC08_PHASES}
        for direct in (False,None):
            obs={p:{**json.loads(f.read_text()),'actor_form_capability':direct,'actor_full_access':True} for p,f in paths.items()}
            digests={p:m.sha(json.dumps(v,sort_keys=True).encode()) for p,v in obs.items()}
            r={**result,**{p+'_sha256':h for p,h in digests.items()}}
            stage.nc08_verify(obs,r,self.identity,1,10,'d'*64,digests)
    def test_NC08_failed_baseline_retained_but_not_pass(self):
        p=self.lab/'reports/nc08-baseline.json';d=json.loads(p.read_text());d.update(status='FAIL',kind='NC08_BASELINE_EXPECTED_MESSAGE_MISMATCH',message_class='OTHER',delivery='UNKNOWN');self.json(p,d)
        q=self.lab/'reports/nc08-result.json';v=json.loads(q.read_text());v['baseline_sha256']=m.sha(p.read_bytes());self.json(q,v)
        r=self.run_stage(False);self.assertIn('nc02-attribution.json',r['mandatory_blockers']);self.assertEqual(json.loads((self.out/'nc08-baseline.json').read_text()),d)
    def test_NC08_missing_fault_never_complete(self):
        (self.lab/'reports/nc08-fault.json').unlink();r=self.run_stage(False);self.assertIn('nc08-fault.json',r['mandatory_blockers']);self.assertIn('nc02-attribution.json',r['mandatory_blockers'])

if __name__=='__main__': unittest.main(verbosity=2)
