"""Published 2.3.2 and latest public 2.4.0 -> exact candidate, disposable WP lab."""
import ast
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback
import urllib.parse
import zipfile

from new_lifecycle_oracle import assert_expected, assert_preserved, assert_preserved_forms, coverage, pending, need
from lifecycle_runtime_boundary import synchronize_http_cache, runtime_field

lab = Path(os.environ['BRC_LAB_DIR'])
wp_path = Path(os.environ['BRC_WP_PATH'])
need(lab == Path('/tmp/brc-lab') and wp_path == Path('/tmp/brc-wordpress') and
     os.environ.get('GITHUB_WORKFLOW') == 'Native WordPress ZIP qualification',
     'disposable lifecycle environment required')
wp_command = [os.environ['BRC_PHP_BIN'], os.environ['BRC_WP_CLI'], '--path='+str(wp_path), '--user=bootstrap_admin', '--quiet']
fixture = Path(__file__).with_name('new-mutate.php')
snapshot_path = lab/'new-lifecycle-expected.json'
subject = 'gf-bulk-rename-counter/includes/class-new_download.php'
with zipfile.ZipFile(os.environ['BRC_TARGET_ZIP']) as package:
    expected_raw_runtime = (os.environ['BRC_TARGET_VERSION'], hashlib.sha256(package.read(subject)).hexdigest())

# This report is surfaced by the existing lifecycle step's ERR trap. Only
# fixed source predicates, bounded counts/booleans and source locations are
# emitted; no raw subprocess output, state, paths, tokens or receipts.
def safe_event(case, **fields):
    with (lab/'lifecycle-semantic-safe.jsonl').open('a') as out:
        out.write(json.dumps({'case':case, **fields},sort_keys=True)+'\n')


def failure_witness(exc, phase):
    sources={Path(__file__).resolve():'DRIVER',
             Path(__file__).with_name('new_lifecycle_oracle.py').resolve():'ORACLE'}
    fixed=set()
    for path in sources:
        for node in ast.walk(ast.parse(path.read_text())):
            if (isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and
                node.func.id=='need' and len(node.args)==2 and
                isinstance(node.args[1],ast.Constant) and isinstance(node.args[1].value,str)):
                fixed.add(node.args[1].value)
    frames=[{'file':sources[Path(f.filename).resolve()],'line':f.lineno}
            for f in traceback.extract_tb(exc.__traceback__)
            if Path(f.filename).resolve() in sources]
    kind=type(exc).__name__
    if kind not in ('AssertionError','RuntimeError','KeyError','ValueError','TypeError',
                    'FileNotFoundError','PermissionError','TimeoutExpired','JSONDecodeError',
                    'OSError','BadZipFile'):
        kind='OtherError'
    # Exception arguments can be sensitive; match only a fixed assertion.
    reason=str(exc) if str(exc) in fixed else 'UNCLASSIFIED'
    safe_event('lifecycle_failure',phase=phase,exception_type=kind,
               predicate=reason,frames=frames[-6:])


def safe_excepthook(kind, exc, tb):
    failure_witness(exc,'UNHANDLED')
    sys.__excepthook__(kind,exc,tb) # existing private log and exit retained


sys.excepthook=safe_excepthook


