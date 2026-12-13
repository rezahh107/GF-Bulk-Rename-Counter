#!/usr/bin/env python3
"""Qualification-only NC02 runner; never run on a live site or modify checkout.
Requires the pinned disposable GitHub Actions lab provisioned by the native job.
"""
import collections
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
PARENT = '205a767f734e834bd30c5edc5f4eb1a92dd98654'
SOURCE = 'includes/class-recent_download.php'
SOURCE_BLOB = 'aa4e70c6c3b652d0a95d5fb96ee99ef6fbe6e0d3'
SEAM = b'        return [$ids, $plan];'
GF_HASH = '542f56ae0747f3661d1474996527298027db3fb8ed3e6469a6391aaabf61069b'

class ControlError(RuntimeError):
    pass

# The accepted independent fixture admits precisely GF fields 1 and 2.
# Production Plan preserves their canonical *string* representation.
FIELD_IDS = (1, 2)
PRODUCER_FIELD_IDS = tuple(str(i) for i in FIELD_IDS)

def producer_field_id(value):
    require(type(value) is str and value in PRODUCER_FIELD_IDS, 'INVALID_PLAN_FIELD_ID')
    return FIELD_IDS[PRODUCER_FIELD_IDS.index(value)]

def oracle_field_id(value):
    require(type(value) is int and value in FIELD_IDS, 'INVALID_ORACLE_FIELD_ID')
    return value


def require(ok, reason):
    if not ok:
        raise ControlError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def write_json(p, value):
    p.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n', encoding='utf-8')

def atomic_write(path, data):
    mode = path.stat().st_mode & 0o777
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.nc02-', delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        tmp.chmod(mode)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)

PHASE_CLASSES = {
    'PREPARATION': 'INSTRUMENTATION_PREPARATION_OR_VALIDATION_FAILURE',
    'INSTRUMENTATION': 'INSTRUMENTATION_PREPARATION_OR_VALIDATION_FAILURE',
    'BROWSER_BAD': 'BROWSER_OR_HTTP_PHASE_FAILURE',
    'PLAN_RECONCILIATION': 'PLAN_CAPTURE_OR_RECONCILIATION_FAILURE',
    'ORACLE_NORMAL': 'INDEPENDENT_ORACLE_REJECTION_MISMATCH',
    'ORACLE_OPTIMIZED': 'INDEPENDENT_ORACLE_REJECTION_MISMATCH',
    'RESTORATION': 'RESTORATION_OR_HEALTHY_CONTROL_FAILURE',
    'HEALTHY': 'RESTORATION_OR_HEALTHY_CONTROL_FAILURE',
    'NC08': 'BROWSER_OR_HTTP_PHASE_FAILURE',
    'FINAL_PRESERVATION': 'RESTORATION_OR_HEALTHY_CONTROL_FAILURE',
}

class CommandError(ControlError):
    def __init__(self, command, exit_code, code='COMMAND_FAILED', browser=None):
        super().__init__(code)
        self.command, self.exit_code, self.browser = command, exit_code, browser


def command_class(args):
    name = Path(str(args[0])).name
    if name == 'node': return 'NODE_BROWSER'
    if name == 'php': return 'PHP'
    if name == 'git': return 'GIT'
    if str(args[0]) == sys.executable: return 'PYTHON'
    return 'OTHER'

BROWSER_PHASES = ('bad', 'healthy', 'nc08')
BROWSER_STAGES = ('START', 'BROWSER_LAUNCH', 'WORKER_REVALIDATION', 'ENTRIES_UI',
                  'PREVIEW_HTTP', 'PREVIEW_RESULT', 'DOWNLOAD', 'RECEIPT', 'NC08_BASELINE', 'NC08_FAULT')


