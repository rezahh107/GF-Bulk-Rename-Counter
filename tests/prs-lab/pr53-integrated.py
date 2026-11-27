"""PRS #53: synthetic disposable integration only. No production writes or exports."""
import concurrent.futures as cf
import hashlib, io, json, os, pathlib, subprocess, sys, time, urllib.parse, urllib.request, urllib.error, zipfile, signal

SETUP = r'''<?php
if (!defined('WP_CLI') || !WP_CLI || getenv('PRS_LAB') !== 'pr53') { exit(1); }
$root = getenv('BRC_LAB_DIR');
function need($v, $label) { if ($v === false || is_wp_error($v)) throw new RuntimeException($label); return $v; }
function emit($v) { echo json_encode($v, JSON_THROW_ON_ERROR), "\n"; }
$state = "$root/state.json";
$op = getenv('PRS_OP');
if ($op === 'setup') {
    if (file_exists($state) || wp_using_ext_object_cache()) throw new RuntimeException('fresh default cache required');
    $u = get_user_by('login', 'bootstrap_admin');
    wp_set_current_user((int)$u->ID);
    $expiry = time()+2400;
    $session = WP_Session_Tokens::get_instance($u->ID)->create($expiry);
    $logged = wp_generate_auth_cookie($u->ID,$expiry,'logged_in',$session);
    $_COOKIE[LOGGED_IN_COOKIE] = $logged;
    $cookies = [AUTH_COOKIE => wp_generate_auth_cookie($u->ID,$expiry,'auth',$session), LOGGED_IN_COOKIE => $logged];
    $definition = ['fields'=>[['id'=>1,'type'=>'fileupload','label'=>'single'],['id'=>2,'type'=>'fileupload','label'=>'multi','multipleFiles'=>true],['id'=>3,'type'=>'text','label'=>'old'],['id'=>4,'type'=>'text','label'=>'new']], 'button'=>['type'=>'text','text'=>'Submit']];
    $form = fn($name) => (int)need(GFAPI::add_form($definition + ['title'=>'PRS synthetic '.$name]),'add form');
    $add = fn($f,$data=[]) => (int)need(GFAPI::add_entry(['form_id'=>$f]+$data),'add entry');
    $upload = wp_upload_dir();
    $dir = $upload['basedir'].'/prs53';
    need(wp_mkdir_p($dir),'mkdir');
    $make = function($name,$body) use($dir,$upload) { $p="$dir/$name"; need(file_put_contents($p,$body),'write fixture'); return ['url'=>$upload['baseurl'].'/prs53/'.$name,'path'=>$p,'sha'=>hash('sha256',$body)]; };
    update_option('gf_bulk_rename_options',['form_id'=>0,'counter_field_id'=>0]);
    update_option('gf_bulk_rename_per_form_rules',[]);
    $f=$form('load'); $other=$form('other'); $ids=[]; $members=[];
    for($i=1;$i<=501;$i++) { $name=sprintf('load-%04d.txt',$i); $s=$make($name,str_repeat(hash('sha256',(string)$i),64)); $id=$add($f,['1'=>$s['url']]); $ids[]=$id; $members[$id]=[$name=>$s['sha']]; if($i%2===0) $add($other); }
    foreach(['spam','trash'] as $status) for($i=0;$i<30;$i++) { $id=$add($f); need(GFAPI::update_entry_property($id,'status',$status),'status'); }
    $race=$form('race'); $s=$make('race.txt','abcdef'); $add($race,['1'=>$s['url'],'3'=>'old','4'=>'new']);
    $large=$form('large'); $big=$make('large.bin',random_bytes(8*1024*1024)); $add($large,['1'=>$big['url']]);
    $a=$make('a.txt','alpha'); $b=$make('b.txt','bravo'); $cases=[];
    $raws=['list'=>json_encode([$a['url'],$b['url']]),'repeat'=>json_encode([$a['url'],$a['url']]),'empty_list'=>'[]','empty_object'=>'{}','numeric_object'=>json_encode((object)[$a['url'],$b['url']]),'duplicate_key'=>'{"0":'.json_encode($a['url']).',"0":'.json_encode($b['url']).'}','named_object'=>json_encode(['name'=>$a['url']])];
    global $wpdb; $meta=GFFormsModel::get_entry_meta_table_name();
    foreach($raws as $key=>$raw) { $x=$form($key); $id=$add($x,['2'=>$raw]); $stored=$wpdb->get_var($wpdb->prepare("SELECT meta_value FROM `$meta` WHERE entry_id=%d AND meta_key='2'",$id)); $got=GFAPI::get_entry($id); $same=is_array($got)&&($got['2']??null)===$raw&&$stored===$raw; $cases[$key]=['form'=>$x,'id'=>$id,'same_raw'=>$same]; }
    $mixed=$form('mixed'); $add($mixed,['1'=>$a['url']]); $add($mixed,['2'=>'{}']);
    $forms=array_merge([$f,$other,$race,$large,$mixed],array_column($cases,'form')); $nonces=[]; foreach($forms as $x) $nonces[$x]=wp_create_nonce('gfbrc_independent_flat_zip_'.$x);
    $data=['form'=>$f,'other'=>$other,'ids'=>array_reverse($ids),'members'=>$members,'race'=>$race,'race_path'=>$s['path'],'race_sha'=>$s['sha'],'large'=>$large,'large_sha'=>$big['sha'],'cases'=>$cases,'mixed'=>$mixed,'a'=>$a['sha'],'b'=>$b['sha'],'cookies'=>$cookies,'nonces'=>$nonces];
    need(file_put_contents($state,json_encode($data,JSON_THROW_ON_ERROR)),'state'); chmod($state,0600); emit(['setup'=>true,'active'=>count($ids),'cache'=>'default-db']);
} else {
    $d=json_decode(file_get_contents($state),true,512,JSON_THROW_ON_ERROR); $f=$d['race'];
    if ($op==='rule') {
        $mode=getenv('PRS_RULE'); $v=getenv('PRS_VALUE'); if(!in_array($mode,['global','perform','absent','unrelated'],true)||!in_array($v,['before','after'],true)) throw new RuntimeException('bad rule');
        $field=$v==='before'?3:4; $global=['form_id'=>0,'counter_field_id'=>0]; $rules=[];
        if($mode==='global') $global=['form_id'=>$f,'counter_field_id'=>$field];
        if($mode==='perform'||($mode==='absent'&&$v==='after')) $rules[$f]=['method'=>'single','field_id'=>$field];
        if($mode==='unrelated') { $rules[$f]=['method'=>'single','field_id'=>3]; $rules[$d['other']]=['method'=>'single','field_id'=>$field]; }
        update_option('gf_bulk_rename_options',$global); update_option('gf_bulk_rename_per_form_rules',$rules);
        emit(['ok'=>get_option('gf_bulk_rename_options')===$global&&get_option('gf_bulk_rename_per_form_rules')===$rules]);
    } elseif ($op==='sql') {
        global $wpdb; $table=GFFormsModel::get_entry_table_name(); $f=$d['form']; $rows=[];
        foreach([50,500] as $n) for($i=0;$i<3;$i++) foreach($i%2?['api','direct']:['direct','api'] as $kind) {
            $queries=[]; $observer=static function($q)use(&$queries,$table){if(stripos($q,$table)!==false&&preg_match('/^\s*SELECT\b/i',$q))$queries[]=$q;return $q;};
            $status=static function()use($wpdb){return array_column($wpdb->get_results("SHOW SESSION STATUS LIKE 'Handler_read%'",ARRAY_A),'Value','Variable_name');};
            $before=$status(); add_filter('query',$observer,PHP_INT_MAX); $t=microtime(true); $total=null;
            try { if($kind==='api') $ids=GFAPI::get_entry_ids($f,['status'=>'active'],['key'=>'id','direction'=>'DESC','is_numeric'=>true],['offset'=>0,'page_size'=>$n],$total); else $ids=(new ReflectionMethod(GFBulkRename\Recent_Download::class,'ids'))->invoke(null,$table,$f,$n); } finally { remove_filter('query',$observer,PHP_INT_MAX); }
            $ms=(microtime(true)-$t)*1000; $after=$status(); $delta=[]; foreach($after as $k=>$v)$delta[$k]=(int)$v-(int)($before[$k]??0);
            $plans=[]; foreach($queries as $q) { $p=$wpdb->get_results('EXPLAIN '.$q,ARRAY_A); $plans[]=array_map(fn($r)=>array_intersect_key($r,array_flip(['type','key','rows','Extra'])),$p??[]); }
            $rows[]=['n'=>$n,'sample'=>$i,'kind'=>$kind,'exact'=>array_map('intval',$ids)===array_slice($d['ids'],0,$n),'total'=>$total,'queries'=>count($queries),'ms'=>round($ms,3),'handler_delta'=>$delta,'explain'=>$plans];
        } emit($rows);
    } elseif($op==='marker') { $seal=getenv('PRS_SEAL'); if(!preg_match('/^[a-f0-9]{64}$/D',$seal))throw new RuntimeException('bad seal'); emit(['consumed'=>get_transient('gfbrc_recent_'.$seal)===false]); }
    else throw new RuntimeException('unknown operation');
}
'''
MU = r'''<?php
// This file is installed ONLY in the disposable HTTP lab, never in the target ZIP.
if (getenv('PRS_LAB') !== 'pr53' || PHP_SAPI !== 'cli-server' || ($_SERVER['REMOTE_ADDR']??'') !== '127.0.0.1') return;
$root=getenv('BRC_LAB_DIR'); $case=$_SERVER['HTTP_X_PRS_CASE']??'';
if (!preg_match('/^[a-z0-9-]{1,50}$/D',$case)) return;
$start=microtime(true); $free=disk_free_space(get_temp_dir()); $temp_peak=0;
add_filter('query',static function($sql)use(&$temp_peak){if(str_starts_with(ltrim($sql),'START TRANSACTION WITH CONSISTENT SNAPSHOT')){clearstatcache(true);$bytes=0;foreach(glob(get_temp_dir().'gfbrc-independent-flat*')?:[] as $p)$bytes+=filesize($p)?:0;$temp_peak=max($temp_peak,$bytes);}return $sql;},5);
register_shutdown_function(static function()use($root,$case,$start,$free,&$temp_peak){$files=glob(get_temp_dir().'gfbrc-independent-flat*')?:[];$p="$root/metric-$case.json";file_put_contents($p.'.tmp',json_encode(['ms'=>round((microtime(true)-$start)*1000,2),'peak_bytes'=>memory_get_peak_usage(true),'disk_delta'=>$free-disk_free_space(get_temp_dir()),'temp_bytes_at_snapshot'=>$temp_peak,'temp_files'=>count($files)]));rename($p.'.tmp',$p);});
$wait=static function($name)use($root){file_put_contents("$root/ready-$name",'ready');$end=microtime(true)+20;while(!is_file("$root/go-$name")){if(microtime(true)>$end)throw new RuntimeException('PRS barrier timeout');usleep(20000);}};
if(preg_match('/^token-[ab]-[0-9]+$/D',$case)) {
    $seal=$_POST['recent_seal']??'';
    if(is_string($seal)&&preg_match('/^[a-f0-9]{64}$/D',$seal)) {
        $key='gfbrc_recent_'.$seal;
        add_filter('transient_'.$key,static function($value)use($root,$case){file_put_contents("$root/read-$case",$value==='ready'?'ready':'not-ready');return $value;},PHP_INT_MAX);
        add_action('delete_transient_'.$key,static function()use($wait,$case,$root){file_put_contents("$root/pid-$case",(string)getmypid());$wait($case);},0);
        add_action('deleted_transient',static function($name)use($key,$root,$case){if($name===$key)file_put_contents("$root/deleted-$case",'yes');});
    }
}
if(str_starts_with($case,'rule-')||in_array($case,['fault-final','fault-writer'],true)) {
    $begins=0;$changed=false;
    add_filter('query',static function($sql)use(&$begins,&$changed,$case,$wait,$root){
        if(str_starts_with(ltrim($sql),'START TRANSACTION WITH CONSISTENT SNAPSHOT')) { ++$begins; if($begins===2 && ($case==='fault-final'||str_starts_with($case,'rule-'))) $wait($case); }
        if($case==='fault-writer'&&!$changed&&$begins===1&&trim($sql)==='COMMIT') { $d=json_decode(file_get_contents("$root/state.json"),true); if(file_put_contents($d['race_path'],'ABCDEF')!==6)throw new RuntimeException('fixture write'); $changed=true; file_put_contents("$root/ready-$case",'changed'); }
        return $sql;
    },10);
}
if($case==='memory-low') add_action('wp_ajax_gfbrc_recent_prepare',static function(){if(ini_set('memory_limit',(string)(memory_get_usage(true)+8*1024*1024))===false)throw new RuntimeException('memory limit fixture');},0);
'''

