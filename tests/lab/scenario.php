<?php
// Dedicated disposable experiment. Record observations before checking policy.
use GFBulkRename\Flat_Zip_Download as Flat;
global $gfbrc_delq_lab,$gfbrc_delq_repo,$gfbrc_delq_rows,$gfbrc_delq_failed;
$gfbrc_delq_lab=getenv('BRC_LAB_DIR');
$gfbrc_delq_repo=getenv('GITHUB_WORKSPACE');
$gfbrc_delq_rows=[];
$gfbrc_delq_failed=false;
function gfbrc_delq_witness($row) {
    global $gfbrc_delq_rows,$gfbrc_delq_lab,$gfbrc_delq_repo;
    $gfbrc_delq_rows[]=$row;
    $data=['scenario'=>'iss56-006-four-state-qualification','scenario_source_sha256'=>hash_file('sha256',$gfbrc_delq_repo.'/tests/lab/scenario.php'),'cases'=>$gfbrc_delq_rows];
    if(file_put_contents($gfbrc_delq_lab.'/focused-result.json',json_encode($data,JSON_THROW_ON_ERROR))===false)throw new RuntimeException('witness write');
}
function gfbrc_delq_check($ok){if(!$ok||is_wp_error($ok))throw new RuntimeException('qualification setup/control failure');return $ok;}
function gfbrc_delq_observed_error(Throwable $e) {
    $kind=$e->getMessage()==='Inconsistent deleted-file flag and URL list'?'REJECTED_CONTRADICTION':'OTHER_ERROR';
    return ['result'=>$kind,'error_type'=>strtoupper(str_replace('\\','_',get_class($e))),'error_line'=>$e->getLine()];
}
function gfbrc_delq_step_error($case,$stage,Throwable $e){
    global $gfbrc_delq_failed;
    $gfbrc_delq_failed=true;
    gfbrc_delq_witness(['case'=>$case,'stage'=>$stage]+gfbrc_delq_observed_error($e));
}
function gfbrc_delq_blob($p){$s=file_get_contents($p);return sha1('blob '.strlen($s)."\0".$s);}
function gfbrc_delq_meta($id){return [gform_get_meta($id,'bdfgf_files_deleted'),maybe_unserialize(gform_get_meta($id,'bdfgf_deleted_file_urls'))];}
function gfbrc_delq_normalized($m){return [in_array($m[0],[true,1,'1'],true),in_array($m[1],[false,null,''],true)?[]:$m[1]];}
function gfbrc_delq_rep($v){return $v===null?'NULL':($v===false?'BOOL_FALSE':($v===true?'BOOL_TRUE':($v===0?'INT_0':($v===1?'INT_1':($v==='0'?'STR_0':($v==='1'?'STR_1':($v===''?'EMPTY_STR':'OTHER')))))));}
try {
    gfbrc_delq_check(defined('WP_CLI')&&WP_CLI&&getenv('GITHUB_EVENT_NAME')==='push'&&getenv('GITHUB_WORKFLOW')==='Focused WordPress engineering laboratory'&&$gfbrc_delq_lab==='/tmp/brc-lab'&&get_bloginfo('name')==='Synthetic BRC Lab'&&home_url()==='http://127.0.0.1:8080'&&BDFGF_VERSION==='4.2.0');
    $base=WP_PLUGIN_DIR.'/bulk-download-for-gravity-forms/lib/Actions/';
    gfbrc_delq_check(gfbrc_delq_blob($base.'BulkDownload.php')==='77df109a1ad6d74c019f37bd419d178cae64d9e5');
    gfbrc_delq_check(gfbrc_delq_blob($base.'BulkDelete.php')==='127993f7ed856d668e7b8ea973b524b49acf98d4');
    gfbrc_delq_check(gfbrc_delq_blob(WP_PLUGIN_DIR.'/gf-bulk-rename-counter/includes/class-flat_zip_download.php')==='d9cdfa2d565c0379884cf1061c3f1b2ee0a6d3dd');
    gfbrc_delq_check(gfbrc_delq_blob($gfbrc_delq_repo.'/tests/production-candidate/recent-evidence.php')==='4ca61e85650a11b1d464067be985ad75f860202f');
    require_once $gfbrc_delq_repo.'/tests/production-candidate/recent-evidence.php';
    gfbrc_delq_check(function_exists('gfbrc_recent_oracle_entries')&&class_exists('BDFGF\Actions\BulkDownload'));
    // Source locator only, no licensed source text leaves the runner.
    foreach(['gform_get_meta','gform_update_meta'] as $fn){
        $f=new ReflectionFunction($fn);
        gfbrc_delq_check(str_starts_with(realpath($f->getFileName()),realpath(WP_PLUGIN_DIR.'/gravityforms').'/'));
        gfbrc_delq_witness(['case'=>'GF_API','stage'=>strtoupper($fn),'result'=>'SOURCE_BOUND','file_sha256'=>strtoupper(hash_file('sha256',$f->getFileName())),'start'=>$f->getStartLine(),'end'=>$f->getEndLine()]);
    }
    gfbrc_delq_witness(['case'=>'GLOBAL','stage'=>'SETUP','result'=>'READY','source_pins'=>true]);
} catch(Throwable $e){gfbrc_delq_step_error('GLOBAL','SETUP',$e);throw $e;}
$private=$gfbrc_delq_lab.'/deletion-private';
gfbrc_delq_check(wp_mkdir_p($private));
$upload=wp_upload_dir();
$root=$upload['basedir'].'/gfbrc-deletion-qualification';
$urlroot=$upload['baseurl'].'/gfbrc-deletion-qualification';
gfbrc_delq_check(!file_exists($root)&&wp_mkdir_p($root));
foreach([['A',0,false],['B',1,true],['C',0,true],['D',1,false]] as [$case,$flag,$listed]){
    $stage='FIXTURE';
    try {
        $form=(int)gfbrc_delq_check(GFAPI::add_form(['title'=>'Synthetic deletion case '.$case,'fields'=>[['id'=>1,'type'=>'fileupload','label'=>'Target'],['id'=>2,'type'=>'fileupload','label'=>'Survivor','multipleFiles'=>true]],'button'=>['type'=>'text','text'=>'Submit']]));
        gfbrc_delq_check($form>0);
        $target=strtolower($case).'-target.txt';$survivor=strtolower($case).'-survivor.txt';
        $t=$root.'/'.$target;$s=$root.'/'.$survivor;$tu=$urlroot.'/'.$target;$su=$urlroot.'/'.$survivor;
        $tb="Synthetic target $case\n";$sb="Synthetic survivor $case\n";
        gfbrc_delq_check(file_put_contents($t,$tb)===strlen($tb)&&file_put_contents($s,$sb)===strlen($sb));
        $id=(int)gfbrc_delq_check(GFAPI::add_entry(['form_id'=>$form,'status'=>'active','1'=>$tu,'2'=>wp_json_encode([$su])]));
        gfbrc_delq_check($id>0);
        $initial=GFAPI::get_entry($id);
        gfbrc_delq_check(is_array($initial)&&($initial['1']??null)===$tu&&json_decode($initial['2']??'',true)===[$su]);
        $original_meta=gfbrc_delq_meta($id);
        // Explicit synthetic markers, not a claim of physical deletion.
        gform_update_meta($id,'bdfgf_files_deleted',$flag,$form);
        gform_update_meta($id,'bdfgf_deleted_file_urls',$listed?[$tu]:[],$form);
        $before=gfbrc_delq_meta($id);
        $norm=gfbrc_delq_normalized($before);
        gfbrc_delq_check(in_array($before[0],[0,'0',false,null,'',1,'1',true],true)&&$norm===[$flag===1,$listed?[$tu]:[]]);
        gfbrc_delq_witness(['case'=>$case,'stage'=>'FIXTURE','result'=>'READY','form_id'=>$form,'entry_id'=>$id,'flag_repr'=>gfbrc_delq_rep($before[0]),'listed'=>$listed,'list_count'=>count($norm[1]),'source_count'=>2,'target_sha256'=>strtoupper(hash_file('sha256',$t)),'survivor_sha256'=>strtoupper(hash_file('sha256',$s))]);
    }catch(Throwable $e){gfbrc_delq_step_error($case,$stage,$e);continue;}
    try {
        $native=new BDFGF\Actions\BulkDownload();
        $files=$native->get_uploaded_files([1,2],[$id],GFAPI::get_form($form));
        gfbrc_delq_check(is_array($files)&&isset($files[$id])&&is_array($files[$id]));
        $paths=array_values($files[$id]);
        gfbrc_delq_witness(['case'=>$case,'stage'=>'NATIVE','result'=>'OBSERVED','count'=>count($paths),'target'=>in_array($t,$paths,true),'survivor'=>in_array($s,$paths,true),'only_known'=>count(array_diff($paths,[$t,$s]))===0]);
    }catch(Throwable $e){gfbrc_delq_step_error($case,'NATIVE',$e);}
    $zip=null;
    try{
        $plan=Flat::plan($form,[$id]);
        $sources=array_column($plan,'source');
        gfbrc_delq_witness(['case'=>$case,'stage'=>'PRODUCT_PLAN','result'=>'ACCEPTED','count'=>count($plan),'target'=>in_array($t,$sources,true),'survivor'=>in_array($s,$sources,true),'only_known'=>count(array_diff($sources,[$t,$s]))===0]);
        $zip=Flat::write_verified_zip($plan);
        $z=new ZipArchive();gfbrc_delq_check($z->open($zip)===true);
        $members=[];
        try{for($i=0;$i<$z->numFiles;$i++)$members[$z->getNameIndex($i)]=$z->getFromIndex($i);$count=$z->numFiles;}finally{$z->close();}
        $valid=true;foreach($members as $name=>$bytes){if(!isset([$target=>$tb,$survivor=>$sb][$name])||[$target=>$tb,$survivor=>$sb][$name]!==$bytes)$valid=false;}
        gfbrc_delq_witness(['case'=>$case,'stage'=>'PRODUCT_ZIP','result'=>'OBSERVED','count'=>$count,'target'=>isset($members[$target]),'survivor'=>isset($members[$survivor]),'bytes_exact'=>$valid&&count($members)===$count]);
        gfbrc_delq_check(copy($zip,$private.'/'.$case.'.zip'));
    }catch(Throwable $e){
        $facts=gfbrc_delq_observed_error($e);
        gfbrc_delq_witness(['case'=>$case,'stage'=>'PRODUCT_RESULT','zip_created'=>$zip!==null]+$facts);
        if($facts['result']!=='REJECTED_CONTRADICTION')$gfbrc_delq_failed=true;
    }finally{if(is_string($zip)&&is_file($zip))gfbrc_delq_check(unlink($zip));}
    try{
        $oracle=gfbrc_recent_oracle_entries($form,false,$root,$urlroot);
        gfbrc_delq_check(count($oracle)===1&&$oracle[0]['id']===$id&&$oracle[0]['form_id']===$form);
        $occ=$oracle[0]['occurrences'];$names=array_column($occ,'candidate');
        gfbrc_delq_witness(['case'=>$case,'stage'=>'ORACLE','result'=>'OBSERVED','count'=>count($occ),'target'=>in_array($target,$names,true),'survivor'=>in_array($survivor,$names,true)]);
        gfbrc_delq_check(file_put_contents($private.'/'.$case.'.json',json_encode($occ,JSON_THROW_ON_ERROR))!==false);
    }catch(Throwable $e){gfbrc_delq_step_error($case,'ORACLE',$e);}
    try{
        clearstatcache(true);
        $files_ok=hash_file('sha256',$t)===hash('sha256',$tb)&&hash_file('sha256',$s)===hash('sha256',$sb);
        $entry_ok=GFAPI::get_entry($id)===$initial;
        $metadata_ok=gfbrc_delq_meta($id)===$before;
        // Restore initial metadata via native GF API, then independently reread.
        foreach(['bdfgf_files_deleted','bdfgf_deleted_file_urls'] as $i=>$key){
            if(in_array($original_meta[$i],[false,null,''],true))gform_delete_meta($id,$key);
            else gform_update_meta($id,$key,$original_meta[$i],$form);
        }
        $restored=gfbrc_delq_normalized(gfbrc_delq_meta($id))===gfbrc_delq_normalized($original_meta);
        gfbrc_delq_witness(['case'=>$case,'stage'=>'PRESERVATION','files_unchanged'=>$files_ok,'entry_unchanged'=>$entry_ok,'metadata_unchanged'=>$metadata_ok,'restored'=>$restored]);
        if(!$files_ok||!$entry_ok||!$metadata_ok||!$restored)$gfbrc_delq_failed=true;
    }catch(Throwable $e){gfbrc_delq_step_error($case,'PRESERVATION',$e);}
}
if($gfbrc_delq_failed)throw new RuntimeException('One or more observed stages incomplete; see bounded evidence.');
