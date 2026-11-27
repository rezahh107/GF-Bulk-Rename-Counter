"""PRS-53 D05: real HTTP disconnect, synthetic uploads, disposable local WP only."""
import hashlib, io, json, os, pathlib, signal, socket, struct, subprocess, time
import urllib.parse, urllib.request, urllib.error, zipfile

SETUP = r'''<?php
if (!defined('WP_CLI') || !WP_CLI || getenv('PRS_LAB') !== 'pr53') exit(1);
$root = getenv('BRC_LAB_DIR');
function need($v) { if ($v === false || is_wp_error($v)) throw new RuntimeException('fixture failure'); return $v; }
$state = "$root/state.json";
if (getenv('PRS_OP') === 'marker') {
    $seal = getenv('PRS_SEAL');
    if (!is_string($seal) || !preg_match('/^[a-f0-9]{64}$/D', $seal)) exit(2);
    echo json_encode(['consumed'=>get_transient('gfbrc_recent_'.$seal)===false]);
    return;
}
if (getenv('PRS_OP') !== 'setup' || file_exists($state) || wp_using_ext_object_cache()) exit(3);
$u = get_user_by('login', 'bootstrap_admin');
wp_set_current_user((int)$u->ID);
$expiry = time()+1200;
$session = WP_Session_Tokens::get_instance($u->ID)->create($expiry);
$logged = wp_generate_auth_cookie($u->ID,$expiry,'logged_in',$session);
$_COOKIE[LOGGED_IN_COOKIE] = $logged;
$cookies = [AUTH_COOKIE=>wp_generate_auth_cookie($u->ID,$expiry,'auth',$session),LOGGED_IN_COOKIE=>$logged];
$form = (int)need(GFAPI::add_form(['title'=>'PRS synthetic disconnect','fields'=>[['id'=>1,'type'=>'fileupload','label'=>'Synthetic file']], 'button'=>['type'=>'text','text'=>'Submit']]));
$upload = wp_upload_dir();
$dir = $upload['basedir'].'/prs53-disconnect';
need(wp_mkdir_p($dir));
$p = "$dir/large.bin";
$h = fopen($p,'xb'); if (!$h) exit(4);
for ($i=0;$i<32;$i++) { if (fwrite($h,random_bytes(1048576))!==1048576) exit(5); }
fclose($h);
need(GFAPI::add_entry(['form_id'=>$form,'1'=>$upload['baseurl'].'/prs53-disconnect/large.bin']));
update_option('gf_bulk_rename_options',['form_id'=>0,'counter_field_id'=>0]);
update_option('gf_bulk_rename_per_form_rules',[]);
$d=['form'=>$form,'path'=>$p,'sha'=>hash_file('sha256',$p),'bytes'=>filesize($p),'cookies'=>$cookies,'nonce'=>wp_create_nonce('gfbrc_independent_flat_zip_'.$form)];
need(file_put_contents($state,json_encode($d,JSON_THROW_ON_ERROR))); chmod($state,0600);
echo json_encode(['setup'=>true,'bytes'=>$d['bytes'],'cache'=>'default-db']);
'''
MU = r'''<?php
if (getenv('PRS_LAB') !== 'pr53' || PHP_SAPI !== 'cli-server' || ($_SERVER['REMOTE_ADDR']??'') !== '127.0.0.1') return;
$case=$_SERVER['HTTP_X_PRS_CASE']??'';
if (!preg_match('/^(normal|abort-a|abort-b|ignore)$/D',$case)) return;
if ($case==='ignore') ignore_user_abort(true); // test-only causal control
$initial=(int)ini_get('ignore_user_abort');
$root=getenv('BRC_LAB_DIR');
register_shutdown_function(static function() use($root,$case,$initial) {
    $status=connection_status(); clearstatcache(true);
    $files=glob(get_temp_dir().'gfbrc-independent-flat*')?:[];
    $bytes=0; foreach($files as $file) $bytes+=filesize($file)?:0;
    $p="$root/result-$case.json";
    file_put_contents($p.'.tmp',json_encode(['connection_status'=>$status,'ignore_initial'=>$initial,'ignore_final'=>(int)ini_get('ignore_user_abort'),'temp_files'=>count($files),'temp_bytes'=>$bytes]));
    rename($p.'.tmp',$p);
});
'''
root=pathlib.Path(os.environ['BRC_LAB_DIR']); wp=pathlib.Path(os.environ['BRC_WP_PATH']); cli=os.environ['BRC_WP_CLI']; base=os.environ['BRC_BASE_URL']
assert root==pathlib.Path('/tmp/brc-lab') and wp==pathlib.Path('/tmp/brc-wordpress') and base=='http://127.0.0.1:8080'
root.mkdir(exist_ok=True); os.chmod(root,0o700); temp=root/'tmp'; temp.mkdir(exist_ok=False)
env={'PATH':os.environ['PATH'],'HOME':str(root),'PRS_LAB':'pr53','BRC_LAB_DIR':str(root),'TMPDIR':str(temp)}
setup=root/'setup.php'; setup.write_text(SETUP); mu=wp/'wp-content/mu-plugins/prs53.php'; mu.parent.mkdir(exist_ok=True); mu.write_text(MU)
def require(x,label):
    if not x: raise AssertionError(label)
