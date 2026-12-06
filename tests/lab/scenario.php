<?php
// Batch C: real host uploads + explicit synthetic malformed-data controls.
// Disposable only; no licensed source, raw logs or credentials in observations.
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_EVENT_NAME') !== 'push' ||
    getenv('GITHUB_WORKFLOW') !== 'Focused WordPress engineering laboratory' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    getenv('BRC_LAB_DIR') !== '/tmp/brc-lab' || !class_exists('GFAPI') ||
    !defined('BDFGF_VERSION') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic experiment required');
}
use GFBulkRename\Flat_Zip_Download as Flat;
use GFBulkRename\No_Eligible_Files_Exception;
function bc_need($ok, $label) {
    if (!$ok || is_wp_error($ok)) { throw new RuntimeException($label); }
    return $ok;
}
function bc_form($label, $multi = true) {
    return (int)bc_need(GFAPI::add_form(['title'=>'Synthetic C '.$label,
        'fields'=>[['id'=>1,'type'=>'fileupload','label'=>'Files','multipleFiles'=>$multi,
            'storageType'=>$multi?'JSON':'','allowedExtensions'=>'txt','isRequired'=>true],
            ['id'=>2,'type'=>'text','label'=>'Fixture']],
        'button'=>['type'=>'text','text'=>'Submit']]),'form creation');
}
function bc_add($form, $raw) {
    $id=(int)bc_need(GFAPI::add_entry(['form_id'=>$form,'1'=>$raw]),'entry creation');
    bc_need((GFAPI::get_entry($id)['1']??null)===$raw,'raw roundtrip');
    return $id;
}
function bc_observe($form,$id,$expected,$sources=[]) {
    $entry=GFAPI::get_entry($id);
    $res=['observed'=>'NOT_PROVEN','members'=>0,'entry_unchanged'=>false,'sources_unchanged'=>false];
    try {
        $plan=Flat::plan($form,[$id]);
        $temp=Flat::write_verified_zip($plan);
        try {
            $z=new ZipArchive();
            bc_need($z->open($temp)===true,'ZIP open');
            try {
                $actual=[]; $dupe=false;
                for($i=0;$i<$z->numFiles;$i++){
                    $name=$z->getNameIndex($i); $bytes=$z->getFromIndex($i);
                    if(array_key_exists($name,$actual))$dupe=true;
                    $actual[$name]=$bytes;
                }
                $res['members']=$z->numFiles;
                ksort($actual);ksort($expected);
                $res['names_match']=!$dupe && array_keys($actual)===array_keys($expected);
                $res['bytes_match']=$actual===$expected;
                $res['hashes_match']=$res['names_match'] && array_map(fn($v)=>hash('sha256',$v),$actual)===array_map(fn($v)=>hash('sha256',$v),$expected);
                $res['observed']=$res['names_match'] && $res['bytes_match'] && $res['hashes_match'] && count($plan)===$z->numFiles?'EXACT_ZIP':'OTHER_ZIP';
            } finally {$z->close();}
        } finally {unlink($temp);}
    } catch (No_Eligible_Files_Exception $e) {$res['observed']='EMPTY';}
    catch (RuntimeException $e) {
        $res['observed']='REJECTED';
        $res['reject_reason']=match($e->getMessage()){
            'Invalid stored multi-file data'=>'MULTIFILE',
            'Invalid stored upload reference'=>'REFERENCE',
            'Unsupported file URL'=>'URL',
            'Invalid file path'=>'PATH',
            'Referenced upload missing or unreadable'=>'MISSING_OR_UNSAFE',
            'File URL outside configured upload directories'=>'OUTSIDE_ROOT',
            'Invalid stored upload URL'=>'INVALID_URL',
            default=>'OTHER'
        };
    }
    $res['entry_unchanged']=GFAPI::get_entry($id)===$entry;
    $res['sources_unchanged']=true;
    foreach($sources as $path=>$bytes)if(!is_file($path)||file_get_contents($path)!==$bytes)$res['sources_unchanged']=false;
    return $res;
}
function bc_case($name,$form,$raw,$expected,$sources=[]){
    $id=bc_add($form,$raw);
    $ob=\GFBulkRename\New_Identity_Crosscheck::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
    $row=['case'=>$name,'entry_id'=>$id]+bc_observe($form,$id,$expected,$sources);
    $row['observer_complete']=($ob['complete']??false)===true;
    $row['observer_count']=count($ob['occurrences']??[]);
    return $row;
}
function bc_submit($form,$paths,$multi) {
    $cmd=['curl','--silent','--show-error','--max-time','30','--write-out',"\n%{http_code}"];
    foreach($paths as $p){$cmd[]='--form';$cmd[]=($multi?'input_1[]':'input_1').'=@'.$p.';type=text/plain';}
    $cmd[]='--form';$cmd[]='input_2=Synthetic';
    $cmd[]='http://127.0.0.1:8080/index.php?rest_route=/gf/v2/forms/'.$form.'/submissions';
    $proc=proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes);
    if(!is_resource($proc))return ['status'=>0,'valid'=>false];
    fclose($pipes[0]);$raw=stream_get_contents($pipes[1]);fclose($pipes[1]);
    stream_get_contents($pipes[2]);fclose($pipes[2]);$rc=proc_close($proc);
    $pos=strrpos($raw,"\n");$http=$pos===false?0:(int)substr($raw,$pos+1);
    $data=$pos===false?null:json_decode(substr($raw,0,$pos),true);
    return ['status'=>$http,'valid'=>$rc===0 && is_array($data) && ($data['is_valid']??null)===true];
}
function bc_find($root,$name,$bytes) {
    if(!is_dir($root))return null;
    $found=[];
    foreach(new RecursiveIteratorIterator(new RecursiveDirectoryIterator($root,FilesystemIterator::SKIP_DOTS)) as $f){
        if($f->isFile()&&!$f->isLink()&&$f->getFilename()===$name&&file_get_contents($f->getPathname())===$bytes)$found[]=$f->getPathname();
    }
    return count($found)===1?$found[0]:null;
}

