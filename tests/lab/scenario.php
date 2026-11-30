<?php
// ISS-56-006: observe pinned native list semantics vs independent Oracle and strict product.
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_EVENT_NAME')!=='push' ||
    getenv('GITHUB_WORKFLOW')!=='Focused WordPress engineering laboratory' ||
    get_bloginfo('name')!=='Synthetic BRC Lab' || home_url()!=='http://127.0.0.1:8080' ||
    BDFGF_VERSION!=='4.2.0') throw new RuntimeException('Disposable authentic experiment required');
use GFBulkRename\Flat_Zip_Download as Flat;
function lab_need($ok,$message){if(!$ok||is_wp_error($ok)){ $allowed=['native source mismatch','form','upload failed','entry','metadata not installed','deletion semantic mismatch','source changed','report write']; if(in_array($message,$allowed,true)) file_put_contents(getenv('BRC_LAB_DIR').'/focused-result.json',wp_json_encode(['scenario'=>'iss56-006-deletion-contract','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>[['failure'=>strtoupper(str_replace(' ','_',$message))]]])); throw new RuntimeException($message); }return $ok;}
foreach (['BulkDownload.php'=>'77df109a1ad6d74c019f37bd419d178cae64d9e5','BulkDelete.php'=>'127993f7ed856d668e7b8ea973b524b49acf98d4'] as $file=>$blob){
    $bytes=file_get_contents(WP_PLUGIN_DIR.'/bulk-download-for-gravity-forms/lib/Actions/'.$file);
    lab_need(is_string($bytes)&&sha1('blob '.strlen($bytes)."\0".$bytes)===$blob,'native source mismatch');
}
require __DIR__.'/../production-candidate/recent-evidence.php';
$form=(int)lab_need(GFAPI::add_form(['title'=>'Deletion contract synthetic','fields'=>[['id'=>1,'type'=>'fileupload','label'=>'File A'],['id'=>2,'type'=>'fileupload','label'=>'File B']],'button'=>['type'=>'text','text'=>'Submit']]),'form');
$cases=[];$root=null;$url_root=null;
foreach ([['COHERENT_EMPTY',0,false,1,1],['COHERENT_DELETED',1,true,0,0],['FLAG_FALSE_LIST',0,true,0,-1],['FLAG_TRUE_EMPTY',1,false,1,-1]] as [$label,$flag,$listed,$native_expected,$product_expected]){
    $bytes="Synthetic deletion fixture ".$label."\n";
    $up=wp_upload_bits(strtolower(str_replace('_','-',$label)).'.txt',null,$bytes);
    lab_need(empty($up['error']),'upload failed');
    $root=dirname($up['file']);$url_root=dirname($up['url']);
    $id=(int)lab_need(GFAPI::add_entry(['form_id'=>$form,'1'=>$up['url'],'2'=>'']),'entry');
    gform_update_meta($id,'bdfgf_files_deleted',$flag,$form);
    gform_update_meta($id,'bdfgf_deleted_file_urls',$listed?[$up['url']]:[],$form);
    $cases[$id]=[$label,$flag,$listed,$native_expected,$product_expected,$up,hash('sha256',$bytes),GFAPI::get_entry($id)];
}
$oracle=gfbrc_recent_oracle_entries($form,false,$root,$url_root);
$rows=array_column($oracle,null,'id');
$native=new BDFGF\Actions\BulkDownload();
$out=[];
foreach ($cases as $id=>[$label,$flag,$listed,$native_expected,$product_expected,$up,$hash,$entry]){
    $actual_flag=gform_get_meta($id,'bdfgf_files_deleted');
    $actual_urls=maybe_unserialize(gform_get_meta($id,'bdfgf_deleted_file_urls')); if(in_array($actual_urls,['',false,null],true)) $actual_urls=[];
    lab_need((bool)$actual_flag===(bool)$flag && $actual_urls===($listed?[$up['url']]:[]),'metadata not installed');
    $n=$native->get_uploaded_files([1,2],[$id],GFAPI::get_form($form));
    $native_count=count($n[$id]);
    $oracle_count=count($rows[$id]['occurrences']);
    try{$product_count=count(Flat::plan($form,[$id]));$product='ACCEPTED';}
    catch(RuntimeException $e){if($e->getMessage()!=='Inconsistent deleted-file flag and URL list')throw $e;$product_count=-1;$product='REJECTED_CONTRADICTION';}
    lab_need($native_count===$native_expected && $oracle_count===$native_expected && $product_count===$product_expected,'deletion semantic mismatch');
    lab_need(GFAPI::get_entry($id)===$entry && hash_file('sha256',$up['file'])===$hash,'source changed');
    $out[]=['case'=>$label,'flag'=>(bool)$actual_flag,'listed'=>$listed,'native_count'=>$native_count,'oracle_count'=>$oracle_count,'product'=>$product,'product_count'=>max(0,$product_count),'source_unchanged'=>true];
}
$report=['scenario'=>'iss56-006-deletion-contract','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$out];
lab_need(file_put_contents(getenv('BRC_LAB_DIR').'/focused-result.json',wp_json_encode($report))!==false,'report write');
