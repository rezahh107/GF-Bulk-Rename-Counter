<?php
// Four synthetic cases. The candidate, native host and accepted Oracle are unchanged.
// Persist bounded stage/observations before assertions; no raw errors or private source.
use GFBulkRename\Flat_Zip_Download as Flat;
use BDFGF\Actions\BulkDownload as Native;
use BDFGF\Helpers\FormFields;
$lab=getenv('BRC_LAB_DIR');
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_EVENT_NAME')!=='push' ||
    getenv('GITHUB_WORKFLOW')!=='Focused WordPress engineering laboratory' ||
    $lab!=='/tmp/brc-lab' || get_bloginfo('name')!=='Synthetic BRC Lab' ||
    home_url()!=='http://127.0.0.1:8080' || !class_exists('GFAPI') || BDFGF_VERSION!=='4.2.0') {
    throw new RuntimeException('Disposable lab required');
}
$report=['scenario'=>'deletion-contract-qualification','scenario_source_sha256'=>getenv('BRC_SCENARIO_SOURCE_SHA'),'cases'=>[]];
function gfbrc_deletion_persist() {
    global $report,$lab;
    if(file_put_contents($lab.'/focused-result.json',wp_json_encode($report))===false) throw new RuntimeException('Cannot write evidence');
}
function gfbrc_deletion_check($condition) { if(!$condition || is_wp_error($condition)) throw new RuntimeException('Failed controlled assertion'); return $condition; }
function gfbrc_deletion_read_meta($id) {
    $flag=gform_get_meta($id,'bdfgf_files_deleted');
    $raw=maybe_unserialize(gform_get_meta($id,'bdfgf_deleted_file_urls'));
    return [$flag,$raw];
}
function gfbrc_deletion_representation($v) {
    if($v===null)return 'NULL';
    if($v===false)return 'BOOL_FALSE';
    if($v===true)return 'BOOL_TRUE';
    if($v===0)return 'INT_0';
    if($v===1)return 'INT_1';
    if($v==='0')return 'STRING_0';
    if($v==='1')return 'STRING_1';
    if($v==='')return 'EMPTY_STRING';
    return 'OTHER';
}
function gfbrc_deletion_normalized($v) {return in_array($v,[false,null,''],true)?[]:$v;}
$report['cases'][]=['case'=>'SETUP','stage'=>'BEGIN'];gfbrc_deletion_persist();
try {
    $host=WP_PLUGIN_DIR.'/bulk-download-for-gravity-forms/lib/';
    foreach(['Actions/BulkDownload.php'=>'77df109a1ad6d74c019f37bd419d178cae64d9e5','Actions/BulkDelete.php'=>'127993f7ed856d668e7b8ea973b524b49acf98d4','Helpers/FormFields.php'=>'5877993a4f3b92755fedb1577a8e80f70d1564a0'] as $file=>$blob) {
        $data=file_get_contents($host.$file);gfbrc_deletion_check(is_string($data)&&sha1('blob '.strlen($data)."\0".$data)===$blob);
    }
    $report['cases'][0]['stage']='HOST_BLOBS_VERIFIED';gfbrc_deletion_persist();
    require_once getenv('BRC_REPO_ROOT').'/tests/production-candidate/recent-evidence.php';
    // Pin actual GF metadata function locations and hashes without disclosing licensed source.
    foreach(['gform_get_meta','gform_update_meta'] as $fn) {
        $r=new ReflectionFunction($fn);$f=$r->getFileName();
        gfbrc_deletion_check(is_string($f)&&str_starts_with($f,WP_PLUGIN_DIR.'/gravityforms/'));
        $report['cases'][0][$fn.'_line']=$r->getStartLine();
        $report['cases'][0][$fn.'_hash']=strtoupper(hash_file('sha256',$f));
    }
    $report['cases'][0]['stage']='READY';gfbrc_deletion_persist();
} catch(Throwable $e) { $report['cases'][0]['failure']='SETUP_FAILURE';gfbrc_deletion_persist();throw new RuntimeException('Setup witness retained'); }
$ok=true;
foreach([['A',0,false,2,2],['B',1,true,1,1],['C',0,true,1,-1],['D',1,false,2,-1]] as [$case,$flag,$listed,$nativeWant,$productWant]) {
    $row=['case'=>$case,'stage'=>'FORM'];$idx=count($report['cases']);$report['cases'][]=$row;gfbrc_deletion_persist();
    $temp=null;$before=null;$paths=[];$id=null;
    try {
        $form=(int)gfbrc_deletion_check(GFAPI::add_form(['title'=>'Deletion qualification '.$case,'fields'=>[['id'=>1,'type'=>'fileupload','label'=>'Subject'],['id'=>2,'type'=>'fileupload','label'=>'Anchor','multipleFiles'=>true]],'button'=>['type'=>'text','text'=>'Submit']]));
        $row['stage']='SOURCE';$report['cases'][$idx]=$row;gfbrc_deletion_persist();
        $upload=wp_upload_dir();$dir=$upload['basedir'].'/gfbrc-deletion-qualification';$urlRoot=$upload['baseurl'].'/gfbrc-deletion-qualification';
        gfbrc_deletion_check(wp_mkdir_p($dir));
        $urls=[];$digests=[];$expected=[];
        foreach(['subject','anchor'] as $name) {
            $base='case-'.strtolower($case).'-'.$name.'.txt';$path=$dir.'/'.$base;$bytes='Synthetic '.$case.' '.$name."\n";
            gfbrc_deletion_check(!file_exists($path)&&file_put_contents($path,$bytes)===strlen($bytes));
            $paths[$name]=$path;$urls[$name]=$urlRoot.'/'.$base;$digests[$name]=hash('sha256',$bytes);$expected[$base]=$bytes;
            gfbrc_deletion_check(FormFields::get_upload_path_from_url($urls[$name])===realpath($path));
        }
        $row['stage']='ENTRY';$report['cases'][$idx]=$row;gfbrc_deletion_persist();
        $id=(int)gfbrc_deletion_check(GFAPI::add_entry(['form_id'=>$form,'1'=>$urls['subject'],'2'=>wp_json_encode([$urls['anchor']])]));
        $row['entry_id']=$id;$row['form_id']=$form;
        $row['stage']='METADATA';$report['cases'][$idx]=$row;gfbrc_deletion_persist();
        gform_update_meta($id,'bdfgf_files_deleted',$flag,$form);
        gform_update_meta($id,'bdfgf_deleted_file_urls',$listed?[$urls['subject']]:[],$form);
        $meta=gfbrc_deletion_read_meta($id);$entry=GFAPI::get_entry($id);$before=[$entry,$meta,$digests];
        $row['flag_repr']=gfbrc_deletion_representation($meta[0]);$row['list_count']=is_array(gfbrc_deletion_normalized($meta[1]))?count(gfbrc_deletion_normalized($meta[1])):999;
        $row['list_exact']=gfbrc_deletion_normalized($meta[1])===($listed?[$urls['subject']]:[]);
        $row['entry_fields_exact']=is_array($entry)&&(int)$entry['id']===$id&&(int)$entry['form_id']===$form&&$entry['1']===$urls['subject']&&json_decode($entry['2'],true)===[$urls['anchor']];
        $row['metadata_exact']=(bool)$meta[0]===(bool)$flag&&$row['list_exact'];
        $row['stage']='NATIVE';$report['cases'][$idx]=$row;gfbrc_deletion_persist();
        gfbrc_deletion_check($row['entry_fields_exact']&&$row['metadata_exact']);
        $native=(new Native())->get_uploaded_files([1,2],[$id],GFAPI::get_form($form));
        // Native omits an entry key when no files remain; count the admitted paths, not the key.
        $actual=$native[$id]??[];sort($actual);$wanted=$listed?[$paths['anchor']]:array_values($paths);sort($wanted);
        $row['native_count']=count($actual);$row['native_exact']=$actual===$wanted;
        $row['stage']='ORACLE';$report['cases'][$idx]=$row;gfbrc_deletion_persist();
        $rows=gfbrc_recent_oracle_entries($form,false,$dir,$urlRoot);
        gfbrc_deletion_check(count($rows)===1&&$rows[0]['id']===$id);
        $occ=$rows[0]['occurrences'];$row['oracle_count']=count($occ);
        $actualUrls=array_column($occ,'url');sort($actualUrls);$wantedUrls=$listed?[$urls['anchor']]:array_values($urls);sort($wantedUrls);
        $row['oracle_exact']=$actualUrls===$wantedUrls;
        $row['stage']='PRODUCT';$report['cases'][$idx]=$row;gfbrc_deletion_persist();
        try {
            $plan=Flat::plan($form,[$id]);$row['product']='ACCEPTED';$row['product_count']=count($plan);
            $row['stage']='ZIP';$report['cases'][$idx]=$row;gfbrc_deletion_persist();
            $temp=Flat::write_verified_zip($plan);
            $z=new ZipArchive();gfbrc_deletion_check($z->open($temp)===true);
            try {
                $got=[];for($i=0;$i<$z->numFiles;$i++)$got[$z->getNameIndex($i)]=$z->getFromIndex($i);
                $row['zip_count']=$z->numFiles;
                if($listed)unset($expected['case-'.strtolower($case).'-subject.txt']);
                ksort($got);ksort($expected);
                $row['zip_exact']=$got===$expected&&$z->numFiles===count($expected);
            }finally{$z->close();}
            // Actual independent archive comparator uses original Oracle output, not product plan.
            gfbrc_deletion_check(copy($temp,$lab.'/deletion-'.$case.'.zip'));
            gfbrc_deletion_check(file_put_contents($lab.'/deletion-'.$case.'.json',wp_json_encode(['main'=>$rows]))!==false);
        } catch(RuntimeException $e) {
            $row['product']=$e->getMessage()==='Inconsistent deleted-file flag and URL list'?'REJECTED_CONTRADICTION':'OTHER_FAILURE';
            $row['product_count']=0;
        }
        $row['stage']='OBSERVED';
        $row['source_unchanged']=hash_file('sha256',$paths['subject'])===$digests['subject']&&hash_file('sha256',$paths['anchor'])===$digests['anchor'];
        $row['entry_unchanged']=GFAPI::get_entry($id)===$entry;
        $row['metadata_unchanged']=gfbrc_deletion_read_meta($id)===$meta;
        $row['contract_match']=$row['native_exact']&&$row['native_count']===$nativeWant&&$row['oracle_exact']&&$row['oracle_count']===$nativeWant&&
            ($productWant<0?$row['product']==='REJECTED_CONTRADICTION':$row['product']==='ACCEPTED'&&$row['product_count']===$productWant&&$row['zip_exact'])&&
            $row['source_unchanged']&&$row['entry_unchanged']&&$row['metadata_unchanged'];
        if(!$row['contract_match'])$ok=false;
    }catch(Throwable $e){$row['failure']='STAGE_FAILURE';$ok=false;}
    finally{
        if($temp!==null&&is_file($temp))unlink($temp);
        $row['temp_clean']=$temp===null||!file_exists($temp);
        $report['cases'][$idx]=$row;gfbrc_deletion_persist();
    }
}
if(!$ok)throw new RuntimeException('Case witnesses retained; qualification incomplete');