def call(args, env=None, allowed=(0,), timeout=120):
    cmd = command_class(args)
    try:
        p = subprocess.run([str(a) for a in args], env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise CommandError(cmd, None, 'COMMAND_TIMEOUT') from None
    if p.returncode not in allowed:
        browser = None
        if cmd == 'NODE_BROWSER' and len(args) == 3 and Path(args[1]).name == 'recent-nc02-browser.cjs':
            rows = [re.fullmatch(r'NC02_BROWSER_FAILURE (bad|healthy|nc08) ([A-Z0-9_]+) ([0-9]{1,3})', x)
                    for x in p.stderr.splitlines()]
            rows = [x for x in rows if x is not None]
            if len(rows) == 1 and rows[0][1] == args[2] and rows[0][2] in BROWSER_STAGES and (int(rows[0][3]) == 0 or 100 <= int(rows[0][3]) <= 599):
                browser = {'phase':rows[0][1], 'stage':rows[0][2], 'http_status':int(rows[0][3])}
        raise CommandError(cmd, p.returncode, browser=browser)
    return p


class PhaseWitness:
    """NC02 only. Persist no raw exception, stdout, stderr, or response body."""
    def __init__(self):
        self.path = None
        self.data = None
        self.seen = []

    def start(self, path, head, tree, env):
        self.path = path
        require(not path.exists(), 'NC02_WITNESS_ALREADY_EXISTS')
        self.data = {'control':'NC02', 'producer':'nc02-phase-witness', 'head':head, 'tree':tree,
                     'run':env['GITHUB_RUN_ID'], 'attempt':env['GITHUB_RUN_ATTEMPT'],
                     'status':'STARTED','phase':'PREPARATION','failures':[]}
        self.flush()

    def flush(self):
        write_json(self.path, self.data)

    def at(self, phase):
        require(phase in PHASE_CLASSES, 'INVALID_NC02_PHASE')
        # Updating diagnostic state must not introduce I/O ahead of restoration.
        self.data['phase'] = phase

    def failure(self, exc):
        if self.data is None or any(exc is x for x in self.seen): return
        self.seen.append(exc)
        phase = self.data['phase']
        code = str(exc) if isinstance(exc, ControlError) and re.fullmatch(r'[A-Z][A-Z0-9_]{2,100}', str(exc)) else 'NC02_PHASE_EXCEPTION'
        row = {'phase':phase,'classification':PHASE_CLASSES[phase], 'code':code,
               'executable':exc.command if isinstance(exc, CommandError) else 'PYTHON_VALIDATION',
               'exit_code':exc.exit_code if isinstance(exc, CommandError) else None}
        if isinstance(exc, CommandError) and exc.browser is not None: row['browser'] = exc.browser
        self.data['failures'].append(row); self.data['status'] = 'FAIL'
        self.flush()

    def success(self):
        require(not self.data['failures'] and self.data['phase']=='FINAL_PRESERVATION','NC02_WITNESS_NOT_PASS')
        self.data['status']='PASS'; self.flush()

def git(*args):
    return call(['git', *args]).stdout.strip()

def fixture(wp, env, action):
    p = call(wp + ['eval-file', ROOT / 'recent-fixture.php'], {**env, 'BRC_RECENT_ACTION': action})
    return tagged(p.stdout, 'GFBRC_RECENT_FIXTURE ')

def tagged(stdout, tag):
    lines = [s[len(tag):] for s in stdout.splitlines() if s.startswith(tag)]
    require(len(lines) == 1, 'MISSING_OR_AMBIGUOUS_FIXTURE_OUTPUT')
    return json.loads(lines[0])

def load_oracle():
    spec = importlib.util.spec_from_file_location('accepted_recent_oracle', ROOT / 'recent-assert.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def mutation(original, form, target, marker, planfile):
    require(blob(original) == SOURCE_BLOB, 'INSTALLED_SOURCE_BLOB_MISMATCH')
    require(original.count(SEAM) == 1, 'MUTATION_SEAM_NOT_UNIQUE')
    require(type(form) is int and form > 0, 'INVALID_FORM')
    field_id = str(oracle_field_id(target['field_id']))
    field_literals = ','.join(repr(v) for v in PRODUCER_FIELD_IDS)
    require(type(target['entry_id']) is int and target['entry_id'] > 0 and type(target['size']) is int and target['size'] >= 0, 'INVALID_TARGET_IDENTITY')
    require(re.fullmatch(r'[a-zA-Z0-9_-]+\.txt', target['member_name']), 'INVALID_TARGET_NAME')
    require(re.fullmatch(r'[a-f0-9]{64}', target['sha256']), 'INVALID_TARGET_HASH')
    for p in (marker, planfile):
        require(re.fullmatch(r'/tmp/brc-lab/nc02/[a-zA-Z0-9_.-]+', str(p)), 'UNSAFE_LAB_PATH')
    # Test-only disposable installed file; never write the repository source.
    php = f'''        if ($form === {form} && $n === 50 && is_file('{marker}')) {{
            if (get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080') {{
                throw new RuntimeException('NC02 laboratory guard');
            }}
            $nc02_before = []; $nc02_after = []; $nc02_bad = []; $nc02_hits = 0;
            foreach ($plan as $nc02_item) {{
                if (!isset($nc02_item['field_id']) || !in_array($nc02_item['field_id'], [{field_literals}], true)) {{
                    throw new RuntimeException('NC02 invalid Plan field_id');
                }}
                $nc02_record = array_intersect_key($nc02_item, array_flip(['entry_id','field_id','name','size','sha256']));
                $nc02_before[] = $nc02_record;
                if ($nc02_item['name'] === '{target['member_name']}' &&
                    $nc02_item['entry_id'] === {int(target['entry_id'])} &&
                    $nc02_item['field_id'] === '{field_id}' &&
                    $nc02_item['size'] === {int(target['size'])} &&
                    $nc02_item['sha256'] === '{target['sha256']}') {{ ++$nc02_hits; continue; }}
                $nc02_bad[] = $nc02_item; $nc02_after[] = $nc02_record;
            }}
            if ($nc02_hits !== 1 || !$nc02_bad) {{ throw new RuntimeException('NC02 target mismatch'); }}
            $nc02_line = wp_json_encode(['ids'=>$ids,'before'=>$nc02_before,'after'=>$nc02_after]);
            if (!is_string($nc02_line) || file_put_contents('{planfile}', $nc02_line . "\\n", FILE_APPEND | LOCK_EX) === false) {{
                throw new RuntimeException('NC02 evidence write failure');
            }}
            $plan = $nc02_bad;
        }}
'''.encode()
    return original.replace(SEAM, php + SEAM)

def member_tuple(r, namekey):
    require(type(r['size']) is int and r['size'] >= 0, 'INVALID_PLAN_SIZE')
    require(isinstance(r[namekey], str) and re.fullmatch(r'[a-zA-Z0-9_-]+\.txt', r[namekey]) is not None,
            'INVALID_PLAN_NAME')
    require(isinstance(r['sha256'], str) and re.fullmatch(r'[a-f0-9]{64}', r['sha256']) is not None,
            'INVALID_PLAN_DIGEST')
    return (r[namekey], r['size'], r['sha256'])


def occurrence_key(r, producer):
    require(type(r['entry_id']) is int and r['entry_id'] > 0, 'INVALID_PLAN_ENTRY_ID')
    field = producer_field_id(r['field_id']) if producer else oracle_field_id(r['field_id'])
    return (r['entry_id'], field, *member_tuple(r, 'name' if producer else 'member_name'))

def reconcile(plans, ids, expected, target, archive):
    require(len(plans) >= 3, 'NC02_MISSING_PREVIEW_DOWNLOAD_RECHECK_PLAN')
    good = collections.Counter(member_tuple(r, 'member_name') for r in expected)
    missing = member_tuple(target, 'member_name')
    require(good[missing] == 1, 'NC02_TARGET_NOT_UNIQUE')
    bad = good.copy(); bad.subtract([missing]); bad += collections.Counter()
    expected_ids = collections.Counter(occurrence_key(r, False) for r in expected)
    target_key = occurrence_key(target, False)
    require(expected_ids[target_key] == 1, 'NC02_TARGET_NOT_UNIQUE')
    after_ids = expected_ids.copy(); after_ids.subtract([target_key]); after_ids += collections.Counter()
    for p in plans:
        require(type(p['ids']) is list and all(type(i) is int and i > 0 for i in p['ids']) and p['ids'] == ids, 'NC02_WRONG_ENTRY_WINDOW')
        require(collections.Counter(member_tuple(r, 'name') for r in p['before']) == good, 'NC02_UNMUTATED_PLAN_NOT_COMPLETE')
        require(collections.Counter(member_tuple(r, 'name') for r in p['after']) == bad, 'NC02_BAD_PLAN_NOT_EXACT_TARGET_REMOVAL')
        before_ids = collections.Counter(occurrence_key(r, True) for r in p['before'])
        require(before_ids == expected_ids, 'NC02_PLAN_OCCURRENCE_IDENTITY_MISMATCH')
        require(collections.Counter(occurrence_key(r, True) for r in p['after']) == after_ids,
                'NC02_BAD_PLAN_OCCURRENCE_IDENTITY_MISMATCH')
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None, 'NC02_INVALID_ZIP')
        members = collections.Counter()
        for i in z.infolist():
            require(not i.is_dir() and not i.flag_bits & 1 and re.fullmatch(r'[a-zA-Z0-9_-]+\.txt',i.filename), 'NC02_UNSAFE_MEMBER')
            data = z.read(i)
            members[(i.filename, len(data), sha(data))] += 1
    require(members == bad, 'NC02_ZIP_DOES_NOT_MATCH_BAD_PLAN')
    return {'full_count':sum(good.values()), 'bad_count':sum(bad.values()), 'plan_observations':len(plans), 'missing':list(missing)}

def snapshot_sources(root):
    require(root.is_dir() and root.resolve() == root, 'NC02_INVALID_ROOT')
    paths = sorted(root.glob('*.txt'))
    require(all(p.is_file() and not p.is_symlink() and p.parent==root for p in paths), 'NC02_UNSAFE_SOURCE_FILE')
    return {p.name:sha(p.read_bytes()) for p in paths}

def main(trace):
    env = dict(os.environ)
    require(env.get('GITHUB_ACTIONS') == 'true' and env.get('GITHUB_REPOSITORY') == 'rezahh107/GF-Bulk-Rename-Counter', 'REAL_CI_CONTEXT_REQUIRED')
    require(all(re.fullmatch(r'[1-9][0-9]*',env.get(k,'')) for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT')), 'RUN_ATTEMPT_REQUIRED')
    require(env.get('BRC_WP_PATH') == '/tmp/brc-wordpress' and env.get('BRC_LAB_DIR') == '/tmp/brc-lab' and env.get('BRC_BASE_URL') == 'http://127.0.0.1:8080', 'DISPOSABLE_LAB_LAYOUT_REQUIRED')
    require(env.get('BRC_NC02_DISPOSABLE') == '1', 'EXPLICIT_DISPOSABLE_LAB_GUARD_REQUIRED')
    head = git('rev-parse','HEAD'); tree = git('rev-parse','HEAD^{tree}')
    require(git('status','--porcelain','--untracked-files=no') == '', 'CHECKOUT_TRACKED_DIRTY')
    require(env.get('BRC_CANDIDATE_HEAD') == head, 'HEAD_BINDING_MISMATCH')
    require(git('rev-parse',f'{head}:{SOURCE}') == SOURCE_BLOB, 'PRODUCTION_BLOB_CHANGED')
    # A02 ancestry/path scope is historical attribution, not a permanent ban on
    # unrelated repository evolution. Admit only the exact intervention subject
    # and independently accepted Oracle pair; installed-package equality and
    # exact restoration remain mandatory below. Changed subjects need new review.
    for rel, expected_blob in {
        'includes/class-flat_zip_download.php':'88d330e452e1306f8fadc7d0f7746fd04dab571a',
        'tests/production-candidate/recent-assert.py':'5a6d6cab9e4b01467ea03246e1209b7d83919bb4',
        'tests/production-candidate/recent-evidence.php':'4ca61e85650a11b1d464067be985ad75f860202f',
    }.items():
        require(git('rev-parse',f'{head}:{rel}')==expected_blob,'PRODUCTION_BLOB_CHANGED')
    require(env.get('GITHUB_WORKFLOW')=='Native WordPress ZIP qualification' and env.get('GITHUB_JOB')=='authentic-zip' and env.get('GITHUB_EVENT_NAME') in ('pull_request','workflow_dispatch'),'REAL_CI_CONTEXT_REQUIRED')
    mainlab = Path(env['BRC_LAB_DIR'])
    require(mainlab.resolve()==mainlab and (mainlab/'reports').is_dir(), 'UNSAFE_LAB_PATH')
    trace.start(mainlab/'reports/nc02-execution.json',head,tree,env)
    require(call(['php','-r','echo PHP_VERSION;']).stdout == '8.2.35', 'PHP_PIN_MISMATCH')
    require(sha(Path('/tmp/brc-gravityforms.zip').read_bytes()) == GF_HASH, 'DEPENDENCY_PACKAGE_DIGEST_MISMATCH')
    # Re-admit the same distribution using the independently pinned file contract.
    acquisition = json.loads((Path(env['BRC_LAB_DIR'])/'bdfgf-admission.json').read_text())
    actual = json.loads(call([sys.executable, ROOT.parents[1]/'scripts/release/bdfgf_identity.py',
                              '/tmp/brc-bulk-download.zip']).stdout)
    require(actual == {k:v for k,v in acquisition.items() if k != 'repack_sha256'},
            'DEPENDENCY_PACKAGE_DIGEST_MISMATCH')
    wp_root = Path(env['BRC_WP_PATH']); mainlab = Path(env['BRC_LAB_DIR'])
    lab = mainlab / 'nc02'; lab.mkdir(mode=0o700); (lab/'reports').mkdir()
    shutil.copyfile(mainlab/'auth.cookies',lab/'auth.cookies'); (lab/'auth.cookies').chmod(0o600)
    wp = ['php',env['BRC_WP_CLI'],f'--path={wp_root}','--user=bootstrap_admin']
    require(call(wp+['core','version']).stdout.strip() == '6.8.3', 'WP_PIN_MISMATCH')
    require(call(wp+['option','get','blogname']).stdout.strip() == 'Synthetic BRC Lab', 'LAB_TITLE_MISMATCH')
    require(call(wp+['option','get','home']).stdout.strip() == env['BRC_BASE_URL'], 'LAB_HOME_MISMATCH')
    for slug, version in [('gravityforms','3.1.1.1'),('bulk-download-for-gravity-forms','4.2.0')]:
        require(call(wp+['plugin','get',slug,'--field=version']).stdout.strip() == version, 'PLUGIN_PIN_MISMATCH')
        require(call(wp+['plugin','get',slug,'--field=status']).stdout.strip() == 'active', 'PLUGIN_NOT_ACTIVE')
    # Query actual DB runtime, not the configured image label.
    db = call(wp+['eval','global $wpdb; echo $wpdb->get_var("SELECT VERSION()");']).stdout.strip()
    require(re.match(r'^11\.4\.8(?:[-+]|$)',db), 'MARIADB_PIN_MISMATCH')
    env['BRC_LAB_DIR'] = str(lab); os.environ.update(env)
    root = wp_root/'wp-content/uploads/gfbrc-recent-fixture'
    existing = snapshot_sources(root) if root.exists() else {}
    setup = fixture(wp,env,'setup')
    require(all(snapshot_sources(root).get(k)==v for k,v in existing.items()),'PRIOR_SYNTHETIC_SOURCE_CHANGED')
    env['BRC_TRUSTED_SOURCE_ROOT'] = str(root.resolve()); os.environ.update(env)
    oracle = load_oracle(); o,_ = oracle.read_evidence(lab,'authentic'); ids, expected = oracle.expected_occurrences(o,'50')
    require(len(ids)==50 and len(expected)==50 and len(o['main'])==501, 'NC02_INDEPENDENT_SUBJECT_INCOMPLETE')
    target = expected[-1]
    write_json(lab/'nc02-input.json',{'form':o['main_form_id'],'full_count':len(expected),'target':target})
    def state():
        s = tagged(call(wp+['eval-file',ROOT/'recent-nc02-state.php'],env).stdout,'NC02_STATE ')
        new = fixture(wp,env,'state')
        return {'gf':s,'new_state_sha':new['sha'],'sources':snapshot_sources(root)}
    before = state()
    plugin_root = wp_root/'wp-content/plugins/gf-bulk-rename-counter'
    target_zip = Path(env['BRC_TARGET_ZIP'])
    # The prior canonical build/validate step binds this ZIP to the actual checkout.
    # Independently compare every installed regular member to the exact package bytes.
    with zipfile.ZipFile(target_zip) as package:
        members={}
        for item in package.infolist():
            if item.is_dir(): continue
            prefix='gf-bulk-rename-counter/'
            require(item.filename.startswith(prefix),'UNEXPECTED_TARGET_ZIP_MEMBER')
            rel=item.filename[len(prefix):]
            require(rel and '..' not in Path(rel).parts and rel not in members,'UNSAFE_TARGET_ZIP_MEMBER')
            members[rel]=sha(package.read(item))
    def installed_snapshot():
        found={}
        for p in plugin_root.rglob('*'):
            require(not p.is_symlink(),'UNSAFE_INSTALLED_PATH')
            if p.is_file(): found[str(p.relative_to(plugin_root))]=sha(p.read_bytes())
        return found
    require(installed_snapshot()==members,'INSTALLED_PLUGIN_PACKAGE_MISMATCH')
    installed = wp_root/'wp-content/plugins/gf-bulk-rename-counter'/SOURCE
    require(installed.is_file() and installed.resolve()==installed,'INSTALLED_SOURCE_PATH_MISMATCH')
    original = installed.read_bytes(); require(blob(original)==SOURCE_BLOB and original==(Path.cwd()/SOURCE).read_bytes(),'INSTALLED_SOURCE_DIFFERS')
    trace.at('INSTRUMENTATION')
    marker = lab/'armed'; planfile = lab/'plans.jsonl'; changed = mutation(original,o['main_form_id'],target,marker,planfile)
    backup = lab/'original-source.php'
    with backup.open('xb') as f: f.write(original)
    backup.chmod(0o600)
    report = {'control':'NC02','head':head,'tree':tree,'run':env['GITHUB_RUN_ID'],'attempt':env['GITHUB_RUN_ATTEMPT'],
              'evidence_class':'AUTHENTIC_INTEGRATED_PENDING','status':'FAIL','form':o['main_form_id'],'target':target,
              'source_before_sha256':sha(original),'source_mutated_sha256':sha(changed),'source_git_blob':SOURCE_BLOB,'db_version':db,'target_package_sha256':sha(target_zip.read_bytes()),'installed_file_count':len(members),
              'expected_sha256':sha((lab/'recent-fixture.json').read_bytes()),'state_before':before}
    out = lab/'reports/nc02-result.json'; write_json(out,report)
    try:
        atomic_write(installed,changed); call(['php','-l',installed]); marker.touch(exist_ok=False)
        trace.at('BROWSER_BAD')
        call(['node',ROOT/'recent-nc02-browser.cjs','bad'],env)
        trace.at('PLAN_RECONCILIATION')
        archive = lab/'recent-50.zip'; checked = {'archive_sha256':sha(archive.read_bytes())}
        receipt = oracle.verify_browser_receipt(lab,'50',o,archive,checked,'authentic')
        plans = [json.loads(x) for x in planfile.read_text().splitlines()]
        report.update(reconcile(plans,ids,expected,target,archive)); report['bad_receipt']=receipt
        report['bad_archive']={'sha256':checked['archive_sha256'],'bytes':archive.stat().st_size}
        # Require specific defect, not merely a nonzero exit or a setup/receipt error.
        for flag in ([],['-O']):
            trace.at('ORACLE_OPTIMIZED' if flag else 'ORACLE_NORMAL')
            result = call([sys.executable,*flag,ROOT/'recent-assert.py',lab,'--labels','50','--mode','authentic'],env,allowed=(1,))
            failed = json.loads((lab/'reports/recent-oracle-50.json').read_text())
            require(failed.get('status')=='FAIL' and failed.get('reason','').startswith('OCCURRENCE_MISMATCH') and
                    target['member_name'] in failed['reason'] and 'extra={}' in failed['reason'], 'NC02_WRONG_ORACLE_REJECTION')
            report['optimized' if flag else 'normal']={'exit':result.returncode,'reason':failed['reason']}
        report['bad_phase_complete']=True
        write_json(out,report)
        archive.rename(lab/'nc02-bad.zip')
        (lab/'reports/recent-download-50.json').rename(lab/'reports/nc02-bad-receipt.json')
        (lab/'reports/recent-oracle-50.json').rename(lab/'reports/nc02-bad-oracle.json')
    except BaseException as exc:
        trace.failure(exc)
        report['failure_stage']=str(exc) if isinstance(exc,ControlError) else type(exc).__name__
        write_json(out,report)
        raise
    finally:
        trace.at('RESTORATION')
        marker.unlink(missing_ok=True)
        atomic_write(installed,original)
        require(installed.read_bytes()==backup.read_bytes() and blob(installed.read_bytes())==SOURCE_BLOB,'RESTORE_MISMATCH')
        call(['php','-l',installed]); report['restored_sha256']=sha(installed.read_bytes()); report['source_restored']=True
        write_json(out,report)
        after=state(); report['state_after']=after; write_json(out,report)
        require(after==before,'NC02_GF_SOURCE_OR_NEW_STATE_CHANGED')
    # A new real HTTP request after byte restoration is required to witness runtime recovery.
    trace.at('HEALTHY')
    call(['node',ROOT/'recent-nc02-browser.cjs','healthy'],env)
    healthy = call([sys.executable,ROOT/'recent-assert.py',lab,'--labels','50','--mode','authentic'],env)
    healthy_result=json.loads((lab/'reports/recent-oracle-50.json').read_text())
    require(healthy.returncode==0 and healthy_result.get('status')=='PASS' and healthy_result.get('evidence_class')=='AUTHENTIC_CHROMIUM' and healthy_result.get('observed_members')==len(expected),'NC02_HEALTHY_CONTROL_FAILED')
    require(state()==before,'NC02_POST_RESTORE_STATE_CHANGED')
    require(installed_snapshot()==members,'NC02_INSTALLED_TREE_RESTORE_MISMATCH')
    report.update(status='PASS',evidence_class='AUTHENTIC_INTEGRATED',healthy=healthy_result)
    write_json(out,report)
    trace.at('NC08')
    # NC08 is a separate, bounded lab-only real HTTP response discriminator.
    # It must not be confused with a genuine product rejection.
    mu = wp_root/'wp-content/mu-plugins/gfbrc-nc08-control.php'
    require(not mu.exists(),'NC08_EXISTING_MU_PLUGIN')
    hook = f"""<?php
add_action('wp_ajax_gfbrc_recent_prepare', static function () {{
    if (getenv('GITHUB_ACTIONS') !== 'true' || getenv('GITHUB_REPOSITORY') !== 'rezahh107/GF-Bulk-Rename-Counter' ||
        realpath(ABSPATH) !== '/tmp/brc-wordpress' || home_url() !== 'http://127.0.0.1:8080' ||
        get_bloginfo('name') !== 'Synthetic BRC Lab' || !function_exists('gfbrc_nc08_actor_facts') ||
        !gfbrc_nc08_actor_facts({o['main_form_id']})['actor_ok'] ||
        !is_string($_POST['_wpnonce'] ?? null) ||
        !wp_verify_nonce(wp_unslash($_POST['_wpnonce']), 'gfbrc_independent_flat_zip_' . {o['main_form_id']}) ||
        ($_SERVER['HTTP_X_BRC_NC08'] ?? '') !== 'synthetic-control' ||
        ($_POST['form_id'] ?? '') !== '{o['main_form_id']}' || ($_POST['recent_n'] ?? '') !== '501') {{ return; }}
    $request = $_SERVER['HTTP_X_BRC_NC08_REQUEST'] ?? '';
    if (($_SERVER['HTTP_X_BRC_NC08_PHASE'] ?? '') !== 'fault' || !preg_match('/\\A[a-f0-9]{{32}}\\z/D', $request)) {{ return; }}
    header('X-BRC-NC08-Injected: ' . $request);
    wp_send_json_error(['message'=>'Invalid Recent N request'], 500);
}}, -1000);
""".encode()
    report['nc08_instrumentation_sha256']=sha(hook); write_json(out,report)
    try:
        with mu.open('xb') as f: f.write(hook)
        call(['php','-l',mu])
        call(['node',ROOT/'recent-nc02-browser.cjs','nc08'],env)
    finally:
        mu.unlink(missing_ok=True)
    trace.at('FINAL_PRESERVATION')
    require(not mu.exists() and state()==before and installed_snapshot()==members,'NC08_RESTORE_STATE_CHANGED')
    report['nc08'] = json.loads((lab/'reports/nc08-result.json').read_text())
    write_json(out,report)
    (lab/'auth.cookies').unlink()
    backup.unlink()
    trace.success()
    print('PASS_NC02_AUTHENTIC_REJECTION_AND_RESTORATION')

if __name__ == '__main__':
    trace = PhaseWitness()
    try: main(trace)
    except (Exception, KeyboardInterrupt) as exc:
        trace.failure(exc)
        # Do not print arbitrary subprocess/HTTP/credential material to public logs.
        print('NC02_FAILED',file=sys.stderr)
        sys.exit(1)
