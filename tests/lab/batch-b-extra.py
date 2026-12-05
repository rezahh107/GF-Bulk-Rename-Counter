"""Supplemental exact-product controls; no product source is committed here."""
import concurrent.futures, hashlib, http.client, io, json, os, pathlib, signal, socket, struct, subprocess, time, urllib.parse, zipfile

lab=pathlib.Path(os.environ['BRC_LAB_DIR'])
wp=pathlib.Path(os.environ['BRC_WP_PATH'])
assert lab==pathlib.Path('/tmp/brc-lab') and wp==pathlib.Path('/tmp/brc-wordpress')
cfg=json.loads((lab/'batch-b-extra-private.json').read_text())
fixture=pathlib.Path('tests/lab/scenario.php')
cli=['php',os.environ['BRC_WP_CLI'],'--path='+str(wp),'--quiet','--user=bootstrap_admin']
option='gf_bulk_rename_options'
results=[]
def need(ok,why):
    if not ok: raise AssertionError(why)
def run(*args,phase=None):
    env=os.environ.copy()
    if phase: env['BRC_BATCH_PHASE']=phase
    p=subprocess.run(cli+list(args),env=env,capture_output=True,text=True,timeout=60)
    need(p.returncode==0,'WP CLI command failed')
    return p.stdout
def change(field):
    value={'form_id':0,'counter_field_id':field}
    run('option','update',option,json.dumps(value),'--format=json')
    observed=json.loads(run('eval','global $wpdb; echo wp_json_encode(maybe_unserialize($wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name=%s","gf_bulk_rename_options"))));'))
    need(observed==value,'independent DB read')
def temps():
    return set(pathlib.Path(cfg['temp']).glob('gfbrc-independent-flat*'))
def req(port,route,fields=None,case=None):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=80)
    headers={'Host':'127.0.0.1:8080','Cookie':cfg['cookie'],'Connection':'close'}
    if case: headers['X-GFBRC-Batch-Case']=case
    try:
        if fields is None: c.request('GET',route,headers=headers)
        else:
            headers['Content-Type']='application/x-www-form-urlencoded'
            c.request('POST',route,urllib.parse.urlencode(fields).encode(),headers)
        r=c.getresponse()
        return r.status,dict((k.lower(),v) for k,v in r.getheaders()),r.read()
    finally: c.close()
def state():
    return json.loads(run('eval-file',str(fixture),phase='state'))
def prepare(mode):
    action={'RECENT':'gfbrc_recent_prepare','ALL':'gfbrc_all_prepare','NEW':'gfbrc_new_prepare'}[mode]
    f={'action':action,'form_id':cfg['form'],'_wpnonce':cfg['new_nonce'] if mode=='NEW' else cfg['flat_nonce']}
    if mode=='RECENT': f['recent_n']=50
    status,headers,body=req(8080,'/wp-admin/admin-ajax.php',f)
    data=json.loads(body)
    need(status==200 and data.get('success') and data['data']['entries']==1 and data['data']['files']==1,'prepare failed')
    p=data['data']
    if mode=='NEW': return {'action':'gfbrc_new_download','form_id':cfg['form'],'_wpnonce':cfg['new_nonce'],'operation':p['op']}
    f={'action':'gfbrc_flat_zip_download','form_id':cfg['form'],'_wpnonce':cfg['flat_nonce'],
       'selection_mode':'recent_n' if mode=='RECENT' else 'all_form'}
    if mode=='RECENT': f.update(recent_n=50,recent_token=p['token'],recent_seal=p['seal'])
    else: f.update(all_token=p['token'],all_seal=p['seal'])
    return f
def zip_exact(response,name):
    status,h,b=response
    need(status==200 and h.get('content-type')=='application/zip' and int(h['content-length'])==len(b),'healthy HTTP ZIP')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        need(z.namelist()==[name] and z.testzip() is None,'independent occurrence/CRC')
        need(hashlib.sha256(z.read(name)).hexdigest()==cfg['sha'],'independent source bytes')
def wait_file(p):
    until=time.monotonic()+35
    while not p.is_file():
        need(time.monotonic()<until,'barrier timed out')
        time.sleep(.025)
    return json.loads(p.read_text())