def report(case,**data): print('PRS53 '+json.dumps({'case':case,**data},sort_keys=True),flush=True)
def wp_cmd(*args,extra=None):
    p=subprocess.run(['php',cli,'--path='+str(wp),'--quiet',*args],env=env|(extra or {}),capture_output=True,text=True,timeout=120)
    require(p.returncode==0,'wp-cli exit '+str(p.returncode)); return p.stdout.strip()
def run(op,**extra): return json.loads(wp_cmd('--user=bootstrap_admin','eval-file',str(setup),extra={'PRS_OP':op,**extra}))
for file in (setup,mu): subprocess.run(['php','-l',str(file)],env=env,check=True,timeout=10)
wp_cmd('config','set','WP_TEMP_DIR',str(temp)+'/')
report('setup',**run('setup')); d=json.loads((root/'state.json').read_text()); cookies='; '.join(k+'='+v for k,v in d['cookies'].items())
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def req(route,fields,case):
    request=urllib.request.Request(base+'/wp-admin/'+route,urllib.parse.urlencode(fields).encode(),{'Cookie':cookies,'X-PRS-Case':case},method='POST')
    try: f=opener.open(request,timeout=90)
    except urllib.error.HTTPError as e: f=e
    with f: return f.status,f.headers.get('Content-Type',''),f.read()
def ready():
    r=req('admin-ajax.php',{'action':'gfbrc_recent_prepare','form_id':d['form'],'recent_n':50,'_wpnonce':d['nonce']},'prepare'); p=json.loads(r[2]); data=p.get('data',{})
    require(r[0]==200 and p.get('success') and data.get('entries')==1 and data.get('files')==1 and data.get('zero_entries')==0 and 'token' in data,'preview'); return data
def fields(p): return {'action':'gfbrc_flat_zip_download','form_id':d['form'],'recent_n':50,'_wpnonce':d['nonce'],'selection_mode':'recent_n','recent_token':p['token'],'recent_seal':p['seal']}
def exact_zip(file):
    with zipfile.ZipFile(file) as z:
        require(z.namelist()==['large.bin'] and z.testzip() is None,'ZIP members/CRC')
        with z.open('large.bin') as f: return z.getinfo('large.bin').file_size==d['bytes'] and hashlib.file_digest(f,'sha256').hexdigest()==d['sha']
