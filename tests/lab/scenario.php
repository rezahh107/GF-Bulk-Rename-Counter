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
use GFBulkRename\New_Identity_Crosscheck as Check;

// Fresh process: observe the actual GF configured root and saved native mapping.
// The expected physical originals were located independently from input bytes.
if(getenv('BRC_URL_REMAP_CHILD')==='1'){
    $f=json_decode(file_get_contents($lab.'/url-remap-private.json'),true,512,JSON_THROW_ON_ERROR);
    $form=$f['form'];$id=$f['id'];
    $pair=GF_Field_FileUpload::get_upload_root_info($form);
    bcp_need(rtrim($pair['url'],'/')===rtrim($f['url'],'/')&&rtrim($pair['path'],'/')===rtrim($f['path'],'/'),'actual fresh GF URL change');
    $entry=GFAPI::get_entry($id);
    bcp_need($entry===$f['entry'],'original Entry unchanged');
    $refs=GFAPI::get_field($form,1)->to_array($entry['1']);
    $ob=Check::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
    bcp_need(($ob['complete']??false)===true&&count($ob['occurrences'])===count($refs),'actual Diagnostic observation inventory');
    $samples=Check::sample_sources($form,$ob);
    $exact=0;$saved=0;$observed=0;$unknown=0;
    foreach($refs as $index=>$url){
        $name=rawurldecode(basename(parse_url($url,PHP_URL_PATH)));
        bcp_need(isset($f['originals'][$name]),'independent original name');
        $original=$f['originals'][$name];
        $native=GFFormsModel::get_physical_file_path($url,$id);
        if(is_string($native)&&realpath($native)===realpath($original)&&hash_file('sha256',$native)===hash_file('sha256',$original))$exact++;
        $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($url);
        $meta=maybe_unserialize(gform_get_meta($id,$key));
        if(is_array($meta)&&$meta===$f['saved'][$key])$saved++;
        $sample=$samples[$index]??null;
        if($sample===null)$unknown++;
        elseif(($sample['sha256']??null)===hash_file('sha256',$original)&&($sample['size']??null)===filesize($original))$observed++;
    }
    $verdict=Check::evaluate($ob,[$id],[],$samples,Check::sample_sources($form,$ob),Check::stable_entries($form,$ob));
    $row=['count'=>count($refs),'native_exact'=>$exact,'saved_unchanged'=>$saved,'observer_exact'=>$observed,'observer_unknown'=>$unknown,
        'empty_plan_diagnostic'=>$verdict['classification']];
    bcp_need(file_put_contents($lab.'/url-remap-child.json',wp_json_encode($row))!==false,'bounded child observation');
    return;
}
function h_native(string $lab,array $f): array {
    $private=$lab.'/url-remap-private.json';$result=$lab.'/url-remap-child.json';
    bcp_need(file_put_contents($private,wp_json_encode($f))!==false&&chmod($private,0600),'private fixture');
    if(is_file($result))unlink($result);
    $env=getenv();$env['BRC_URL_REMAP_CHILD']='1';
    $cmd=[PHP_BINARY,getenv('BRC_WP_CLI'),'--path='.getenv('BRC_WP_PATH'),'--user=bootstrap_admin','--quiet','eval-file',__FILE__];
    $p=proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes,null,$env);
    bcp_need(is_resource($p),'fresh host process');fclose($pipes[0]);stream_get_contents($pipes[1]);fclose($pipes[1]);
    stream_get_contents($pipes[2]);fclose($pipes[2]);$rc=proc_close($p);
    unlink($private);bcp_need($rc===0&&is_file($result),'fresh native mapping witness');
    $data=json_decode(file_get_contents($result),true,512,JSON_THROW_ON_ERROR);unlink($result);return $data;
}
$keys=['gf_bulk_rename_options','gf_bulk_rename_per_form_rules','gravityformsaddon_gravityformswebapi_settings'];
$before=array_map(static fn($k)=>get_option($k,false),$keys);
$mu=WPMU_PLUGIN_DIR.'/gfbrc-focused-url-remap.php';
$forms=[];$owned=[];$session=null;$user=null;$rows=[];$maps=[];
function h_report(string $lab,array $rows): void {
    bcp_need(file_put_contents($lab.'/focused-result.json',wp_json_encode(['scenario'=>'gfbrc9-historical-url-remap','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$rows]))!==false,'bounded observations');
}
try{
    bcp_need(!file_exists($mu)&&wp_mkdir_p(dirname($mu)),'isolated fixture hook');
    update_option($keys[0],['form_id'=>0,'counter_field_id'=>0]);update_option($keys[1],[]);update_option($keys[2],['enabled'=>'1']);
    $user=get_user_by('login','bootstrap_admin');bcp_need($user,'disposable fixture actor');
    wp_set_current_user((int)$user->ID);
    $expires=time()+1800;$session=WP_Session_Tokens::get_instance((int)$user->ID)->create($expires);
    $logged=wp_generate_auth_cookie((int)$user->ID,$expires,'logged_in',$session);$_COOKIE[LOGGED_IN_COOKIE]=$logged;
    $cookie=AUTH_COOKIE.'='.wp_generate_auth_cookie((int)$user->ID,$expires,'auth',$session).'; '.LOGGED_IN_COOKIE.'='.$logged;
    foreach(['ADMITTED','NO_CURRENT_URL_ADMISSION'] as $case){
        $form=bcp_form('URL change '.$case,true);$forms[]=$form;
        $leaf='gfbrc-url-remap-'.$form;
        $root=rtrim($wp['basedir'],'/').'/'.$leaf.'/';
        $old_url=$case==='ADMITTED'?rtrim($wp['baseurl'],'/').'/'.$leaf.'/':home_url('/synthetic-old-'.$form.'/');
        $new_url=home_url('/synthetic-current-'.$form.'/');
        bcp_need(wp_mkdir_p($root),'configured physical root');
        $maps[$form]=['path'=>$root,'url'=>$old_url];bcp_mu($mu,$maps);
        $expected=['url-alpha.txt'=>"AAAA-original\n",'url-beta.txt'=>"BBBB-original\n"];
        $dir=$lab.'/url-remap-input-'.$form;bcp_need(wp_mkdir_p($dir),'independent input directory');
        $inputs=[];$originals=[];$sources=[];
        foreach($expected as $n=>$bytes){$p=$dir.'/'.$n;bcp_need(file_put_contents($p,$bytes)===strlen($bytes),'input bytes');$inputs[]=$p;$owned[$p]=true;}
        bcp_submit($form,$inputs,true);
        $total=0;$entries=GFAPI::get_entries($form,['status'=>'active'],null,['offset'=>0,'page_size'=>5],$total);
        bcp_need(is_array($entries)&&count($entries)===1&&(int)$total===1,'genuine GF upload Entry');
        $entry=$entries[0];$id=(int)$entry['id'];$refs=GFAPI::get_field($form,1)->to_array($entry['1']);
        bcp_need(is_array($refs)&&count($refs)===2,'genuine upload references');
        foreach($expected as $n=>$bytes){
            $p=bcp_find($root,$n,$bytes);
            bcp_need(wp_normalize_path($p)===wp_normalize_path($root.$n),'independent physical identity');
            $originals[$n]=$p;$sources[$p]=$bytes;$owned[$p]=true;
        }
        $saved=[];
        foreach($refs as $ref){
            $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($ref);
            $m=maybe_unserialize(gform_get_meta($id,$key));
            bcp_need(is_array($m)&&rtrim($m['path'],'/')===rtrim($root,'/')&&rtrim($m['url'],'/')===rtrim($old_url,'/'),'actual host saved mapping');
            $saved[$key]=$m;
        }
        $selected=['action'=>'gfbrc_flat_zip_download','form_id'=>$form,'_wpnonce'=>wp_create_nonce('gfbrc_independent_flat_zip_'.$form),'entry_ids'=>[$id]];
        $new=['form_id'=>$form,'_wpnonce'=>wp_create_nonce('gfbrc_new_'.$form)];
        $new_request=static fn(string $action,array $extra=[])=>h_request('admin-ajax.php',$new+['action'=>'gfbrc_new_'.$action]+$extra,$cookie);
        h_zip(h_request('admin-post.php',$selected,$cookie),$expected);
        bcp_need(h_state($form)===[null,null],'fresh fixture NEW state');
        // Change only the GF URL mapping; the original physical files stay fixed.
        $maps[$form]['url']=$new_url;bcp_mu($mu,$maps);
        $native=h_native($lab,['form'=>$form,'id'=>$id,'url'=>$new_url,'path'=>$root,'entry'=>$entry,'originals'=>$originals,'saved'=>$saved]);
        $row=['case'=>$case,'physical_unchanged'=>true,'current_selected_exact'=>true]+$native;
        $rows[]=$row;h_report($lab,$rows);
        bcp_need($native['native_exact']===2&&$native['saved_unchanged']===2,'authentic native historical identity');
        if($case==='ADMITTED'){
            // The old reference still maps independently through WP uploads.
            bcp_need($native['observer_exact']===2&&$native['observer_unknown']===0,'admitted Diagnostic source identity');
            h_zip(h_request('admin-post.php',$selected,$cookie),$expected);
            $p=$new_request('prepare');$data=json_decode($p['body'],true,512,JSON_THROW_ON_ERROR);
            bcp_need($p['status']===200&&($data['success']??null)===true&&($data['data']['files']??null)===2&&
                ($data['data']['entries']??null)===1&&($data['data']['diagnostic']['classification']??null)==='NO_OBSERVED_MISMATCH','actual admitted NEW Diagnostic');
            $op=$data['data']['op'];$hash=h_zip($new_request('download',['operation'=>$op]),$expected);
            $state=h_state($form);
            bcp_need($state[0]===['schema'=>1,'rev'=>0,'known'=>[],'covered'=>[]]&&
                ($state[1]['status']??null)==='ready'&&($state[1]['ids']??null)===[$id]&&
                strtoupper($state[1]['zip_sha']??'')===$hash,'NEW ready without ACK');
            $row+=['historical_selected_exact'=>true,'historical_new_exact'=>true,'diagnostic'=>'NO_OBSERVED_MISMATCH','coverage_unchanged'=>true,'ready_not_ack'=>true];
        }else{
            // Physical containment and native metadata alone do not independently
            // admit the old URL. Keep the existing boundary, not a new root grant.
            bcp_need($native['observer_unknown']===2&&$native['empty_plan_diagnostic']==='INCONCLUSIVE','unadmitted source remains unknown');
            h_error(h_request('admin-post.php',$selected,$cookie),false);
            h_error($new_request('prepare'),true);
            $state=h_state($form);
            bcp_need($state[0]===['schema'=>1,'rev'=>0,'known'=>[],'covered'=>[]]&&
                ($state[1]['status']??null)==='idle','no NEW generation or ACK admitted');
            $row+=['selected_rejected'=>true,'new_prepare_rejected'=>true,'http_status'=>422,'no_zip'=>true,'coverage_unchanged'=>true,'no_generation'=>true];
        }
        bcp_need(GFAPI::get_entry($id)===$entry,'original Entry preserved');bcp_sources($sources);
        $row+=['entry_unchanged'=>true,'source_unchanged'=>true];
        $rows[count($rows)-1]=$row;h_report($lab,$rows);
    }
}finally{
    if(is_file($mu))unlink($mu);
    if($session!==null&&$user)WP_Session_Tokens::get_instance((int)$user->ID)->destroy($session);
    foreach($keys as $i=>$k){if($before[$i]===false)delete_option($k);else update_option($k,$before[$i]);}
    foreach($forms as $form){
        delete_option('gfbrc_new_coverage_'.$form);delete_option('gfbrc_new_pending_'.$form);
        $ids=GFAPI::get_entry_ids($form,[],null,['offset'=>0,'page_size'=>5]);bcp_need(is_array($ids)&&count($ids)<5,'bounded fixture cleanup');
        foreach($ids as $id){$e=GFAPI::get_entry($id);bcp_need(is_array($e)&&(int)$e['form_id']===$form,'cleanup identity');bcp_need(GFAPI::update_entry_field($id,1,''),'clear synthetic reference');}
        bcp_need(GFAPI::delete_form($form),'synthetic form cleanup');
    }
    foreach($owned as $p=>$_)if(is_file($p))unlink($p);
    foreach(['url-remap-private.json','url-remap-child.json'] as $p)if(is_file($lab.'/'.$p))unlink($lab.'/'.$p);
}