root=pathlib.Path(os.environ['BRC_LAB_DIR']); wp=pathlib.Path(os.environ['BRC_WP_PATH']); cli=os.environ['BRC_WP_CLI']; base=os.environ['BRC_BASE_URL']
assert base=='http://127.0.0.1:8080' and root==pathlib.Path('/tmp/brc-lab') and wp==pathlib.Path('/tmp/brc-wordpress')
root.mkdir(exist_ok=True); os.chmod(root,0o700)
temp=root/'tmp'; temp.mkdir(exist_ok=False)
env={'PATH':os.environ['PATH'],'HOME':str(root),'PRS_LAB':'pr53','BRC_LAB_DIR':str(root),'BRC_WP_PATH':str(wp),'BRC_BASE_URL':base,'TMPDIR':str(temp)}
setup=root/'setup.php'; setup.write_text(SETUP); mu=wp/'wp-content/mu-plugins/prs53.php'; mu.parent.mkdir(exist_ok=True); mu.write_text(MU)
def wp_cmd(*args,extra=None):
    p=subprocess.run(['php',cli,'--path='+str(wp),'--quiet',*args],env=env| (extra or {}),capture_output=True,text=True,timeout=180)
    if p.returncode: raise RuntimeError('wp-cli failed: '+args[0]+' exit '+str(p.returncode))
    return p.stdout.strip()
