"""Component controls only; no WordPress, GF, real CI, or browser claims."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
import zipfile
import subprocess

spec = importlib.util.spec_from_file_location('nc02', Path(__file__).with_name('recent-nc02.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
stage_spec=importlib.util.spec_from_file_location('stage',Path(__file__).with_name('recent-nc-stage.py'))
stage=importlib.util.module_from_spec(stage_spec);stage_spec.loader.exec_module(stage)

class Controls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.a = dict(entry_id=9, field_id=1, member_name='a.txt',size=1,sha256=m.sha(b'a'))
        self.b = dict(entry_id=8, field_id=2, member_name='b.txt',size=1,sha256=m.sha(b'b'))
        self.exp = [self.a,self.b]
        def asplan(r): return {**{k:v for k,v in r.items() if k!='member_name'},'name':r['member_name']}
        self.good = [asplan(r) for r in self.exp]
        self.bad = self.good[:1]
        self.ids = [9,8]
        self.archive = self.dir/'bad.zip'
        self.plan = {'ids':self.ids,'before':self.good,'after':self.bad}
        self.write([('a.txt',b'a')])
    def write(self,members):
        with zipfile.ZipFile(self.archive,'w') as z:
            for name,data in members: z.writestr(name,data)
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
    def test_mutation_source_guard(self):
        with self.assertRaisesRegex(m.ControlError,'BLOB_MISMATCH'): m.mutation(b'wrong',1,self.b,Path('/tmp/brc-lab/nc02/armed'),Path('/tmp/brc-lab/nc02/plans.jsonl'))
    def test_mutation_generated_php_syntax_only(self):
        # Deliberately synthetic seam: not an installed-product witness.
        original=b'<?php\nfunction manifest($form,$n,$ids,$plan) {\n'+m.SEAM+b'\n}\n'
        old=m.SOURCE_BLOB; m.SOURCE_BLOB=m.blob(original)
        try:
            changed=m.mutation(original,1,self.b,Path('/tmp/brc-lab/nc02/armed'),Path('/tmp/brc-lab/nc02/plans.jsonl'))
            p=self.dir/'test.php'; p.write_bytes(changed)
            result=subprocess.run(['php','-l',str(p)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b'$nc02_hits !== 1',changed)
            self.assertIn(b'if ($form === 1 && $n === 50',changed)
        finally: m.SOURCE_BLOB=old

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

if __name__=='__main__': unittest.main(verbosity=2)
