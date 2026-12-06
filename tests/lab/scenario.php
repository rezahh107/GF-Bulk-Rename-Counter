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
$lab=getenv('BRC_LAB_DIR');$wp=wp_upload_dir();
update_option('gf_bulk_rename_options',['form_id'=>0,'counter_field_id'=>0]);
update_option('gf_bulk_rename_per_form_rules',[]);
$cases=[];
$a=wp_upload_bits('bc-a.txt',null,"alpha\n");$b=wp_upload_bits('bc-b.txt',null,"bravo\n");
bc_need(empty($a['error'])&&empty($b['error']),'WP fixtures');
$source=[$a['file']=>"alpha\n",$b['file']=>"bravo\n"];
$f=bc_form('synthetic controls');
$cases[]=bc_case('LIST',$f,wp_json_encode([$a['url'],$b['url']]),['bc-a.txt'=>"alpha\n",'bc-b.txt'=>"bravo\n"],$source);
$rid=bc_add($f,wp_json_encode([$a['url'],$a['url']]));
$cases[]=['case'=>'REPEAT','entry_id'=>$rid]+bc_observe($f,$rid,['bc-a.txt'=>"alpha\n",'bc-a-'.$rid.'.txt'=>"alpha\n"],$source);
$cases[]=bc_case('LEGACY_URL',bc_form('legacy',false),$a['url'],['bc-a.txt'=>"alpha\n"],$source);
$cases[]=bc_case('EMPTY_ARRAY',$f,'[]',[]);
$cases[]=bc_case('EMPTY_OBJECT',$f,'{}',[]);
$cases[]=bc_case('NUMERIC_OBJECT',$f,wp_json_encode((object)[$a['url'],$b['url']]),[]);
$cases[]=bc_case('DUPLICATE_KEY',$f,'{"0":'.wp_json_encode($a['url']).',"0":'.wp_json_encode($b['url']).'}',[]);
$cases[]=bc_case('NAMED_OBJECT',$f,wp_json_encode(['name'=>$a['url']]),[]);
$cases[]=bc_case('MIXED_INVALID',$f,wp_json_encode([$a['url'],(object)[]]),[],$source);
$cases[]=bc_case('FOREIGN_HOST',$f,'http://invalid.example/bc-a.txt',[]);
$cases[]=bc_case('TRAVERSAL',$f,rtrim($wp['baseurl'],'/').'/../bc-a.txt',[]);
$outside=$lab.'/bc-outside.txt';file_put_contents($outside,'outside');
$link=$wp['basedir'].'/bc-escape.txt';bc_need(symlink($outside,$link),'symlink control');
$cases[]=bc_case('SYMLINK_ESCAPE',$f,rtrim($wp['baseurl'],'/').'/bc-escape.txt',[],[$outside=>'outside']);
unlink($link);
// Actual GF REST multipart submission. Never replace failed host generation
// with GFAPI::add_entry and call that host-generated evidence.
$default=bc_form('native default');
$separate=bc_form('native custom separate');
$overlap=bc_form('native custom overlap');
$single=bc_form('native single',false);
$maps=[
    $separate=>['path'=>$lab.'/bc-custom-separate','url'=>home_url('/bc-custom-separate')],
    $overlap=>['path'=>$lab.'/bc-custom-overlap','url'=>rtrim($wp['baseurl'],'/').'/bc-mapped']
];
foreach($maps as $map)bc_need(wp_mkdir_p($map['path']),'configured custom directory');
$mu=WPMU_PLUGIN_DIR;bc_need(wp_mkdir_p($mu),'mu directory');
$mu_code="<?php\nif (get_bloginfo('name') === 'Synthetic BRC Lab' && home_url() === 'http://127.0.0.1:8080') {\n".
    'add_filter("gform_upload_path", static function($info,$form) {$maps='.var_export($maps,true).'; return $maps[(int)$form]??$info;},10,2);'."\n}\n";
