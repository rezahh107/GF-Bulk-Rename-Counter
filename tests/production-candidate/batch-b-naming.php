<?php
// Independent expected names; real option commits in a separate WP-CLI process.
if (!defined('WP_CLI') || !WP_CLI || get_bloginfo('name') !== 'Synthetic BRC Lab' ||
    home_url() !== 'http://127.0.0.1:8080' || wp_using_ext_object_cache() ||
    !class_exists('GFAPI') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic default-cache lab required');
}
use GFBulkRename\Flat_Zip_Download as Flat;
use GFBulkRename\Recent_Download as Recent;
use GFBulkRename\All_Download as All;
function batch_need($ok, $why) {
    if (!$ok || is_wp_error($ok)) throw new RuntimeException($why);
    return $ok;
}
function batch_commit($key, $value) {
    $cmd = [PHP_BINARY,getenv('BRC_WP_CLI'),'--path='.getenv('BRC_WP_PATH'),
        '--quiet','option','update',$key,wp_json_encode($value),'--format=json'];
    $p = proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes);
    batch_need(is_resource($p),'writer start');
    fclose($pipes[0]); stream_get_contents($pipes[1]); fclose($pipes[1]);
    stream_get_contents($pipes[2]); fclose($pipes[2]);
    batch_need(proc_close($p)===0,'writer failed');
    global $wpdb;
    $actual=maybe_unserialize($wpdb->get_var($wpdb->prepare(
        "SELECT option_value FROM {$wpdb->options} WHERE option_name=%s",$key)));
    batch_need($actual===$value,'independent DB read differs from commit');
}
function batch_assert($mode,$form,$id,$plan,$reject) {
    try {
        if ($mode==='RECENT') Recent::assert_manifest($form,50,[$id],$plan);
        else All::assert_manifest($form,[$id],$plan);
    } catch (RuntimeException $e) {
        $message=$mode==='RECENT'?
            'Recent N changed, expired or was already used. Check again before downloading.':
            'ALL Entries or eligible source files changed before ZIP delivery; check ALL again';
        if (!$reject || $e->getMessage()!==$message) throw $e;
        return;
    }
    batch_need(!$reject,$mode.' accepted stale effective naming');
}
function batch_zip($plan,$name,$bytes) {
    batch_need(count($plan)===1 && $plan[0]['name']===$name,'independent plan name');
    $file=Flat::write_verified_zip($plan);
    try {
        $z=new ZipArchive(); batch_need($z->open($file)===true,'zip open');
        try { batch_need($z->numFiles===1 && $z->getNameIndex(0)===$name &&
            $z->getFromIndex(0)===$bytes,'independent ZIP name/bytes'); }
        finally { $z->close(); }
    } finally { unlink($file); }
}
function batch_new_rows() {
    global $wpdb;
    return $wpdb->get_results($wpdb->prepare(
        "SELECT option_name, option_value FROM {$wpdb->options}
         WHERE option_name LIKE %s OR option_name LIKE %s ORDER BY option_name",
        $wpdb->esc_like('gfbrc_new_coverage_').'%',
        $wpdb->esc_like('gfbrc_new_pending_').'%'),ARRAY_A);
}
$legacy='gf_bulk_rename_options'; $rules='gf_bulk_rename_per_form_rules';
$before=[get_option($legacy,false),get_option($rules,false)];
$state=batch_new_rows(); $forms=[]; $uploads=[];
try {
    foreach (['Target','Other'] as $label) {
        $forms[]=(int)batch_need(GFAPI::add_form(['title'=>'Batch B '.$label,
            'fields'=>[['id'=>1,'type'=>'fileupload','label'=>'File'],
                ['id'=>5,'type'=>'text','label'=>'Counter'],['id'=>6,'type'=>'text','label'=>'Alternate']],
            'button'=>['type'=>'text','text'=>'Submit']]),'form');
    }
    [$form,$other]=$forms;
    $bytes="Batch B synthetic source\n";
    $upload=wp_upload_bits('batch-b-naming.txt',null,$bytes);
    batch_need(empty($upload['error']),'upload'); $uploads[]=$upload['file'];
    $id=(int)batch_need(GFAPI::add_entry(['form_id'=>$form,'1'=>$upload['url'],'5'=>'125','6'=>'789']),'entry');
    $other_id=(int)batch_need(GFAPI::add_entry(['form_id'=>$other,'1'=>$upload['url'],'5'=>'222','6'=>'333']),'other entry');
    $entry=GFAPI::get_entry($id); $other_entry=GFAPI::get_entry($other_id);
    $l5=['form_id'=>0,'counter_field_id'=>5]; $l6=['form_id'=>0,'counter_field_id'=>6];
    $single=['method'=>'single','field_id'=>5];
    $other_rule=['method'=>'single','field_id'=>6];
    $comp=['method'=>'composite','field_ids'=>[6,5],'separator'=>'-'];
    $reverse=['method'=>'composite','field_ids'=>[5,6],'separator'=>'-'];
    $cases=[
        ['LEGACY',$legacy,$l5,$l6,[], 'd125.txt','d789.txt'],
        ['SINGLE_TO_COMPOSITE',$rules,[$form=>$single],[$form=>$comp],$l5,'125.txt','789-125.txt'],
        ['COMPOSITE_ORDER',$rules,[$form=>$comp],[$form=>$reverse],$l5,'789-125.txt','125-789.txt'],
    ];
    foreach (['RECENT','ALL'] as $mode) {
        foreach ($cases as [$case,$key,$old,$new,$other_setting,$old_name,$new_name]) {
            update_option($key===$legacy?$rules:$legacy,$other_setting);
            update_option($key,$old);
            $plan=Flat::plan($form,[$id]);
            batch_zip($plan,$old_name,$bytes);
            batch_assert($mode,$form,$id,$plan,false);
            batch_need(get_option($key)===$old,'old option not warmed');
            batch_commit($key,$new);
            batch_need(get_option($key)===$old,'real stale cache not reproduced');
            batch_assert($mode,$form,$id,$plan,true);
            $fresh=Flat::plan($form,[$id]);
            batch_zip($fresh,$new_name,$bytes);
            batch_assert($mode,$form,$id,$fresh,false);
            echo "PASS {$mode} {$case} COMMITTED_DRIFT_REJECTED FRESH_ZIP_EXACT\n";
        }
        update_option($legacy,$l5);
        $old=[$form=>$single];
        update_option($rules,$old);
        $plan=Flat::plan($form,[$id]);
        batch_commit($rules,$old+[$other=>$other_rule]);
        batch_need(get_option($rules)===$old,'other-form cache not warmed');
        batch_assert($mode,$form,$id,$plan,false);
        batch_zip(Flat::plan($other,[$other_id]),'333.txt',$bytes);
        batch_zip(Flat::plan($form,[$id]),'125.txt',$bytes);
        echo "PASS {$mode} UNRELATED_FORM_CHANGE_ACCEPTED BOTH_NAMES_EXACT\n";
    }
    batch_need(GFAPI::get_entry($id)===$entry && GFAPI::get_entry($other_id)===$other_entry &&
        file_get_contents($upload['file'])===$bytes && batch_new_rows()===$state,
        'original source, Entry or NEW/ACK state changed');
    echo "PASS BATCH_B_NAMING_ORIGINALS_AND_NEW_ACK_UNCHANGED\n";
} finally {
    foreach ([$legacy,$rules] as $i=>$key) {
        if ($before[$i]===false) delete_option($key); else update_option($key,$before[$i]);
    }
    foreach ($forms as $f) GFAPI::delete_form($f);
    foreach ($uploads as $file) if (is_file($file)) unlink($file);
}