# Force the real persisted setting change after actual ZIP construction and
# before the existing final manifest boundary. Instrument only a disposable copy.
target=wp/'wp-content/plugins/gf-bulk-rename-counter/includes/class-flat_zip_download.php'
original=target.read_bytes()
source=pathlib.Path('includes/class-flat_zip_download.php').read_bytes()
need(original==source,'installed source mismatch')
anchor=b'            $temp = self::write_verified_zip($plan, $temp);'
need(original.count(anchor)==1,'unique postwrite seam absent')
probe=br'''
            if (in_array($_SERVER['HTTP_X_GFBRC_BATCH_CASE'] ?? '', ['RECENT','ALL'], true)) {
                $case = $_SERVER['HTTP_X_GFBRC_BATCH_CASE'];
                $root = '/tmp/brc-lab/batch-b-' . $case;
                $mark = ['temp'=>$temp,'cached'=>get_option('gf_bulk_rename_options')];
                file_put_contents($root.'.json.tmp', wp_json_encode($mark));
                rename($root.'.json.tmp', $root.'.json');
                $deadline=microtime(true)+40;
                while (!is_file($root.'.release')) {
                    if (microtime(true)>$deadline) throw new \RuntimeException('Lab barrier timed out');
                    usleep(20000);
                }
            }
'''
need(not temps(),'dirty temp baseline')
try:
    target.write_bytes(original.replace(anchor,anchor+b'\n'+probe,1))
    subprocess.run(['php','-l',str(target)],check=True,stdout=subprocess.DEVNULL,timeout=10)
    for mode in ('RECENT','ALL'):
        change(5)
        f=prepare(mode)
        mark=lab/f'batch-b-{mode}.json'
        release=lab/f'batch-b-{mode}.release'
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(req,8080,'/wp-admin/admin-post.php',f,mode)
            try:
                obs=wait_file(mark)
                owned=pathlib.Path(obs['temp'])
                need(obs['cached']=={'form_id':0,'counter_field_id':5} and temps()=={owned},'old cached plan/owned ZIP absent')
                with zipfile.ZipFile(owned) as z:
                    need(z.namelist()==['d125.txt'] and hashlib.sha256(z.read('d125.txt')).hexdigest()==cfg['sha'],'pre-revalidation stale ZIP')
                change(6)
            finally: release.touch()
            status,h,b=future.result(timeout=90)
        expected=(b'Recent N changed, expired or was already used' if mode=='RECENT' else b'ALL Entries or eligible source files changed before ZIP delivery')
        need(status==422 and 'attachment' not in h.get('content-disposition','').lower() and h.get('content-type')!='application/zip' and not b.startswith(b'PK') and expected in b,'stale response not rejected at HTTP boundary')
        need(not temps(),'rejected request left ZIP')
        zip_exact(req(8080,'/wp-admin/admin-post.php',prepare(mode)),'d789.txt')
        need(not temps(),'healthy response left ZIP')
        results.append({'case':mode+'_POSTWRITE_DRIFT','observed':'REJECTED_STALE','http_status':422,
                        'old_zip_exact':True,'committed_drift':True,'no_zip_delivery':True,'cleanup':True,'fresh_zip_exact':True})
finally:
    target.write_bytes(original)
    need(target.read_bytes()==source,'installed source restoration failed')

# Observe two actual, overlapping requests on two PHP CLI-server processes
# sharing the same disposable WordPress DB, uploads and temporary directory.
mu=wp/'wp-content/mu-plugins/gfbrc-batch-b-extra-observer.php'
mu.parent.mkdir(exist_ok=True)
need(not mu.exists(),'observer exists')
mu.write_text(r'''<?php
if (get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080') return;
$case=$_SERVER['HTTP_X_GFBRC_BATCH_CASE']??'';
if (!in_array($case,['FLAT','NEW'],true)) return;
if ($case==='NEW') ignore_user_abort(true);
register_shutdown_function(static function() use ($case) {
    $file='/tmp/brc-lab/batch-b-shutdown-'.$case.'.json';
    file_put_contents($file.'.tmp',wp_json_encode(['aborted'=>connection_aborted(),'ignore'=>ignore_user_abort(),'pid'=>getmypid()]));
    rename($file.'.tmp',$file);
});
''')
server=subprocess.Popen(['php','-d','ignore_user_abort=0','-S','127.0.0.1:8081','-t',str(wp)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
def start_partial(port,route,fields,case):
    s=socket.socket()
    s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4096); s.settimeout(80)
    try:
        s.connect(('127.0.0.1',port))
        body=urllib.parse.urlencode(fields).encode()
        wire=(f'POST {route} HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nCookie: {cfg["cookie"]}\r\n'
              f'X-GFBRC-Batch-Case: {case}\r\nContent-Type: application/x-www-form-urlencoded\r\n'
              f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n').encode()+body
        s.sendall(wire)
        data=b''
        while b'\r\n\r\n' not in data:
            c=s.recv(4096); need(c,'headers absent'); data+=c
            need(len(data)<65536,'header bound')
        head,b=data.split(b'\r\n\r\n',1)
        lines=head.decode('iso-8859-1').split('\r\n')
        h={k.lower():v.strip() for k,v in (line.split(':',1) for line in lines[1:] if ':' in line)}
        need(' 200 ' in lines[0] and h.get('content-type')=='application/zip','partial ZIP response absent')
        while len(b)<4:
            c=s.recv(4096); need(c,'body absent'); b+=c
        length=int(h['content-length'])
        need(b.startswith(b'PK\x03\x04') and 4<=len(b)<length and length>16*1024*1024,'transfer not commenced')
        return s,len(b),length
    except BaseException:
        s.close(); raise
def abort(s):
    s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0)); s.close()