bc_need(file_put_contents($mu.'/gfbrc-batch-c-fixture.php',$mu_code)!==false,'fixture hook');
add_filter('gform_upload_path',static fn($info,$form)=>$maps[(int)$form]??$info,10,2);
update_option('gravityformsaddon_gravityformswebapi_settings',['enabled'=>'1']);
foreach(['HOST_DEFAULT'=>$default,'HOST_SEPARATE'=>$separate,'HOST_OVERLAP'=>$overlap,'HOST_SINGLE'=>$single] as $label=>$form){
    $multi=$form!==$single;
    $dir=$lab.'/bc-input-'.$form;bc_need(wp_mkdir_p($dir),'inputs directory');
    $expected=['bc-host-'.$form.'-a.txt'=>"host-a-$form\n"];
    if($multi)$expected['bc-host-'.$form.'-b.txt']="host-b-$form\n";
    $paths=[];foreach($expected as $name=>$bytes){$p=$dir.'/'.$name;file_put_contents($p,$bytes);$paths[]=$p;}
    $http=bc_submit($form,$paths,$multi);
    $row=['case'=>$label,'http'=>$http['status'],'submitted'=>$http['valid'],'observed'=>'HOST_SETUP_NOT_PROVEN'];
    if($http['valid']){
        $total=0;$entries=GFAPI::get_entries($form,['status'=>'active'],null,['offset'=>0,'page_size'=>5],$total);
        if(is_array($entries)&&count($entries)===1&&(int)$total===1){
            $entry=$entries[0];$raw=$entry['1']??null;$id=(int)$entry['id'];
            $field=GFAPI::get_field($form,1);
            $decoded=is_string($raw)?json_decode($raw):null;
            $row['shape']=is_array($decoded)?'JSON_ARRAY':(is_string($raw)&&str_starts_with($raw,'http')?'URL':'OTHER');
            $urls=is_object($field)&&is_callable([$field,'to_array'])?$field->to_array($raw):null;
            $row['host_occurrences']=is_array($urls)?count($urls):0;
            $row['entry_id']=$id;$disk=[];
            $root=$maps[$form]['path']??$wp['basedir'];
            foreach($expected as $name=>$bytes){$p=bc_find($root,$name,$bytes);if($p!==null)$disk[$p]=$bytes;}
            $row['host_bytes_match']=count($disk)===count($expected);
            $row['configured_root_match']=!isset($maps[$form])||rtrim((string)GFFormsModel::get_upload_path($form),'/')===rtrim($maps[$form]['path'],'/');
            if($row['host_bytes_match']&&$row['host_occurrences']===count($expected)){
                unset($row['observed']);$row+=bc_observe($form,$id,$expected,$disk);
                // The physical file discovered from the upload input is the oracle.
                // Compare native methods without adopting their return as trust.
                $native=['case'=>'API_'.substr($label,5),'physical'=>'UNAVAILABLE','upload_path'=>'UNAVAILABLE','upload_url'=>'UNAVAILABLE'];
                $actual_url=$urls[0];$name=basename(parse_url($actual_url,PHP_URL_PATH));
                $actual_file=bc_find($root,$name,$expected[$name]??'');
                try {
                    if(is_callable(['GFFormsModel','get_physical_file_path'])){
                        $p=GFFormsModel::get_physical_file_path($actual_url);
                        $native['physical']=is_string($p)&&realpath($p)===$actual_file?'EXACT':'OTHER';
                    }
                } catch(Throwable $e){$native['physical']='THREW';}
                try {
                    if(is_callable(['GFFormsModel','get_file_upload_path'])){
                        $target=GFFormsModel::get_file_upload_path($form,$name);
                        if(is_array($target)){
                            $p=$target['path']??null;$u=$target['url']??null;
                            $native['upload_path']=is_string($p)&&realpath($p)===$actual_file?'FILE':(is_string($p)&&realpath(rtrim($p,'/').'/'.$name)===$actual_file?'DIR':'OTHER');
                            $native['upload_url']=$u===$actual_url?'FILE':(is_string($u)&&rtrim($u,'/').'/'.$name===$actual_url?'DIR':'OTHER');
                        }
                    }
                }catch(Throwable $e){$native['upload_path']='THREW';$native['upload_url']='THREW';}
                $cases[]=$native;
                if($label==='HOST_OVERLAP'){
                    $decoys=[];
                    foreach($urls as $url){
                        $relative=substr(parse_url($url,PHP_URL_PATH),strlen(rtrim(parse_url($wp['baseurl'],PHP_URL_PATH),'/'))+1);
                        bc_need(str_starts_with($relative,'bc-mapped/'),'decoy root');
                        $p=$wp['basedir'].'/'.$relative;bc_need(wp_mkdir_p(dirname($p)),'decoy directory');
                        bc_need(!file_exists($p),'decoy must be new');
                        file_put_contents($p,'DECOY '.basename($p));$decoys[$p]='DECOY '.basename($p);
                    }
                    $decoy=bc_observe($form,$id,$expected,$disk+$decoys);
                    $ob=\GFBulkRename\New_Identity_Crosscheck::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
                    $before=\GFBulkRename\New_Identity_Crosscheck::sample_sources($form,$ob);
                    $classification='UNAVAILABLE';
                    try{$plan=Flat::plan($form,[$id]);$after=\GFBulkRename\New_Identity_Crosscheck::sample_sources($form,$ob);
                        $d=\GFBulkRename\New_Identity_Crosscheck::evaluate($ob,[$id],$plan,$before,$after,\GFBulkRename\New_Identity_Crosscheck::stable_entries($form,$ob));
                        $classification=$d['classification'];
                    }catch(Throwable $e){}
                    $cases[]=['case'=>'HOST_DECOY','observed'=>$decoy['observed'],'diagnostic'=>$classification,'sources_unchanged'=>$decoy['sources_unchanged']];
                    foreach($decoys as $p=>$_)unlink($p);
                }
            }
        }
    }
    $cases[]=$row;
}
// Keep only decisive bounded evidence; the independent source/ZIP checks still run.
foreach($cases as &$row){
    unset($row['entry_id'],$row['http'],$row['configured_root_match'],$row['shape']);
    if(isset($row['names_match'],$row['hashes_match'],$row['bytes_match'])){
        $row['exact_members']=$row['names_match']&&$row['hashes_match']&&$row['bytes_match'];
        unset($row['names_match'],$row['hashes_match'],$row['bytes_match']);
    }
}
unset($row);
$report=['scenario'=>'batch-c-parser-native-path','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$cases];
$payload=wp_json_encode($report);bc_need(strlen($payload)<=4096,'bounded report size');
bc_need(file_put_contents($lab.'/focused-result.json',$payload)!==false,'report write');
