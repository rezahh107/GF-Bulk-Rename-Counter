<?php
/** Bounded historical-source HTTP qualification in the disposable existing lab. */
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_WORKFLOW') !== 'Focused WordPress engineering laboratory' ||
    getenv('GITHUB_EVENT_NAME') !== 'push' || getenv('BRC_LAB_DIR') !== '/tmp/brc-lab' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    !class_exists('GFAPI') || !defined('BDFGF_VERSION') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic experiment required');
}
function bcp_need($ok, string $label) {
    if (!$ok || is_wp_error($ok)) throw new RuntimeException($label);
    return $ok;
}
function bcp_form(string $label, bool $multi): int {
    return (int)bcp_need(GFAPI::add_form(['title'=>'Batch C path '.$label,
        'fields'=>[['id'=>1,'type'=>'fileupload','label'=>'Files','multipleFiles'=>$multi,
            'storageType'=>$multi?'JSON':'','allowedExtensions'=>'txt','isRequired'=>true],
            ['id'=>2,'type'=>'text','label'=>'Fixture']],
        'button'=>['type'=>'text','text'=>'Submit']]),'form creation');
}
function bcp_submit(int $form, array $paths, bool $multi): void {
    $cmd=['curl','--silent','--show-error','--max-time','30','--write-out',"\n%{http_code}"];
    foreach($paths as $p){$cmd[]='--form';$cmd[]=($multi?'input_1[]':'input_1').'=@'.$p.';type=text/plain';}
    $cmd[]='--form';$cmd[]='input_2=Synthetic';
    $cmd[]='http://127.0.0.1:8080/index.php?rest_route=/gf/v2/forms/'.$form.'/submissions';
    $proc=proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes);
    bcp_need(is_resource($proc),'REST start');fclose($pipes[0]);$raw=stream_get_contents($pipes[1]);fclose($pipes[1]);
    stream_get_contents($pipes[2]);fclose($pipes[2]);$rc=proc_close($proc);
    $pos=strrpos($raw,"\n");$http=$pos===false?0:(int)substr($raw,$pos+1);
    $data=$pos===false?null:json_decode(substr($raw,0,$pos),true);
    bcp_need($rc===0&&$http===200&&is_array($data)&&($data['is_valid']??null)===true,'real GF REST submission');
}
function bcp_find(string $root,string $name,string $bytes): string {
    $found=[];
    foreach(new RecursiveIteratorIterator(new RecursiveDirectoryIterator($root,FilesystemIterator::SKIP_DOTS)) as $f){
        if($f->isFile()&&!$f->isLink()&&$f->getFilename()===$name&&file_get_contents($f->getPathname())===$bytes)$found[]=$f->getPathname();
    }
    bcp_need(count($found)===1,'unique independently discovered upload');
    return $found[0];
}
function bcp_mu(string $mu,array $maps): void {
    $code="<?php\nif (get_bloginfo('name') === 'Synthetic BRC Lab' && home_url() === 'http://127.0.0.1:8080') {\n".
        'add_filter("gform_upload_path", static function($info,$form) {$maps='.var_export($maps,true).'; return $maps[(int)$form]??$info;},10,2);'."\n}\n";
    bcp_need(file_put_contents($mu,$code)!==false,'fixture hook');
}
function bcp_sources(array $sources): void {
    foreach($sources as $path=>$bytes)bcp_need(is_file($path)&&file_get_contents($path)===$bytes,'original and decoy bytes preserved');
}