/** Map only for this synthetic witness, not a production resolver.
 * The oracle is upload input bytes + independently discovered actual path.
 * Never export path, URL, metadata values or third-party implementation.
 */
function bc_info_map($info,$url,$expected) {
    if(!is_array($info)||!is_string($info['path']??null)||!is_string($info['url']??null))return 'NO_PAIR';
    $path=rtrim($info['path'],'/');$root=rtrim($info['url'],'/');
    if($info['url']===$url&&$path===$expected)return 'EXACT_FILE';
    if(str_starts_with($url,$root.'/')){
        $relative=rawurldecode(substr($url,strlen($root)+1));
        if($path.'/'.$relative===$expected)return 'EXACT_ROOT';
    }
    return 'OTHER_PAIR';
}
function bc_meta_witness($form,$id,$url,$expected,$label) {
    $row=['case'=>$label,'info'=>'UNAVAILABLE','raw_meta'=>'UNAVAILABLE','current_root'=>'UNAVAILABLE',
        'without_entry'=>'UNAVAILABLE','physical_with_entry'=>'UNAVAILABLE','file_name_match'=>false];
    try{
        if(is_callable(['GF_Field_FileUpload','get_file_upload_path_info'])){
            $info=GF_Field_FileUpload::get_file_upload_path_info($url,$id);
            $row['info']=bc_info_map($info,$url,$expected);
            $row['file_name_match']=is_array($info)&&($info['file_name']??null)===basename($expected);
            $row['without_entry']=bc_info_map(GF_Field_FileUpload::get_file_upload_path_info($url),$url,$expected);
        }
        if(is_callable(['GF_Field_FileUpload','get_file_upload_path_meta_key_hash'])){
            $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($url);
            $meta=maybe_unserialize(gform_get_meta($id,$key));
            $row['raw_meta']=in_array($meta,[false,null,''],true)?'ABSENT':bc_info_map($meta,$url,$expected);
        }
        if(is_callable(['GF_Field_FileUpload','get_upload_root_info'])){
            $row['current_root']=bc_info_map(GF_Field_FileUpload::get_upload_root_info($form),$url,$expected);
        }
        if(is_callable(['GFFormsModel','get_physical_file_path'])){
            $method=new ReflectionMethod('GFFormsModel','get_physical_file_path');
            if($method->getNumberOfParameters()>=2){
                $physical=GFFormsModel::get_physical_file_path($url,$id);
                $row['physical_with_entry']=is_string($physical)&&$physical===$expected?'EXACT':'OTHER';
            }
        }
    }catch(Throwable $e){$row['api_error']=true;}
    return $row;
}
function bc_meta_mu($mu,$maps) {
    $mu_code="<?php\nif (get_bloginfo('name') === 'Synthetic BRC Lab' && home_url() === 'http://127.0.0.1:8080') {\n".
        'add_filter("gform_upload_path", static function($info,$form) {$maps='.var_export($maps,true).'; return $maps[(int)$form]??$info;},10,2);'."\n}\n";
    bc_need(file_put_contents($mu.'/gfbrc-batch-c-fixture.php',$mu_code)!==false,'fixture hook');
}
$lab=getenv('BRC_LAB_DIR');$wp=wp_upload_dir();
if(getenv('BRC_C_META_CHILD')==='1'){
    // Fresh PHP process after changing the trusted synthetic upload mapping.
    $f=json_decode(file_get_contents($lab.'/bc-meta-private.json'),true,512,JSON_THROW_ON_ERROR);
    $row=bc_meta_witness($f['form'],$f['id'],$f['url'],$f['old'],'HISTORICAL');
    $root=is_callable(['GF_Field_FileUpload','get_upload_root_info'])?GF_Field_FileUpload::get_upload_root_info($f['form']):null;
    $row['new_root_matches']=bc_info_map($root,$f['url'],$f['new'])==='EXACT_ROOT';
    $filtered=apply_filters('gform_upload_path',['path'=>$wp['basedir'],'url'=>$wp['baseurl']],$f['form']);
    $row['new_filter_matches']=bc_info_map($filtered,$f['url'],$f['new'])==='EXACT_ROOT';
    $row['entry_unchanged']=(GFAPI::get_entry($f['id'])['1']??null)===$f['raw'];
    $row['old_present']=is_file($f['old'])&&hash_file('sha256',$f['old'])===$f['sha'];
    $row['decoy_present']=is_file($f['new'])&&file_get_contents($f['new'])==='DECOY';
    $row['planner']=bc_observe($f['form'],$f['id'],[basename($f['old'])=>''])['observed'];
    $ob=\GFBulkRename\New_Identity_Crosscheck::observe($f['form'],[['id'=>$f['id'],'status'=>'active']],[],[]);
    $samples=\GFBulkRename\New_Identity_Crosscheck::sample_sources($f['form'],$ob);
    $row['observer_unknown']=count($samples)===1&&$samples[0]===null;
    bc_need(file_put_contents($lab.'/bc-meta-child-result.json',wp_json_encode($row))!==false,'child evidence');
    return;
}
function bc_child($lab,$fixture,$label){
    bc_need(file_put_contents($lab.'/bc-meta-private.json',wp_json_encode($fixture))!==false,'private fixture');
    $out=$lab.'/bc-meta-child-result.json';if(is_file($out))unlink($out);
    $cmd=[PHP_BINARY,getenv('BRC_WP_CLI'),'--path='.getenv('BRC_WP_PATH'),'--user=bootstrap_admin','--quiet','eval-file',__FILE__];
    $env=getenv();$env['BRC_C_META_CHILD']='1';
    $proc=proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes,null,$env);
    bc_need(is_resource($proc),'fresh child');
    fclose($pipes[0]);stream_get_contents($pipes[1]);fclose($pipes[1]);stream_get_contents($pipes[2]);fclose($pipes[2]);
    bc_need(proc_close($proc)===0&&is_file($out),'fresh child result');
    $row=json_decode(file_get_contents($out),true,512,JSON_THROW_ON_ERROR);$row['case']=$label;return $row;
}
$cases=[];$stage='FORMS';
try {
$forms=['DEFAULT'=>bc_form('metadata default'),'SEPARATE'=>bc_form('metadata separate slash'),
    'OVERLAP'=>bc_form('metadata overlap slash'),'LEGACY'=>bc_form('metadata legacy',false),
    'NOSLASH_SEPARATE'=>bc_form('metadata separate no slash'),'NOSLASH_OVERLAP'=>bc_form('metadata overlap no slash')];
$maps=[
    $forms['SEPARATE']=>['path'=>$lab.'/bc-meta-separate/','url'=>home_url('/bc-meta-separate/')],
    $forms['OVERLAP']=>['path'=>$lab.'/bc-meta-overlap/','url'=>rtrim($wp['baseurl'],'/').'/bc-meta-overlap/'],
    $forms['NOSLASH_SEPARATE']=>['path'=>$lab.'/bc-no-separate','url'=>home_url('/bc-no-separate')],
    $forms['NOSLASH_OVERLAP']=>['path'=>$lab.'/bc-no-overlap','url'=>rtrim($wp['baseurl'],'/').'/bc-no-overlap']
];
foreach($maps as $m)bc_need(wp_mkdir_p($m['path']),'custom directory');
$mu=WPMU_PLUGIN_DIR;bc_need(wp_mkdir_p($mu),'mu directory');bc_meta_mu($mu,$maps);
add_filter('gform_upload_path',static fn($info,$form)=>$maps[(int)$form]??$info,10,2);
update_option('gravityformsaddon_gravityformswebapi_settings',['enabled'=>'1']);
$historical=null;
foreach($forms as $label=>$form){
    $stage=$label;
    $name='bc-native-'.$form.'.txt';$bytes="host-meta-$form\n";
    $input=$lab.'/bc-meta-input-'.$form;bc_need(wp_mkdir_p($input),'input directory');
    $p=$input.'/'.$name;file_put_contents($p,$bytes);
    $submit=bc_submit($form,[$p],$label!=='LEGACY');
    $row=['case'=>$label,'submitted'=>$submit['valid'],'host_exact'=>false];
    if($submit['valid']){
        $total=0;$entries=GFAPI::get_entries($form,['status'=>'active'],null,['offset'=>0,'page_size'=>5],$total);
        if(is_array($entries)&&count($entries)===1&&(int)$total===1){
            $entry=$entries[0];$id=(int)$entry['id'];$raw=$entry['1']??null;
            $field=GFAPI::get_field($form,1);$urls=$field->to_array($raw);
            $root=$maps[$form]['path']??$wp['basedir'];$actual=bc_find($root,$name,$bytes);
            $row['host_exact']=is_string($actual)&&is_array($urls)&&count($urls)===1;
            if($row['host_exact']){
                $row+=bc_meta_witness($form,$id,$urls[0],$actual,$label);
                if(isset($maps[$form])){
                    $url=$urls[0];$config=$maps[$form];
                    $expected_url=rtrim($config['url'],'/').'/'.$name;
                    $row['url_shape']=$url===$expected_url?'SEPARATED':($url===rtrim($config['url'],'/').$name?'JOINED':'OTHER');
                    $row['disk_shape']=$actual===rtrim($config['path'],'/').'/'.$name?'EXACT':'OTHER';
                    $row['configured_pair']=bc_info_map($config,$url,$actual);
                    $sentinel='bc-unused-sentinel-'.$form.'.txt';
                    try{
                        $target=GFFormsModel::get_file_upload_path($form,$sentinel);
                        $row['upload_target']=bc_info_map($target,rtrim($config['url'],'/').'/'.$sentinel,rtrim($config['path'],'/').'/'.$sentinel);
                    }catch(Throwable $e){$row['upload_target']='THREW';}
                }
                $row['planner']=bc_observe($form,$id,[$name=>$bytes],[$actual=>$bytes])['observed'];
                if($label==='OVERLAP'&&($row['url_shape']??null)==='SEPARATED'&&($row['configured_pair']??null)==='EXACT_ROOT'){
                    // Actual host-generated URL with a matching, wrong WP file.
                    $relative_wp=substr(parse_url($urls[0],PHP_URL_PATH),strlen(rtrim(parse_url($wp['baseurl'],PHP_URL_PATH),'/'))+1);
                    bc_need(str_starts_with($relative_wp,'bc-meta-overlap/'),'valid decoy URL');
                    $wp_decoy=$wp['basedir'].'/'.$relative_wp;
                    bc_need(wp_mkdir_p(dirname($wp_decoy))&&!file_exists($wp_decoy),'decoy directory');
                    file_put_contents($wp_decoy,'DECOY');
                    try{
                        $d=bc_observe($form,$id,[$name=>$bytes],[$actual=>$bytes,$wp_decoy=>'DECOY']);
                        $ob=\GFBulkRename\New_Identity_Crosscheck::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
                        $before=\GFBulkRename\New_Identity_Crosscheck::sample_sources($form,$ob);
                        $classification='UNAVAILABLE';
                        try{
                            $plan=Flat::plan($form,[$id]);
                            $diag=\GFBulkRename\New_Identity_Crosscheck::evaluate($ob,[$id],$plan,$before,\GFBulkRename\New_Identity_Crosscheck::sample_sources($form,$ob),\GFBulkRename\New_Identity_Crosscheck::stable_entries($form,$ob));
                            $classification=$diag['classification'];
                        }catch(Throwable $e){}
                        $cases[]=['case'=>'VALID_HOST_DECOY','observed'=>$d['observed'],'diagnostic'=>$classification,'sources_unchanged'=>$d['sources_unchanged']];
                    }finally{unlink($wp_decoy);}
                    $relative=substr($urls[0],strlen(rtrim($maps[$form]['url'],'/'))+1);
                    bc_need($relative!==''&&!str_contains($relative,'..'),'historical relative');
                    $new_root=$lab.'/bc-meta-remapped';$new=$new_root.'/'.rawurldecode($relative);
                    bc_need(wp_mkdir_p(dirname($new)),'remapped directory');
                    file_put_contents($new,'DECOY');
                    $historical=['form'=>$form,'id'=>$id,'url'=>$urls[0],'old'=>$actual,'new'=>$new,'raw'=>$raw,'sha'=>hash('sha256',$bytes)];
                    $changed=$maps;$changed[$form]['path']=$new_root.'/';
                }
            }
        }
    }
    if($row['host_exact']){
        $ob=\GFBulkRename\New_Identity_Crosscheck::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
        $samples=\GFBulkRename\New_Identity_Crosscheck::sample_sources($form,$ob);
        $row['observer_exact']=count($samples)===1&&($samples[0]['sha256']??null)===hash('sha256',$bytes);
        $row['expected_behavior']=in_array($label,['DEFAULT','SEPARATE','OVERLAP','LEGACY'],true)
            ? ($row['planner']==='EXACT_ZIP'&&$row['observer_exact'])
            : ($row['planner']==='REJECTED'&&!$row['observer_exact']);
    }
    $cases[]=$row;
}
if($historical!==null){
    $stage='HISTORICAL';
    bc_meta_mu($mu,$changed);
    $cases[]=bc_child($lab,$historical,'HISTORICAL_REMAP');
    // Simulate unavailable original in a disposable fixture, never real data.
    $old=$historical['old'];$held=$old.'.bc-held';bc_need(rename($old,$held),'hold original');
    try{$cases[]=bc_child($lab,$historical,'HISTORICAL_MISSING');}
    finally{bc_need(rename($held,$old),'restore original');}
    $cases[]=['case'=>'RESTORED','host_exact'=>hash_file('sha256',$old)===$historical['sha']];
    bc_meta_mu($mu,$maps);
}
 } catch(Throwable $e) {
    $cases[]=['case'=>'HARNESS_ERROR','stage'=>$stage];throw $e;
 } finally {
    $report=['scenario'=>'batch-c-bounded-current-root-repair','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$cases];
    // Retain outcome-bearing bounded fields, not verbose host API diagnostics.
    foreach($report['cases'] as &$case){
        foreach(['raw_meta','without_entry','current_root','physical_with_entry','configured_pair','upload_target','disk_shape','file_name_match','info','new_filter_matches','new_root_matches'] as $k)unset($case[$k]);
    }
    unset($case);
    $payload=wp_json_encode($report);bc_need(strlen($payload)<=4096,'bounded report size');
    bc_need(file_put_contents($lab.'/focused-result.json',$payload)!==false,'report write');
 }