def barrier(port):
    req(port,'/wp-admin/admin-ajax.php')
s1=s2=None
try:
    for _ in range(50):
        try:
            with socket.create_connection(('127.0.0.1',8081),timeout=1): pass
            break
        except OSError: time.sleep(.1)
    else: raise AssertionError('second server unavailable')
    change(5)
    new=prepare('NEW')
    initial=state()
    need(json.loads(initial['coverage'])['rev']==0 and json.loads(initial['pending'])['status']=='prepared','unexpected NEW state')
    flat={'action':'gfbrc_flat_zip_download','form_id':cfg['form'],'_wpnonce':cfg['flat_nonce'],'entry_ids[]':cfg['entry']}
    need(not temps(),'dirty baseline')
    s1,n1,l1=start_partial(8080,'/wp-admin/admin-post.php',flat,'FLAT')
    first=temps(); need(len(first)==1,'first request ownership')
    s2,n2,l2=start_partial(8081,'/wp-admin/admin-ajax.php',new,'NEW')
    both=temps(); second=both-first
    need(len(both)==2 and len(second)==1 and first.issubset(both),'two distinct overlapping owned ZIPs absent')
    p1=next(iter(first)); p2=next(iter(second))
    need(p1.stat().st_size==l1 and p2.stat().st_size==l2,'ownership length mismatch')
    sha2=hashlib.sha256(p2.read_bytes()).hexdigest()
    abort(s1); s1=None; barrier(8080)
    w1=wait_file(lab/'batch-b-shutdown-FLAT.json')
    need(w1['aborted']==1 and temps()==second and hashlib.sha256(p2.read_bytes()).hexdigest()==sha2,'first cleanup damaged second request')
    abort(s2); s2=None; barrier(8081)
    w2=wait_file(lab/'batch-b-shutdown-NEW.json')
    need(w2['aborted']==1 and w2['ignore']==1 and w1['pid']!=w2['pid'] and not temps(),'NEW abort cleanup or independent worker failed')
    after=state()
    need(after['coverage']==initial['coverage'] and json.loads(after['pending'])['status']=='ready','interruption changed coverage or pending contract')
    zip_exact(req(8080,'/wp-admin/admin-ajax.php',new),'d125.txt')
    need(state()['coverage']==initial['coverage'] and not temps(),'healthy retry advanced coverage or leaked')
    results.append({'case':'OVERLAPPING_FLAT_NEW_ABORT','observed':'CLEANED','distinct_workers':True,
                    'flat_received':n1,'new_received':n2,'flat_zip_size':l1,'new_zip_size':l2,
                    'other_request_preserved':True,'both_cleanup':True,'coverage_unchanged':True,
                    'new_retry_exact':True})
finally:
    if s1 is not None: s1.close()
    if s2 is not None: s2.close()
    if server.poll() is None:
        os.killpg(server.pid,signal.SIGTERM); server.wait(timeout=10)
    mu.unlink()
    need(target.read_bytes()==source,'candidate source changed')
    need(not temps(),'temporary ZIP left after scenario')
results.append({'case':'ORIGINALS',**json.loads(run('eval-file',str(fixture),phase='verify'))})
report={'scenario':'batch-b-supplemental-http-ownership','scenario_source_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'cases':results}
(lab/'focused-result.json').write_text(json.dumps(report))