function h_request(string $route,array $fields,string $cookie): array {
    bcp_need(in_array($route,['admin-post.php','admin-ajax.php'],true),'fixed lab route');
    $cmd=['curl','--silent','--show-error','--max-time','30','--cookie',$cookie,
        '--data',http_build_query($fields),'--write-out',"\n%{http_code}\n%{content_type}",
        'http://127.0.0.1:8080/wp-admin/'.$route];
    // WordPress expects an explicit Entry-ID array. PHP's encoded numeric key
    // is equivalent to the browser's repeated entry_ids[] field.
    $p=proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes);
    bcp_need(is_resource($p),'HTTP client start');fclose($pipes[0]);
    $raw=stream_get_contents($pipes[1]);fclose($pipes[1]);
    stream_get_contents($pipes[2]);fclose($pipes[2]);
    bcp_need(proc_close($p)===0&&is_string($raw),'HTTP transport');
    $end=strrpos($raw,"\n");bcp_need($end!==false,'HTTP content type');
    $type=substr($raw,$end+1);$rest=substr($raw,0,$end);
    $pos=strrpos($rest,"\n");bcp_need($pos!==false&&ctype_digit(substr($rest,$pos+1)),'HTTP status');
    return ['status'=>(int)substr($rest,$pos+1),'type'=>$type,'body'=>substr($rest,0,$pos)];
}
function h_zip(array $r,array $expected): string {
    bcp_need($r['status']===200&&$r['type']==='application/zip','HTTP ZIP response');
    $p=tempnam(getenv('BRC_LAB_DIR'),'http-zip-');bcp_need(is_string($p),'private temporary archive');
    try {
        bcp_need(file_put_contents($p,$r['body'])===strlen($r['body']),'received ZIP bytes');
        $z=new ZipArchive();bcp_need($z->open($p)===true,'received ZIP open');
        try {
            $got=[];
            for($i=0;$i<$z->numFiles;$i++){
                $name=$z->getNameIndex($i);$bytes=$z->getFromIndex($i);
                bcp_need(is_string($name)&&is_string($bytes)&&!array_key_exists($name,$got),'unique received member');
                $got[$name]=$bytes;
            }
            ksort($got);ksort($expected);
            bcp_need($z->numFiles===count($expected)&&$got===$expected,'independent HTTP name-to-bytes association');
        } finally {$z->close();}
        return strtoupper(hash('sha256',$r['body']));
    } finally {unlink($p);}
}
function h_error(array $r,bool $json): void {
    bcp_need($r['status']===422&&!str_contains(strtolower($r['type']),'zip')&&
        !str_starts_with($r['body'],"PK\x03\x04")&&!str_starts_with($r['body'],"PK\x05\x06"),'visible rejection without archive');
    if($json){
        $d=json_decode($r['body'],true,512,JSON_THROW_ON_ERROR);
        bcp_need(($d['success']??null)===false&&is_string($d['data']['message']??null)&&$d['data']['message']!=='','explicit NEW error');
    }
}
function h_state(int $form): array {
    global $wpdb;
    $out=[];
    foreach(['gfbrc_new_coverage_','gfbrc_new_pending_'] as $prefix){
        $value=$wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name=%s",$prefix.$form));
        $out[]=is_string($value)?json_decode($value,true,512,JSON_THROW_ON_ERROR):null;
    }
    return $out;
}
$lab=getenv('BRC_LAB_DIR');$wp=wp_upload_dir();
$keys=['gf_bulk_rename_options','gf_bulk_rename_per_form_rules','gravityformsaddon_gravityformswebapi_settings'];
$before=array_map(static fn($k)=>get_option($k,false),$keys);
$mu=WPMU_PLUGIN_DIR.'/gfbrc-focused-historical-http.php';
$form=0;$owned=[];$session=null;$user=null;$rows=[];
try {
    bcp_need(!file_exists($mu)&&wp_mkdir_p(dirname($mu)),'isolated host fixture');
    update_option($keys[0],['form_id'=>0,'counter_field_id'=>0]);update_option($keys[1],[]);update_option($keys[2],['enabled'=>'1']);
    $form=bcp_form('Historical HTTP',true);
    $old_root=rtrim($wp['basedir'],'/').'/gfbrc-historical-http/';
    $new_root=$lab.'/historical-http-remapped/';
    $url_root=rtrim($wp['baseurl'],'/').'/gfbrc-historical-http/';
    bcp_need(wp_mkdir_p($old_root)&&wp_mkdir_p($new_root),'synthetic configured roots');
    bcp_mu($mu,[$form=>['path'=>$old_root,'url'=>$url_root]]);
    $expected=['historical-alpha.txt'=>"AAAA-original\n",'historical-beta.txt'=>"BBBB-original\n"];
    bcp_need(strlen(reset($expected))===strlen(end($expected)),'equal-sized distinct inputs');
    $input_dir=$lab.'/historical-http-inputs';bcp_need(wp_mkdir_p($input_dir),'input directory');
    $inputs=[];
    foreach($expected as $name=>$bytes){$p=$input_dir.'/'.$name;bcp_need(file_put_contents($p,$bytes)===strlen($bytes),'independent input');$inputs[]=$p;$owned[$p]=true;}
    bcp_submit($form,$inputs,true);
    $total=0;$es=GFAPI::get_entries($form,['status'=>'active'],null,['offset'=>0,'page_size'=>5],$total);
    bcp_need(is_array($es)&&count($es)===1&&(int)$total===1,'persisted genuine submission');
    $entry=$es[0];$id=(int)$entry['id'];
    $refs=GFAPI::get_field($form,1)->to_array($entry['1']);
    bcp_need(count($refs)===2,'genuine upload occurrence set');
    $sources=[];$originals=[];
    foreach($expected as $name=>$bytes){
        $orig=bcp_find($old_root,$name,$bytes);
        bcp_need(wp_normalize_path($orig)===wp_normalize_path($old_root.$name),'independent original admission');
        $originals[$name]=$orig;$sources[$orig]=$bytes;$owned[$orig]=true;
        $decoy=$new_root.$name;$other=str_repeat('X',strlen($bytes));
        bcp_need(!file_exists($decoy)&&file_put_contents($decoy,$other)===strlen($other),'distinct remap fixture');
        $sources[$decoy]=$other;$owned[$decoy]=true;
    }
    $saved=[];
    foreach($refs as $ref){
        $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($ref);
        $m=maybe_unserialize(gform_get_meta($id,$key));
        bcp_need(is_array($m)&&rtrim($m['path'],'/')===rtrim($old_root,'/'),'host persisted original mapping');
        $saved[$key]=$m;
    }
    $user=get_user_by('login','bootstrap_admin');bcp_need($user,'disposable fixture actor');
    wp_set_current_user((int)$user->ID);
    $expires=time()+1800;$session=WP_Session_Tokens::get_instance((int)$user->ID)->create($expires);
    $logged=wp_generate_auth_cookie((int)$user->ID,$expires,'logged_in',$session);$_COOKIE[LOGGED_IN_COOKIE]=$logged;
    $cookie=AUTH_COOKIE.'='.wp_generate_auth_cookie((int)$user->ID,$expires,'auth',$session).'; '.LOGGED_IN_COOKIE.'='.$logged;
    $selected=['action'=>'gfbrc_flat_zip_download','form_id'=>$form,'_wpnonce'=>wp_create_nonce('gfbrc_independent_flat_zip_'.$form),'entry_ids'=>[$id]];
    $new=['form_id'=>$form,'_wpnonce'=>wp_create_nonce('gfbrc_new_'.$form)];
    $request_new=static fn(string $action,array $extra=[])=>h_request('admin-ajax.php',$new+['action'=>'gfbrc_new_'.$action]+$extra,$cookie);
    bcp_need(h_state($form)===[null,null],'fresh NEW state');
    $hash=h_zip(h_request('admin-post.php',$selected,$cookie),$expected);
    bcp_need(h_state($form)===[null,null],'Selected did not alter NEW state');
    $rows[]=['case'=>'CURRENT_SELECTED','http_status'=>200,'zip_members'=>2,'exact_association'=>true,'archive_sha256'=>$hash,'state_unchanged'=>true];
    // The original remains admitted by the existing WP upload mapping.
    bcp_mu($mu,[$form=>['path'=>$new_root,'url'=>$url_root]]);
    $hash=h_zip(h_request('admin-post.php',$selected,$cookie),$expected);
    bcp_need(h_state($form)===[null,null],'historical Selected did not alter NEW state');
    $rows[]=['case'=>'HISTORICAL_SELECTED','http_status'=>200,'zip_members'=>2,'exact_association'=>true,'archive_sha256'=>$hash,'state_unchanged'=>true];
    $p=$request_new('prepare');$d=json_decode($p['body'],true,512,JSON_THROW_ON_ERROR);
    bcp_need($p['status']===200&&($d['success']??null)===true&&($d['data']['entries']??null)===1&&
        ($d['data']['files']??null)===2&&($d['data']['diagnostic']['classification']??null)==='NO_OBSERVED_MISMATCH','actual historical NEW diagnostic');
    $op=$d['data']['op'];bcp_need(is_string($op)&&preg_match('/^[a-f0-9]{32}$/D',$op),'NEW generation');
    $prepared=h_state($form);bcp_need($prepared[0]===['schema'=>1,'rev'=>0,'known'=>[],'covered'=>[]]&&
        ($prepared[1]['status']??null)==='prepared'&&($prepared[1]['ids']??null)===[$id],'NEW prepare exact membership');
    $newhash=h_zip($request_new('download',['operation'=>$op]),$expected);
    $ready=h_state($form);bcp_need($ready[0]===$prepared[0]&&($ready[1]['status']??null)==='ready'&&
        ($ready[1]['ids']??null)===[$id]&&strtoupper($ready[1]['zip_sha']??'')===$newhash,'receipt binding without ACK');
    $rows[]=['case'=>'HISTORICAL_NEW','http_status'=>200,'zip_members'=>2,'exact_association'=>true,'archive_sha256'=>$newhash,
        'diagnostic'=>'NO_OBSERVED_MISMATCH','coverage_unchanged'=>true,'ready_not_ack'=>true];
    $orig=$originals['historical-alpha.txt'];$held=$orig.'.held';
    bcp_need(!file_exists($held)&&rename($orig,$held),'temporarily hold synthetic original');
    try {
        h_error(h_request('admin-post.php',$selected,$cookie),false);
        h_error($request_new('download',['operation'=>$op]),true);
        h_error($request_new('prepare'),true);
        bcp_need(h_state($form)===$ready,'no state progression on missing original');
        bcp_need(file_get_contents($held)===$expected['historical-alpha.txt'],'held original preserved');
        $rows[]=['case'=>'HISTORICAL_MISSING','http_status'=>422,'selected_rejected'=>true,'new_download_rejected'=>true,
            'new_prepare_rejected'=>true,'no_zip'=>true,'coverage_unchanged'=>true,'pending_unchanged'=>true,'no_substitution'=>true];
    } finally {bcp_need(rename($held,$orig),'restore synthetic original');}
    // Same generation still works after the actual source is restored.
    $hash=h_zip($request_new('download',['operation'=>$op]),$expected);
    bcp_need(h_state($form)[0]===$ready[0]&&strtoupper(h_state($form)[1]['zip_sha']??'')===$hash,'restored receipt binding');
    bcp_need(GFAPI::get_entry($id)===$entry,'original Entry unchanged');
    bcp_sources($sources);
    foreach($saved as $key=>$m)bcp_need(maybe_unserialize(gform_get_meta($id,$key))===$m,'host mapping preserved');
    $rows[]=['case'=>'HISTORICAL_RESTORED','http_status'=>200,'zip_members'=>2,'exact_association'=>true,'archive_sha256'=>$hash,
        'entry_unchanged'=>true,'source_unchanged'=>true,'metadata_unchanged'=>true,'coverage_unchanged'=>true];
    bcp_need(file_put_contents($lab.'/focused-result.json',wp_json_encode(['scenario'=>'gfbrc9-historical-http','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$rows]))!==false,'bounded results');
} finally {
    if(is_file($mu))unlink($mu);
    if($session!==null&&$user)WP_Session_Tokens::get_instance((int)$user->ID)->destroy($session);
    foreach($keys as $i=>$k){if($before[$i]===false)delete_option($k);else update_option($k,$before[$i]);}
    if($form){
        delete_option('gfbrc_new_coverage_'.$form);delete_option('gfbrc_new_pending_'.$form);
        $ids=GFAPI::get_entry_ids($form,[],null,['offset'=>0,'page_size'=>5]);
        bcp_need(is_array($ids)&&count($ids)<5,'bounded synthetic cleanup');
        foreach($ids as $i){$e=GFAPI::get_entry($i);bcp_need(is_array($e)&&(int)$e['form_id']===$form,'cleanup identity');bcp_need(GFAPI::update_entry_field($i,1,''),'clear fixture reference');}
        bcp_need(GFAPI::delete_form($form),'delete only synthetic form');
    }
    foreach($owned as $p=>$_)if(is_file($p))unlink($p);
}