def cli(*args, env=None):
    result = subprocess.run(wp_command+list(args), env=env, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        fixed_php={
            'Disposable lifecycle witness required':'WITNESS_CONTEXT',
            'Wrong lifecycle witness form':'WRONG_FORM',
            'Missing lifecycle history':'MISSING_HISTORY',
            'Invalid lifecycle state or operation identity':'INVALID_STATE',
            'Invalid fixture table':'INVALID_TABLE',
            'Incomplete lifecycle Entry inventory':'INCOMPLETE_ENTRIES',
            'Wrong lifecycle Entry identity':'WRONG_ENTRY',
            'Disposable authentic lifecycle lab required':'LIFECYCLE_CONTEXT',
            'Lifecycle fixture identity changed':'FIXTURE_IDENTITY',
            'NEW fixture identity changed':'FIXTURE_IDENTITY',
            'Wrong lifecycle witness scope':'WRONG_SCOPE',
            'Lifecycle raw state exceeds consumer storage bound':'RAW_BOUND',
            'Expected NEW state consumer unavailable':'RAW_CONSUMER_UNAVAILABLE',
            'NEW consumer storage contract changed':'RAW_CONTRACT_CHANGED',
        }
        reason=next((v for k,v in fixed_php.items() if k in result.stderr),'UNCLASSIFIED')
        command=args[0] if args[0] in ('eval-file','plugin','option') else 'OTHER'
        safe_event('lifecycle_cli_failure',command=command,exit=result.returncode,reason=reason)
    need(result.returncode == 0, 'lifecycle WP-CLI failed: '+args[0])
    return result.stdout


def mutate(action, lifecycle=True):
    out = cli('eval-file', str(fixture), env={**os.environ,'BRC_NEW_LIFECYCLE':'1' if lifecycle else '0','BRC_NEW_FIXTURE':'upgrade' if lifecycle else 'browser','BRC_NEW_ACTION':action})
    marker = 'GFBRC_NEW_MUTATION '
    rows = [line[len(marker):] for line in out.splitlines() if line.startswith(marker)]
    need(len(rows)==1, 'lifecycle fixture witness missing: '+action)
    return json.loads(rows[0])


def state(lifecycle=True):
    snapshot = mutate('read_lifecycle_snapshot', lifecycle)['snapshot']
    witness = snapshot['raw_state_contract']
    need(witness.get('limit_bytes')==1048576 and all(
        type(witness.get(key)) is int and 0 < witness[key] <= 1048576
        for key in ('coverage_bytes','pending_bytes')), 'raw state bound witness missing or invalid')
    if expected_raw_runtime is None:
        need(witness.get('consumer')=='NOT_APPLICABLE', 'unexpected NEW consumer in inactive/pre-NEW phase')
    else:
        need(witness.get('consumer')=='PASS' and
             witness.get('boundary_control')=='EXACT_ACCEPT_PLUS_ONE_REJECT' and
             (witness.get('version'),witness.get('source_sha256'))==expected_raw_runtime,
             'actual loaded raw-state consumer or boundary witness differs')
    safe_event('raw_state_contract',fixture='upgrade' if lifecycle else 'browser',
               form=snapshot['form'],**witness)
    return snapshot


def states():
    return {'browser':state(False), 'upgrade':state()}


def browser_expected(snapshot):
    expected=json.loads((lab/'new-browser-lifecycle-expected.json').read_text())
    c=snapshot['coverage']; p=snapshot['pending']
    # Record each comparison independently before the unchanged strict oracle.
    rev, known, covered=coverage(c)
    binding_before=pending(p)
    safe_event('browser_baseline_comparison',revision=rev,
        known_count=len(known),covered_count=len(covered),entry_count=len(snapshot['entry_ids']),
        revision_matches=rev==expected['rev'],
        known_matches=known==frozenset(expected['known']),
        covered_matches=covered==frozenset(expected['covered']),
        pending_ids_match=binding_before[5]==tuple(expected['ids']),
        pending_all_match=binding_before[6]==frozenset(expected['all_ids']),
        status_matches=binding_before[0]==expected['status'],
        receipt_matches=binding_before[-1]==expected['receipt'],
        entry_ids_match=snapshot['entry_ids']==expected['entry_ids'],
        form_matches=snapshot['form']==expected['form'],
        operation_matches=binding_before[1]==expected['id_hash'],
        user_matches=binding_before[2]==expected['user'],
        pending_form_matches=binding_before[3]==expected['form'],
        counts_match=binding_before[7:10]==(1,0,False))
    binding=assert_expected(snapshot, **{k:expected[k] for k in ('rev','known','covered','status','ids','all_ids','receipt')})
    need(snapshot['form']==expected['form'] and snapshot['entry_ids']==expected['entry_ids'] and
         binding[1]==expected['id_hash'] and binding[2]==expected['user'] and binding[3]==expected['form'] and
         binding[7:10]==(1,0,False),'browser lifecycle independent identity/owner/occurrence mismatch')
    return snapshot


def preserved_browser(before):
    after=browser_expected(state(False))
    need(before['form']==after['form'] and before['entry_sha256']==after['entry_sha256'], 'browser Entry identity changed')
    assert_preserved(before,after)
    return after


def publish_summary(label, snapshots):
    # Public-safe counts and digests of synthetic identity sets only. Never
    # export operation tokens, receipt hashes, raw state or upload paths.
    rows=[]
    for role, snapshot in snapshots.items():
        rev, known, covered=coverage(snapshot['coverage'])
        p=pending(snapshot['pending'])
        rows.append({'fixture':role,'form':snapshot['form'],'revision':rev,
            'known_count':len(known),'covered_count':len(covered),'status':p[0],
            'selected_count':len(p[5]),'all_count':len(p[6]),'files':p[7],
            'known_identity_sha256':hashlib.sha256(json.dumps(sorted(known)).encode()).hexdigest(),
            'covered_identity_sha256':hashlib.sha256(json.dumps(sorted(covered)).encode()).hexdigest(),
            'base_matches_coverage':snapshot['base_matches_coverage'],
            'raw_state_contract':snapshot['raw_state_contract']})
    with (lab/'lifecycle-semantic-safe.jsonl').open('a') as out:
        out.write(json.dumps({'case':label,'fixtures':rows},sort_keys=True)+'\n')


def verify_sources():
    sources=json.loads((lab/'manifest.json').read_text())['scenarios']
    for item in [sources['single']['uploads'][0],sources['shared']['uploads'][0]]:
        data=Path(item['path']).read_bytes()
        need(len(data)==item['size'] and hashlib.sha256(data).hexdigest()==item['sha256'],'original lifecycle upload changed')


need(cli('option','get','blogname').strip()=='Synthetic BRC Lab' and
     cli('option','get','home').strip()=='http://127.0.0.1:8080', 'wrong disposable WP site')

if sys.argv[1:] == ['--preserve']:
    if os.environ.get('GFBRC_LIFECYCLE_PHASE') in ('deactivated','rolled_back'):
        expected_raw_runtime = None
    expected = json.loads(snapshot_path.read_text())
    current=states()
    browser_expected(current['browser'])
    assert_preserved_forms(expected,current)
    verify_sources()
    publish_summary(os.environ.get('GFBRC_LIFECYCLE_PHASE','preserve'),current)
    print('PASS_LIFECYCLE_TWO_FORM_SEMANTIC_STATE_PRESERVATION')
    sys.exit(0)

need(len(sys.argv)==3, 'expected both pinned public ZIPs')
old_zip, latest_zip = map(Path,sys.argv[1:])
target_zip = Path(os.environ['BRC_TARGET_ZIP'])
need(old_zip == lab/'published-2.3.2.zip' and latest_zip == lab/'published-2.4.0.zip' and target_zip.parent == lab/'target-package', 'wrong lifecycle package paths')
need(hashlib.sha256(old_zip.read_bytes()).hexdigest()=='3908e30c9e137bc502f3c22e12865ecdb48edd05fdbd46f1f584771e0e61406a' and
     hashlib.sha256(latest_zip.read_bytes()).hexdigest()=='9a7017689562ae17e2934494e3bc581ad2a3c50811447b4d2d264e5846735648' and
     hashlib.sha256(target_zip.read_bytes()).hexdigest()!=hashlib.sha256(latest_zip.read_bytes()).hexdigest(), 'published/candidate package identity')
target_version = os.environ['BRC_TARGET_VERSION']
known_runtimes = {'CANDIDATE': expected_raw_runtime}
def install(archive, version):
    global expected_raw_runtime
    with zipfile.ZipFile(archive) as package:
        expected = hashlib.sha256(package.read(subject)).hexdigest()
    label = 'OLD_PUBLIC' if archive==old_zip else 'LATEST_PUBLIC' if archive==latest_zip else 'CANDIDATE'
    safe_event('lifecycle_install_start',package=label)
    cli('plugin','install',str(archive),'--force','--activate')
    need(cli('plugin','get','gf-bulk-rename-counter','--field=version').strip()==version,
         'wrong installed lifecycle version')
    php_files = []
    with zipfile.ZipFile(archive) as package:
        for item in package.infolist():
            if item.is_dir():
                continue
            p=wp_path/'wp-content/plugins'/item.filename
            need(p.resolve().is_relative_to(wp_path/'wp-content/plugins/gf-bulk-rename-counter') and
                 p.is_file() and p.read_bytes()==package.read(item),'installed lifecycle package differs')
            if item.filename.endswith('.php'):
                php_files.append(item.filename)
    need(hashlib.sha256((wp_path/'wp-content/plugins'/subject).read_bytes()).hexdigest()==expected,
         'installed lifecycle source differs from exact package')
    with (lab/'lifecycle-semantic-safe.jsonl').open('a') as out:
        out.write(json.dumps({'case':'installed_exact_package','version':version,'package_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'new_source_sha256':expected},sort_keys=True)+'\n')
    # WP-CLI and the HTTP worker have distinct opcode caches. Establish the
    # verified package as the HTTP test subject before any lifecycle operation.
    known_runtimes[label] = (version, expected)
    cache_receipt = synchronize_http_cache(wp_path, php_files)
    safe_event('lifecycle_http_cache_sync', package=label, **cache_receipt)
    expected_raw_runtime = (version, expected)
    return version, expected


def request(action, runtime, **extra):
    connection = http.client.HTTPConnection('127.0.0.1',8080,timeout=60)
    body = urllib.parse.urlencode({'action':'gfbrc_new_'+action,'form_id':auth['form'],
                                  '_wpnonce':auth['nonce'],**extra}).encode()
    try:
        connection.request('POST','/wp-admin/admin-ajax.php',body,{
            'Cookie':auth['cookie'],'Content-Type':'application/x-www-form-urlencoded','Connection':'close'})
        response = connection.getresponse()
        need(response.status==200,'lifecycle HTTP request rejected: '+action)
        observed_version = response.getheader('X-GFBRC-Lifecycle-Version')
        observed_source = response.getheader('X-GFBRC-Lifecycle-Source')
        safe_event('lifecycle_http_identity', action=action, expected_version=runtime[0],
                   version=runtime_field(observed_version,runtime,0,known_runtimes),
                   source=runtime_field(observed_source,runtime,1,known_runtimes))
        need(observed_version==runtime[0] and observed_source==runtime[1],
             'wrong lifecycle runtime consumer')
        payload = response.read()
        if action=='download':
            need(response.getheader('Content-Type')=='application/zip','lifecycle download not ZIP')
            sha = hashlib.sha256(payload).hexdigest()
            need(sha==response.getheader('X-GFBRC-ZIP-SHA256') and
                 len(payload)==int(response.getheader('Content-Length')), 'lifecycle response receipt mismatch')
            return payload,sha
        decoded = json.loads(payload)
        need(decoded.get('success') is True and isinstance(decoded.get('data'),dict),'lifecycle invalid JSON')
        return decoded['data']
    finally:
        connection.close()


def prepare(runtime, entries, files, zero_entries):
    p=request('prepare',runtime)
    need(p.get('entries')==entries and p.get('files')==files and p.get('zero_entries')==zero_entries and
         isinstance(p.get('op'),str) and len(p['op'])==32, 'lifecycle selection differs from known fixture')
    return p['op']


def download(runtime, operation, name, original):
    payload, sha = request('download',runtime,operation=operation)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        need(archive.namelist()==[name] and archive.read(name)==original,'lifecycle ZIP name/source mismatch')
    return sha


def ack(runtime, operation, receipt, count):
    a=request('ack',runtime,operation=operation,confirmed='yes',zero_reviewed='no',sha256=receipt)
    need(a.get('result')=='acknowledged' and a.get('covered')==count,'lifecycle valid ACK failed')


def checked_state(operation, **expected):
    s=state()
    binding=assert_expected(s,**expected)
    need(binding[1]==hashlib.sha256(operation.encode()).hexdigest() and
         binding[2]==auth['user'] and binding[3]==auth['form'],'lifecycle operation/owner binding')
    return s


def original(upload):
    data=Path(upload['path']).read_bytes()
    need(len(data)==upload['size'] and hashlib.sha256(data).hexdigest()==upload['sha256'],
         'independent fixture source drift')
    return data


manifest=json.loads((lab/'manifest.json').read_text())['scenarios']
source_a=manifest['single']['uploads'][0]
source_c=manifest['shared']['uploads'][0]
bytes_a,bytes_c=original(source_a),original(source_c)
need(bytes_a!=bytes_c,'distinct lifecycle source fixtures required')
candidate_installed=False
auth_created=False
try:
    safe_event('lifecycle_boundary',phase='BROWSER_BASELINE')
    browser_baseline=browser_expected(state(False))
    safe_event('lifecycle_boundary',phase='ORIGINAL_SOURCES')
    verify_sources()
    safe_event('lifecycle_boundary',phase='OLD_PUBLIC_INSTALL')
    old_runtime=install(old_zip,'2.3.2')
    preserved_browser(browser_baseline)
    s=mutate('setup_lifecycle')
    need(s.get('entries')==1 and s.get('files')==1 and len(s['entry_ids'])==1,'wrong old lifecycle fixture')
    a=s['entry_ids'][0]
    b=mutate('mark_old_inactive')['id']
    mutate('create_auth')
    auth_created=True
    auth=json.loads((lab/'new-lifecycle-private.json').read_text())
    need(auth['form']==s['form'],'wrong lifecycle authentication form')

    op=prepare(old_runtime,1,1,0)
    first_sha=download(old_runtime,op,'d125.jpg',bytes_a)
    checked_state(op,rev=0,known=[],covered=[],status='ready',ids=[a],all_ids=[a,b],receipt=first_sha)
    ack(old_runtime,op,first_sha,1)
    checked_state(op,rev=1,known=[a,b],covered=[a],status='acknowledged',
                  ids=[a],all_ids=[a,b],receipt=first_sha)
    print('PASS_PUBLISHED_2_3_2_GENUINE_HISTORY_ACK_WITH_KNOWN_INACTIVE')

    need(mutate('restore_old_with_upload')['id']==b,'historical reactivation changed identity')
    created=mutate('add_backdated')
    need(created.get('backdated') is True,'backdated Entry fixture did not persist')
    c=created['id']
    d=mutate('add_zero')['id']
    need(len({a,b,c,d})==4,'distinct lifecycle identities required')
    pending_op=prepare(old_runtime,2,1,1)
    old_receipt=download(old_runtime,pending_op,'d222.jpg',bytes_c)
    before=checked_state(pending_op,rev=1,known=[a,b],covered=[a],status='ready',
                         ids=[c,d],all_ids=[a,b,c,d],receipt=old_receipt)
    need(before['pending']['files']==1 and before['pending']['zero_entries']==1,'old pending counts')
    print('PASS_PUBLISHED_2_3_2_GENUINE_PENDING_WITH_RECEIPT')

    prior={'browser':preserved_browser(browser_baseline),'upgrade':before}
    publish_summary('published_2_3_2_before',prior)
    runtime=install(target_zip,target_version)
    candidate_installed=True
    after=checked_state(pending_op,rev=1,known=[a,b],covered=[a],status='ready',
                        ids=[c,d],all_ids=[a,b,c,d],receipt=old_receipt)
    upgraded={'browser':preserved_browser(browser_baseline),'upgrade':after}
    assert_preserved_forms(prior,upgraded)
    publish_summary('published_2_3_2_to_candidate',upgraded)
    print('PASS_ACTUAL_UPGRADE_NORMALIZED_HISTORY_AND_PENDING_RECEIPT')
    # No new prepare/download may overwrite the old ready generation before this ACK.
    ack(runtime,pending_op,old_receipt,2)
    checked_state(pending_op,rev=2,known=[a,b,c,d],covered=[a,c,d],status='acknowledged',
                  ids=[c,d],all_ids=[a,b,c,d],receipt=old_receipt)
    print('PASS_CANDIDATE_ACCEPTS_VALID_PREUPGRADE_ACK_EXACT_IDENTITIES')

    e=mutate('add_fresh')['id']
    need(e not in {a,b,c,d},'fresh lifecycle identity missing')
    fresh=prepare(runtime,1,1,0)
    fresh_sha=download(runtime,fresh,'d333.jpg',bytes_a)
    final=checked_state(fresh,rev=2,known=[a,b,c,d],covered=[a,c,d],status='ready',
                        ids=[e],all_ids=[a,b,c,d,e],receipt=fresh_sha)
    need(original(source_a)==bytes_a and original(source_c)==bytes_c,'lifecycle changed original uploads')
    # Exercise the actual latest published package, not a renamed candidate.
    # Replacing an equal version is a forced package installation in this lab.
    prior={'browser':preserved_browser(browser_baseline),'upgrade':final}
    candidate_installed=False
    latest_runtime=install(latest_zip,'2.4.0')
    assert_preserved_forms(prior,states())
    latest_op=prepare(latest_runtime,1,1,0)
    latest_receipt=download(latest_runtime,latest_op,'d333.jpg',bytes_a)
    latest_before=checked_state(latest_op,rev=2,known=[a,b,c,d],covered=[a,c,d],status='ready',
                               ids=[e],all_ids=[a,b,c,d,e],receipt=latest_receipt)
    prior={'browser':preserved_browser(browser_baseline),'upgrade':latest_before}
    publish_summary('published_2_4_0_before',prior)
    runtime=install(target_zip,target_version)
    candidate_installed=True
    latest_after=checked_state(latest_op,rev=2,known=[a,b,c,d],covered=[a,c,d],status='ready',
                              ids=[e],all_ids=[a,b,c,d,e],receipt=latest_receipt)
    assert_preserved_forms(prior,{'browser':preserved_browser(browser_baseline),'upgrade':latest_after})
    publish_summary('published_2_4_0_to_candidate',states())
    ack(runtime,latest_op,latest_receipt,1)
    checked_state(latest_op,rev=3,known=[a,b,c,d,e],covered=[a,c,d,e],status='acknowledged',
                  ids=[e],all_ids=[a,b,c,d,e],receipt=latest_receipt)
    next_id=mutate('add_fresh')['id']
    need(next_id not in {a,b,c,d,e},'latest transition fresh Entry identity')
    next_op=prepare(runtime,1,1,0)
    next_receipt=download(runtime,next_op,'d333.jpg',bytes_a)
    final=checked_state(next_op,rev=3,known=[a,b,c,d,e],covered=[a,c,d,e],status='ready',
                        ids=[next_id],all_ids=[a,b,c,d,e,next_id],receipt=next_receipt)
    final_forms={'browser':preserved_browser(browser_baseline),'upgrade':final}
    verify_sources()
    publish_summary('latest_receipt_ack_and_next_creation',final_forms)
    snapshot_path.write_text(json.dumps(final_forms,sort_keys=True))
    snapshot_path.chmod(0o600)
    print('PASS_CANDIDATE_ONLY_NEW_ELIGIBLE_ENTRY_AND_ORIGINAL_UPLOADS_PRESERVED')
except Exception as exc:
    failure_witness(exc,'BEFORE_CLEANUP')
    raise
finally:
    if not candidate_installed:
        install(target_zip,target_version)
    if auth_created:
        mutate('cleanup_auth')
