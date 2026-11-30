"""Component checks against the actual non-publishing candidate-ci consumer."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
class FocusedNotFormal(unittest.TestCase):
    def test_actual_consumer_rejects_ineligible_focused_and_mutated_records(self):
        head='cbc4958f297a8a72c0a3db7cc44f82358b285834'
        branch='experiment/gfbrc-pr53-004'
        # Exact observed provider run translated to gh run list --json field names.
        focused={'headSha':head,'headBranch':branch,'event':'push','conclusion':'success'}
        control={**focused,'event':'workflow_dispatch'}
        variants=[focused,{**control,'headSha':'f'*40},{**control,'headBranch':'other'},{**control,'conclusion':'failure'},{**control,'conclusion':'skipped'},{**control,'conclusion':None},{**control,'event':'pull_request'},{**control,'headSha':None},{}]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'runs.json'
            for records,ok in [([x],False) for x in variants]+[([],False),([control],True)]:
                p.write_text(json.dumps(records))
                result=subprocess.run([sys.executable,str(ROOT/'scripts/release/release.py'),'candidate-ci','--runs-file',str(p),'--reviewed',head,'--branch',branch],capture_output=True,text=True,cwd=ROOT)
                self.assertEqual(result.returncode==0,ok,(records,result.stdout,result.stderr))
if __name__=='__main__':unittest.main()