def interrupt(p,case):
    body=urllib.parse.urlencode(fields(p)).encode()
    hdr=f'POST /wp-admin/admin-post.php HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nCookie: {cookies}\r\nX-PRS-Case: {case}\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode()
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,16384); s.settimeout(90); s.connect(('127.0.0.1',8080)); s.sendall(hdr+body)
        buf=b''
        while b'\r\n\r\n' not in buf:
            chunk=s.recv(16384); require(bool(chunk),'headers missing'); buf+=chunk; require(len(buf)<262144,'header bound')
        h,payload=buf.split(b'\r\n\r\n',1); lines=h.decode('iso-8859-1').split('\r\n'); headers=dict((k.lower(),v.strip()) for k,v in (x.split(':',1) for x in lines[1:]))
        require(lines[0].split()[1]=='200' and 'application/zip' in headers.get('content-type',''),'ZIP response required')
        length=int(headers['content-length']); require(length>=d['bytes'],'large ZIP required')
        while len(payload)<4:
            chunk=s.recv(16384); require(bool(chunk),'body missing'); payload+=chunk
        require(payload[:4]==b'PK\x03\x04' and 4<=len(payload)<length,'partial ZIP body required')
        s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
        return {'received_body_bytes':len(payload),'advertised_bytes':length,'rst':True}
def observe(case):
    p=root/f'result-{case}.json'; end=time.monotonic()+30
    while not p.exists() and time.monotonic()<end: time.sleep(.025)
    require(p.exists(),'shutdown witness absent'); result=json.loads(p.read_text())
    leftovers=list(temp.glob('gfbrc-independent-flat*')); require(all(x.is_file() and not x.is_symlink() for x in leftovers),'unexpected temp path')
    result.update(readback_files=len(leftovers),readback_bytes=sum(x.stat().st_size for x in leftovers),residual_zip_exact=all(exact_zip(x) for x in leftovers) if leftovers else None)
    require(result['temp_files']==result['readback_files'] and result['temp_bytes']==result['readback_bytes'],'shutdown/readback mismatch')
    return result,leftovers
server=subprocess.Popen(['php','-d','output_buffering=0','-d','ignore_user_abort=0','-d','memory_limit=256M','-d','max_execution_time=60','-S','127.0.0.1:8080','-t',str(wp)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
try:
    end=time.monotonic()+20
    while True:
        try:
            with opener.open(base+'/wp-login.php',timeout=2) as r: require(r.status==200,'server ready')
            break
        except Exception:
            if time.monotonic()>end: raise RuntimeError('server unavailable')
            time.sleep(.2)
    for case in ('normal','abort-a','abort-b','ignore'):
        require(not list(temp.glob('gfbrc-independent-flat*')),'dirty start')
        p=ready()
        if case=='normal':
            r=req('admin-post.php',fields(p),case); require(r[0]==200 and 'application/zip' in r[1] and exact_zip(io.BytesIO(r[2])),'normal ZIP'); wire={'complete_exact':True,'received_body_bytes':len(r[2])}
        else: wire=interrupt(p,case)
        o,leftovers=observe(case); consumed=run('marker',PRS_SEAL=p['seal'])['consumed']; replay=req('admin-post.php',fields(p),'replay'); replay_rejected=replay[0]==422 and 'application/zip' not in replay[1]
        expected_ignore=int(case=='ignore'); qualified=o['ignore_initial']==expected_ignore and o['ignore_final']==expected_ignore and (o['connection_status']==0 if case=='normal' else bool(o['connection_status']&1))
        report('006-'+case,**wire,**o,qualified=qualified,marker_consumed=consumed,replay_rejected=replay_rejected)
        # Record observed failure even if it contradicts hypothesis; job status is not defect oracle.
        require(qualified and consumed and replay_rejected,'qualification/one-use failed')
        if case in ('normal','ignore'): require(not leftovers,'control cleanup failed')
        # Explicitly clean only observed files from this disposable fixture AFTER readback.
        for path in leftovers: path.unlink()
    require(hashlib.sha256(pathlib.Path(d['path']).read_bytes()).hexdigest()==d['sha'],'source unchanged'); report('end',errors=[],source_unchanged=True)
finally:
    if server.poll() is None: os.killpg(server.pid,signal.SIGTERM); server.wait(timeout=10)
