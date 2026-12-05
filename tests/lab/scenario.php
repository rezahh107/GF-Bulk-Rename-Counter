<?php
// Synthetic-only fixture/readback for the existing focused lab.
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_EVENT_NAME') !== 'push' ||
    getenv('GITHUB_WORKFLOW') !== 'Focused WordPress engineering laboratory' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    wp_using_ext_object_cache() || !class_exists('GFAPI') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic experiment required');
}
function need($ok, $why) { if (!$ok || is_wp_error($ok)) throw new RuntimeException($why); return $ok; }
$root=getenv('BRC_LAB_DIR'); $file=$root.'/batch-b-extra-private.json';
$phase=getenv('BRC_BATCH_PHASE')?:'fixture';
if ($phase!=='fixture') {
    $d=json_decode(file_get_contents($file),true,512,JSON_THROW_ON_ERROR);
    global $wpdb;
    $raw=$wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name=%s",'gfbrc_new_coverage_'.$d['form']));
    $pending=$wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name=%s",'gfbrc_new_pending_'.$d['form']));
    if ($phase==='state') {
        echo wp_json_encode(['coverage'=>$raw,'pending'=>$pending]);
        return;
    }
    need($phase==='verify','unknown phase');
    need(GFAPI::get_entry($d['entry'])===$d['snapshot'] && hash_file('sha256',$d['path'])===$d['sha'],'original data changed');
    echo wp_json_encode(['entry_unchanged'=>true,'source_unchanged'=>true]);
    return;
}
need(!file_exists($file),'fixture already exists');
$form=(int)need(GFAPI::add_form(['title'=>'Batch B supplemental synthetic','fields'=>[
    ['id'=>1,'type'=>'fileupload','label'=>'File'],['id'=>5,'type'=>'text','label'=>'Old'],['id'=>6,'type'=>'text','label'=>'New']
], 'button'=>['type'=>'text','text'=>'Submit']]),'form');
$bytes=random_bytes(24*1024*1024);
$upload=wp_upload_bits('batch-b-extra.txt',null,$bytes);
need(empty($upload['error']),'upload'); unset($bytes);
$id=(int)need(GFAPI::add_entry(['form_id'=>$form,'1'=>$upload['url'],'5'=>'125','6'=>'789']),'entry');
update_option('gf_bulk_rename_options',['form_id'=>0,'counter_field_id'=>5]);
update_option('gf_bulk_rename_per_form_rules',[]);
$user=need(get_user_by('login','bootstrap_admin'),'admin');
wp_set_current_user((int)$user->ID);
$expires=time()+1800;
$session=WP_Session_Tokens::get_instance((int)$user->ID)->create($expires);
$logged=wp_generate_auth_cookie((int)$user->ID,$expires,'logged_in',$session);
$_COOKIE[LOGGED_IN_COOKIE]=$logged;
$cookie=AUTH_COOKIE.'='.wp_generate_auth_cookie((int)$user->ID,$expires,'auth',$session).'; '.LOGGED_IN_COOKIE.'='.$logged;
$d=['form'=>$form,'entry'=>$id,'snapshot'=>GFAPI::get_entry($id),'path'=>$upload['file'],
    'sha'=>hash_file('sha256',$upload['file']),'temp'=>get_temp_dir(),'cookie'=>$cookie,
    'flat_nonce'=>wp_create_nonce('gfbrc_independent_flat_zip_'.$form),
    'new_nonce'=>wp_create_nonce('gfbrc_new_'.$form)];
need(file_put_contents($file,wp_json_encode($d))!==false,'fixture'); chmod($file,0600);
