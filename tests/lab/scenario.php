<?php
// PR53-004: real concurrent effective-option drift at the final Recent N manifest boundary.
// No real data; a child WP-CLI process persists a changed option on the same disposable DB.
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_EVENT_NAME') !== 'push' ||
    getenv('GITHUB_WORKFLOW') !== 'Focused WordPress engineering laboratory' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    wp_using_ext_object_cache() || !class_exists('GFAPI') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic experiment required');
}
use GFBulkRename\Flat_Zip_Download as Flat;
use GFBulkRename\Recent_Download as Recent;
function lab_need($condition, $message) { if (!$condition || is_wp_error($condition)) throw new RuntimeException($message); return $condition; }
function lab_change($key, $value) {
    $cmd = [PHP_BINARY, getenv('BRC_WP_CLI'), '--path='.getenv('BRC_WP_PATH'), '--quiet', 'option', 'update', $key, wp_json_encode($value), '--format=json'];
    $p = proc_open($cmd, [0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']], $pipes);
    lab_need(is_resource($p), 'option writer start');
    fclose($pipes[0]); stream_get_contents($pipes[1]); fclose($pipes[1]); stream_get_contents($pipes[2]); fclose($pipes[2]);
    lab_need(proc_close($p) === 0, 'option writer failed');
}
function lab_observe($form, $id, $plan) {
    try { Recent::assert_manifest($form, 50, [$id], $plan); return 'ACCEPTED'; }
    catch (RuntimeException $e) {
        if ($e->getMessage() !== 'Recent N changed, expired or was already used. Check again before downloading.') throw $e;
        return 'REJECTED_STALE';
    }
}
function lab_zip($plan, $name, $bytes) {
    $file=Flat::write_verified_zip($plan);
    try {
        $z=new ZipArchive(); lab_need($z->open($file) === true, 'zip open');
        try { lab_need($z->numFiles===1 && $z->getNameIndex(0)===$name && $z->getFromIndex(0)===$bytes,'independent ZIP mismatch'); }
        finally { $z->close(); }
    } finally { unlink($file); }
}
$root=getenv('BRC_LAB_DIR');
$legacy='gf_bulk_rename_options'; $rules='gf_bulk_rename_per_form_rules';
$form=lab_need(GFAPI::add_form(['title'=>'Focused naming freshness','fields'=>[['id'=>1,'type'=>'fileupload','label'=>'File'],['id'=>5,'type'=>'text','label'=>'Counter'],['id'=>6,'type'=>'text','label'=>'Alternate']],'button'=>['type'=>'text','text'=>'Submit']]),'form');
$form=(int)$form;
$bytes="Focused synthetic source\n";
$upload=wp_upload_bits('focused-source.txt',null,$bytes);
lab_need(empty($upload['error']),'upload');
$id=(int)lab_need(GFAPI::add_entry(['form_id'=>$form,'1'=>$upload['url'],'5'=>'125','6'=>'789']),'entry');
$entry=GFAPI::get_entry($id); $source_hash=hash_file('sha256',$upload['file']);
$old=['form_id'=>0,'counter_field_id'=>5]; $new=['form_id'=>0,'counter_field_id'=>6];
update_option($legacy,$old); update_option($rules,[]);
$plan=Flat::plan($form,[$id]);
lab_need(count($plan)===1 && $plan[0]['name']==='d125.txt','baseline plan');
lab_zip($plan,'d125.txt',$bytes);
$unchanged=lab_observe($form,$id,$plan);
lab_need($unchanged==='ACCEPTED','healthy unchanged rejected');
lab_change('gfbrc_focused_unrelated',['value'=>1]);
$unrelated=lab_observe($form,$id,$plan);
lab_need($unrelated==='ACCEPTED','unrelated change rejected');
lab_change($legacy,$new);
// Independent database read proves committed new setting; not used as the product oracle.
global $wpdb;
$actual=maybe_unserialize($wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name=%s",$legacy)));
lab_need($actual===$new,'writer state mismatch');
$cached=get_option($legacy);
$drift=lab_observe($form,$id,$plan);
wp_cache_delete('alloptions','options'); wp_cache_delete('notoptions','options'); wp_cache_delete($legacy,'options');
$fresh=get_option($legacy);
lab_need($fresh===$new,'fresh effective option mismatch');
$fresh_plan=Flat::plan($form,[$id]);
lab_need(count($fresh_plan)===1 && $fresh_plan[0]['name']==='d789.txt','independent changed name mismatch');
lab_zip($fresh_plan,'d789.txt',$bytes);
$healthy=lab_observe($form,$id,$fresh_plan);
lab_need($healthy==='ACCEPTED','fresh healthy rejected');
lab_need(GFAPI::get_entry($id)===$entry && hash_file('sha256',$upload['file'])===$source_hash,'original source/entry changed');
$report=['scenario'=>'pr53-004-effective-option-drift','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>[
    ['case'=>'UNCHANGED','observed'=>$unchanged,'zip_members'=>1,'bytes_match'=>true],
    ['case'=>'UNRELATED_CHANGE','observed'=>$unrelated],
    ['case'=>'COMMITTED_EFFECTIVE_CHANGE','observed'=>$drift,'old_cache_observed'=>$cached===$old,'new_option_persisted'=>true,'expected'=>'REJECTED_STALE'],
    ['case'=>'FRESH_HEALTHY','observed'=>$healthy,'zip_members'=>1,'bytes_match'=>true,'entry_unchanged'=>true,'source_unchanged'=>true]
]];
lab_need(file_put_contents($root.'/focused-result.json',wp_json_encode($report))!==false,'report write');
// Diagnostic success means the experiment ran, not that the product is healthy.
lab_need(in_array($drift,['ACCEPTED','REJECTED_STALE'],true),'unclassified drift');