def run(op,**extra): return json.loads(wp_cmd('--user=bootstrap_admin','eval-file',str(setup),extra={'PRS_OP':op,**extra}))
def report(case,**data): print('PRS53 '+json.dumps({'case':case,**data},sort_keys=True),flush=True)
def require(x,label):
    if not x: raise AssertionError(label)
wp_cmd('config','set','WP_TEMP_DIR',str(temp)+'/'); wp_cmd('config','set','WP_HTTP_BLOCK_EXTERNAL','true','--raw'); wp_cmd('config','set','DISABLE_WP_CRON','true','--raw')
report('setup',**run('setup')); d=json.loads((root/'state.json').read_text()); cookies='; '.join(k+'='+v for k,v in d['cookies'].items())
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def start_server(port):
    return subprocess.Popen(['php','-d','memory_limit=256M','-d','max_execution_time=60','-S',f'127.0.0.1:{port}','-t',str(wp)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
def stop_server(process):
    if process.poll() is None: os.killpg(process.pid,signal.SIGTERM); process.wait(timeout=10)
server=start_server(8080)
def req(route,data,case,origin=None):
    origin=origin or base
    require(origin in (base,'http://127.0.0.1:8081'),'loopback origin')
    t=time.monotonic(); r=urllib.request.Request(origin+'/wp-admin/'+route,urllib.parse.urlencode(data).encode(),{'Cookie':cookies,'X-PRS-Case':case},method='POST')
    local_opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try: f=local_opener.open(r,timeout=90)
    except urllib.error.HTTPError as e: f=e
    with f: return f.status,f.headers.get('Content-Type',''),f.read(),round((time.monotonic()-t)*1000,2)
def prep(form,n,case):
    r=req('admin-ajax.php',{'action':'gfbrc_recent_prepare','form_id':form,'recent_n':n,'_wpnonce':d['nonces'][str(form)]},case)
    return r,json.loads(r[2])
def ready(form,n,case):
    r,p=prep(form,n,case); require(r[0]==200 and p.get('success') and 'token' in p['data'],'preview '+case); return p['data']
def download(form,n,p,case,origin=None): return req('admin-post.php',{'action':'gfbrc_flat_zip_download','form_id':form,'recent_n':n,'_wpnonce':d['nonces'][str(form)],'selection_mode':'recent_n','recent_token':p['token'],'recent_seal':p['seal']},case,origin)
def archive(r):
    if r[0]!=200 or 'application/zip' not in r[1]: return None
    with zipfile.ZipFile(io.BytesIO(r[2])) as z:
        require(z.testzip() is None,'ZIP CRC'); names=z.namelist(); require(len(set(names))==len(names) and all('/' not in x and '\\' not in x for x in names),'ZIP names'); return {x:hashlib.sha256(z.read(x)).hexdigest() for x in names}
def metric(case):
    p=root/f'metric-{case}.json'; end=time.monotonic()+3
    while not p.exists() and time.monotonic()<end: time.sleep(.02)
    return json.loads(p.read_text()) if p.exists() else None
def wait(*cases):
    end=time.monotonic()+15
    while not all((root/f'ready-{c}').exists() for c in cases):
        if time.monotonic()>end: raise RuntimeError('barrier not reached')
        time.sleep(.02)
def go(*cases):
    for c in cases: (root/f'go-{c}').touch()
def change(mode,value): require(run('rule',PRS_RULE=mode,PRS_VALUE=value)['ok'],'rule readback')
def clean(): return not list(temp.glob('gfbrc-independent-flat*'))
errors=[]
def test(name,fn):
    try: fn()
    except Exception as e: errors.append(name); report(name,oracle='ERROR',error_type=type(e).__name__)
def resources():
    for n in [50,100,200,500]:
        p=ready(d['form'],n,f'load-prep-{n}'); r=download(d['form'],n,p,f'load-zip-{n}'); expected={k:v for x in d['ids'][:n] for k,v in d['members'][str(x)].items()}; require(archive(r)==expected and p['entries']==n and p['files']==n and clean(),'load membership'); report('001-load',n=n,zip_bytes=len(r[2]),preview=metric(f'load-prep-{n}'),download=metric(f'load-zip-{n}'),status=r[0],exact=True)
    p=ready(d['large'],50,'large-prep'); r=download(d['large'],50,p,'large-zip'); require(archive(r)=={'large.bin':d['large_sha']} and clean(),'large member'); report('001-large',zip_bytes=len(r[2]),preview=metric('large-prep'),download=metric('large-zip'),exact=True)
    r,p=prep(d['form'],500,'memory-low'); require(r[0]==422 and not p['success'] and 'memory' in p['data']['message'].lower(),'low memory guard'); report('001-memory-low',status=r[0],rejected=True,metric=metric('memory-low'))
def sql():
    rows=run('sql'); require(len(rows)==12 and all(x['exact'] for x in rows),'SQL oracle'); report('002-sql',rows=rows)
def token():
    change('global','before'); expected={'dold.txt':d['race_sha']}
    second=start_server(8081)
    try:
        end=time.monotonic()+20
        while True:
            try:
                with opener.open('http://127.0.0.1:8081/wp-login.php',timeout=2) as response: require(response.status==200,'second server')
                break
            except Exception:
                if time.monotonic()>end: raise RuntimeError('second server unavailable')
                time.sleep(.2)
        # First prove that both ports authenticate and deliver an independent valid ZIP.
        for i,origin in enumerate([base,'http://127.0.0.1:8081']):
            p=ready(d['race'],50,f'port-prep-{i}'); r=download(d['race'],50,p,f'port-zip-{i}',origin)
            report('003-port-control',port=8080+i,status=r[0],exact=archive(r)==expected)
            require(archive(r)==expected,'port control')
        for i in range(2):
            p=ready(d['race'],50,f'token-prep-{i}'); cases=[f'token-a-{i}',f'token-b-{i}']
            with cf.ThreadPoolExecutor(2) as pool:
                a=pool.submit(download,d['race'],50,p,cases[0],base); b=pool.submit(download,d['race'],50,p,cases[1],'http://127.0.0.1:8081')
                end=time.monotonic()+15
                try:
                    while not all((root/f'ready-{c}').exists() for c in cases):
                        if a.done() or b.done() or time.monotonic()>end: break
                        time.sleep(.02)
                    arrived=[(root/f'ready-{c}').exists() for c in cases]
                finally: go(*cases)
                results=[a.result(),b.result()]
            z=[archive(r) for r in results]; pids=[int((root/f'pid-{c}').read_text()) if (root/f'pid-{c}').exists() else None for c in cases]; reads=[(root/f'read-{c}').read_text() if (root/f'read-{c}').exists() else None for c in cases]; deleted=[(root/f'deleted-{c}').exists() for c in cases]
            consumed=run('marker',PRS_SEAL=p['seal'])['consumed']; replay=download(d['race'],50,p,f'token-replay-{i}'); fresh=ready(d['race'],50,f'token-fresh-{i}'); rr=download(d['race'],50,fresh,f'token-fresh-zip-{i}')
            qualified=all(arrived) and reads==['ready','ready'] and len(set(pids))==2 and None not in pids
            correct=all((x is None and r[0]==422) or x==expected for x,r in zip(z,results))
            accepted=sum(x is not None for x in z); fresh_ok=archive(rr)==expected; replay_ok=replay[0]==422 and archive(replay) is None
            report('003-token',round=i,arrived=arrived,pids=pids,reads=reads,deleted=deleted,qualified=qualified,accepted=accepted,statuses=[r[0] for r in results],exact_or_reject=correct,marker_consumed=consumed,replay_rejected=replay_ok,fresh_control=fresh_ok,temp_clean=clean())
            require(qualified,'both distinct processes must reach consume boundary')
            require(correct and accepted==1 and sum(deleted)==1 and consumed and fresh_ok and replay_ok and clean(),'single-use oracle')
    finally: stop_server(second)
def rules():
    for mode in ['global','perform','absent','unrelated']:
        change(mode,'before'); old={'global':'dold.txt','perform':'old.txt','absent':'race.txt','unrelated':'old.txt'}[mode]; new={'global':'dnew.txt','perform':'new.txt','absent':'new.txt','unrelated':'old.txt'}[mode]; case='rule-'+mode
        p=ready(d['race'],50,'before-'+mode)
        with cf.ThreadPoolExecutor(1) as pool:
            future=pool.submit(download,d['race'],50,p,case)
            try: wait(case); change(mode,'after')
            finally: go(case)
            r=future.result()
        z=archive(r); fresh=ready(d['race'],50,'after-'+mode); rr=download(d['race'],50,fresh,'after-zip-'+mode); require(archive(rr)=={new:d['race_sha']} and clean(),'fresh naming control'); require((z is None and r[0]==422) or z in ({old:d['race_sha']},{new:d['race_sha']}),'race naming unexpected'); report('004-'+mode,status=r[0],accepted=z is not None,old_plan=z=={old:d['race_sha']},fresh_plan=z=={new:d['race_sha']},fresh_control=True,barrier='before final snapshot')
    change('global','before'); p=ready(d['race'],50,'unchanged-prep'); require(archive(download(d['race'],50,p,'unchanged-zip'))=={'dold.txt':d['race_sha']},'unchanged naming'); report('004-unchanged',exact=True)
def malformed():
    change('global','before') # global applies only to race form
    for kind,x in d['cases'].items():
        r,p=prep(x['form'],50,'json-'+kind); data=p.get('data',{}); z=None; status=None
        require(r[0] in (200,422) and x['same_raw'],'raw DB roundtrip');
        if p.get('success') and data.get('files'):
            rr=download(x['form'],50,data,'zip-'+kind); status=rr[0]; z=archive(rr); require(z is not None,'accepted preview ZIP'); require(all(h in (d['a'],d['b']) for h in z.values()),'member bytes')
        if kind=='list': require(z=={'a.txt':d['a'],'b.txt':d['b']},'valid list')
        if kind=='repeat': require(z=={'a.txt':d['a'],f"a-{x['id']}.txt":d['a']},'valid repeat')
        if kind=='empty_list': require(p.get('success') and data.get('files')==0,'empty list')
        report('005-'+kind,same_raw=x['same_raw'],preview_status=r[0],success=p.get('success'),files=data.get('files'),zero=data.get('zero_entries'),zip_status=status,members=z)
    p=ready(d['mixed'],50,'mixed-prep'); r=download(d['mixed'],50,p,'mixed-zip'); report('005-mixed',entries=p['entries'],files=p['files'],zero=p['zero_entries'],status=r[0],members=archive(r)); require(clean(),'mixed cleanup')
def faults():
    change('global','before'); path=pathlib.Path(d['race_path']); require(path.read_bytes()==b'abcdef','fault baseline')
    for case in ['fault-writer','fault-final']:
        p=ready(d['race'],50,'prep-'+case)
        try:
            if case=='fault-writer': r=download(d['race'],50,p,case); require((root/f'ready-{case}').exists(),'writer mutation reach')
            else:
                with cf.ThreadPoolExecutor(1) as pool:
                    future=pool.submit(download,d['race'],50,p,case)
                    try: wait(case); path.write_bytes(b'ABCDEF')
                    finally: go(case)
                    r=future.result()
            require(r[0]==422 and archive(r) is None and clean(),'pre-header rejection cleanup'); report('D04-'+case,status=r[0],no_zip=True,temp_clean=True,metric=metric(case))
        finally: path.write_bytes(b'abcdef')
    p=ready(d['race'],50,'fault-control-prep'); require(archive(download(d['race'],50,p,'fault-control-zip'))=={'dold.txt':d['race_sha']},'fault positive control'); report('D04-fault-control',exact=True)
try:
    end=time.monotonic()+20
    while True:
        try:
            with opener.open(base+'/wp-login.php',timeout=2) as r: require(r.status==200,'login endpoint')
            break
        except Exception:
            if time.monotonic()>end: raise RuntimeError('server unavailable')
            time.sleep(.2)
    for name,fn in [('token',token)]: test(name,fn)
    report('end',errors=errors); sys.exit(1 if errors else 0)
finally:
    stop_server(server)
