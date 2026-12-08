"""Real published v2.3.2 -> candidate update, only in the pinned synthetic WP lab."""
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.parse
import zipfile

from new_lifecycle_oracle import assert_expected, assert_preserved, need

lab = Path(os.environ['BRC_LAB_DIR'])
wp_path = Path(os.environ['BRC_WP_PATH'])
need(lab == Path('/tmp/brc-lab') and wp_path == Path('/tmp/brc-wordpress') and
     os.environ.get('GITHUB_WORKFLOW') == 'Native WordPress ZIP qualification',
     'disposable lifecycle environment required')
wp_command = [os.environ['BRC_PHP_BIN'], os.environ['BRC_WP_CLI'], '--path='+str(wp_path), '--user=bootstrap_admin', '--quiet']
fixture = Path(__file__).with_name('new-mutate.php')
snapshot_path = lab/'new-lifecycle-expected.json'


def cli(*args, env=None):
    result = subprocess.run(wp_command+list(args), env=env, capture_output=True, text=True, timeout=120)
    need(result.returncode == 0, 'lifecycle WP-CLI failed: '+args[0])
    return result.stdout


def mutate(action):
    out = cli('eval-file', str(fixture), env={**os.environ,'BRC_NEW_LIFECYCLE':'1','BRC_NEW_ACTION':action})
    marker = 'GFBRC_NEW_MUTATION '
    rows = [line[len(marker):] for line in out.splitlines() if line.startswith(marker)]
    need(len(rows)==1, 'lifecycle fixture witness missing: '+action)
    return json.loads(rows[0])


def state():
    pending = mutate('read_pending')
    coverage = mutate('read_coverage')
    return {'coverage':coverage['state'],'pending':pending['state'],
            'base_matches_coverage':pending.get('base_matches_coverage')}


need(cli('option','get','blogname').strip()=='Synthetic BRC Lab' and
     cli('option','get','home').strip()=='http://127.0.0.1:8080', 'wrong disposable WP site')

if sys.argv[1:] == ['--preserve']:
    expected = json.loads(snapshot_path.read_text())
    assert_preserved(expected, state())
    print('PASS_LIFECYCLE_SEMANTIC_STATE_PRESERVATION')
    sys.exit(0)

need(len(sys.argv)==2, 'expected old public ZIP')
old_zip = Path(sys.argv[1])
target_zip = Path(os.environ['BRC_TARGET_ZIP'])
need(old_zip == lab/'published-2.3.2.zip' and target_zip.parent == lab/'target-package', 'wrong lifecycle package paths')
target_version = os.environ['BRC_TARGET_VERSION']
subject = 'gf-bulk-rename-counter/includes/class-new_download.php'


def install(archive, version):
    with zipfile.ZipFile(archive) as package:
        expected = hashlib.sha256(package.read(subject)).hexdigest()
    cli('plugin','install',str(archive),'--force','--activate')
    need(cli('plugin','get','gf-bulk-rename-counter','--field=version').strip()==version,
         'wrong installed lifecycle version')
    need(hashlib.sha256((wp_path/'wp-content/plugins'/subject).read_bytes()).hexdigest()==expected,
         'installed lifecycle source differs from exact package')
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
        need(response.getheader('X-GFBRC-Lifecycle-Version')==runtime[0] and
             response.getheader('X-GFBRC-Lifecycle-Source')==runtime[1],
             'wrong lifecycle runtime consumer: '+action)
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
    old_runtime=install(old_zip,'2.3.2')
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

    runtime=install(target_zip,target_version)
    candidate_installed=True
    after=checked_state(pending_op,rev=1,known=[a,b],covered=[a],status='ready',
                        ids=[c,d],all_ids=[a,b,c,d],receipt=old_receipt)
    assert_preserved(before,after)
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
    snapshot_path.write_text(json.dumps(final,sort_keys=True))
    snapshot_path.chmod(0o600)
    print('PASS_CANDIDATE_ONLY_NEW_ELIGIBLE_ENTRY_AND_ORIGINAL_UPLOADS_PRESERVED')
finally:
    if not candidate_installed:
        install(target_zip,target_version)
    if auth_created:
        mutate('cleanup_auth')
