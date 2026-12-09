<?php
/** PR53-007: actual GF REST uploads, independent input bytes and filesystem oracle. */
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_WORKFLOW') !== 'Native WordPress ZIP qualification' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    getenv('BRC_LAB_DIR') !== '/tmp/brc-lab' || !class_exists('GFAPI') ||
    !defined('BDFGF_VERSION') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic qualification required');
}
use GFBulkRename\Flat_Zip_Download as Flat;
use GFBulkRename\New_Identity_Crosscheck as Check;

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
function bcp_state(int $form,int $id,array $entry): void {
    bcp_need(GFAPI::get_entry($id)===$entry,'Entry unchanged');
    bcp_need(get_option('gfbrc_new_coverage_'.$form,false)===false &&
        get_option('gfbrc_new_pending_'.$form,false)===false,'no NEW/ACK state creation');
}
function bcp_plan(int $form,int $id,bool $bounded): array {
    $admit=$bounded?static function($bytes){bcp_need(is_int($bytes)&&$bytes>=0,'bounded source size');}:null;
    return Flat::plan($form,[$id],$admit);
}
function bcp_zip(array $plan,array $expected): void {
    bcp_need(count($plan)===count($expected),'exact occurrence count');
    $temp=Flat::write_verified_zip($plan);
    try {
        $z=new ZipArchive();bcp_need($z->open($temp)===true,'ZIP open');
        try {
            $actual=[];
            for($i=0;$i<$z->numFiles;$i++){
                $n=$z->getNameIndex($i);$b=$z->getFromIndex($i);
                bcp_need(is_string($n)&&is_string($b)&&!array_key_exists($n,$actual),'unique readable member');
                $actual[$n]=$b;
            }
            ksort($actual);ksort($expected);
            bcp_need($z->numFiles===count($expected)&&$actual===$expected,'independently expected names and bytes');
            bcp_need(array_map(static fn($v)=>hash('sha256',$v),$actual)===array_map(static fn($v)=>hash('sha256',$v),$expected),'independent hashes');
        } finally {$z->close();}
    } finally {unlink($temp);}
}
function bcp_observe(int $form,int $id): array {
    $ob=Check::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
    bcp_need(($ob['complete']??false)===true,'independent Entry observation');
    return $ob;
}
function bcp_exact(int $form,int $id,array $expected,array $entry,array $sources): void {
    // Compare the installed native resolver against independently created
    // input bytes and the uniquely located synthetic original, even when
    // current mapping metadata is absent. Report counts only.
    $native_matches=0;$saved_count=0;$unavailable=0;
    $field=GFAPI::get_field($form,1);
    $refs=$field->to_array($entry['1']);
    foreach($refs as $ref){
        $filename=rawurldecode(basename(parse_url($ref,PHP_URL_PATH)));
        bcp_need(array_key_exists($filename,$expected),'known input identity');
        $originals=[];
        foreach($sources as $path=>$bytes)if(basename($path)===$filename&&$bytes===$expected[$filename])$originals[]=$path;
        bcp_need(count($originals)===1,'unique fixture original');
        $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($ref);
        $saved=bcp_meta($id,$key);
        if(is_array($saved))$saved_count++;
        $native=GFFormsModel::get_physical_file_path($ref,$id);
        if(!is_string($native)||!is_file($native))$unavailable++;
        elseif(realpath($native)===realpath($originals[0])&&hash_file('sha256',$native)===hash('sha256',$expected[$filename]))$native_matches++;
    }
    $native_row=['case'=>'CURRENT_NATIVE','count'=>count($refs),'native_exact_count'=>$native_matches,
        'saved_mapping_count'=>$saved_count,'unavailable_count'=>$unavailable];
    bcp_need(file_put_contents(getenv('BRC_LAB_DIR').'/gfbrc-current-observations.jsonl',wp_json_encode($native_row)."\n",FILE_APPEND)!==false,'current observation');
    $ob=bcp_observe($form,$id);$before=Check::sample_sources($form,$ob);
    bcp_need(count($ob['occurrences'])===count($expected)&&count($before)===count($expected),'observer occurrence count');
    foreach($ob['occurrences'] as $i=>$item){
        $n=rawurldecode(basename(parse_url($item['url'],PHP_URL_PATH)));
        bcp_need(isset($expected[$n])&&($before[$i]['sha256']??null)===hash('sha256',$expected[$n])&&
            ($before[$i]['size']??null)===strlen($expected[$n]),'observer independent input bytes');
    }
    foreach([false,true] as $bounded){$plan=bcp_plan($form,$id,$bounded);bcp_zip($plan,$expected);}
    $after=Check::sample_sources($form,$ob);
    $stable=Check::stable_entries($form,$ob);
    bcp_need(Check::evaluate($ob,[$id],$plan,$before,$after,$stable)['classification']==='NO_OBSERVED_MISMATCH','real NEW diagnostic positive');
    $wrong=$plan;$wrong[0]['sha256']=hash('sha256','DECOY');
    bcp_need(Check::evaluate($ob,[$id],$wrong,$before,$after,$stable)['classification']==='INCONCLUSIVE','wrong-byte plan cannot receive clean verdict');
    bcp_state($form,$id,$entry);bcp_sources($sources);
}
function bcp_reject(int $form,int $id,array $entry,array $reasons,array $sources): void {
    foreach([false,true] as $bounded){
        $reason=null;
        try {bcp_plan($form,$id,$bounded);}
        catch(RuntimeException $e){$reason=$e->getMessage();}
        bcp_need(in_array($reason,$reasons,true),'planner must reject at source boundary');
    }
    $ob=bcp_observe($form,$id);$samples=Check::sample_sources($form,$ob);
    bcp_need(count($samples)===count($ob['occurrences'])&&in_array(null,$samples,true),'observer must not certify unavailable/unsafe source');
    bcp_need(Check::evaluate($ob,[$id],[],$samples,Check::sample_sources($form,$ob),
        Check::stable_entries($form,$ob))['classification']==='INCONCLUSIVE','unresolved identity cannot certify a clean NEW result');
    bcp_state($form,$id,$entry);bcp_sources($sources);
}
function bcp_meta(int $id,string $key) {
    global $_gform_lead_meta;
    if(is_array($_gform_lead_meta))unset($_gform_lead_meta[get_current_blog_id().'_'.$id.'_'.$key]);
    return maybe_unserialize(gform_get_meta($id,$key));
}
function bcp_meta_set(int $form,int $id,string $key,$value): void {
    gform_update_meta($id,$key,$value,$form);
    bcp_need(bcp_meta($id,$key)===$value,'synthetic metadata mutation readback');
}
function bcp_without_saved(int $form,int $id,string $url,callable $test): void {
    $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($url);
    $saved=bcp_meta($id,$key);
    bcp_need(is_array($saved),'genuine saved mapping before control');
    try {
        gform_delete_meta($id,$key);
        bcp_need(in_array(bcp_meta($id,$key),[false,null,''],true),'controlled mapping absence');
        $test();
    } finally {bcp_meta_set($form,$id,$key,$saved);}
}
$lab=getenv('BRC_LAB_DIR');$wp=wp_upload_dir();
$outside='File URL outside configured upload directories';$missing='Referenced upload missing or unreadable';
if(getenv('BRC_C_PATH_CHILD')==='1'){
    // Fresh CLI process uses the actual changed MU mapping, never a fake resolver.
    $f=json_decode(file_get_contents($lab.'/bc-path-child-private.json'),true,512,JSON_THROW_ON_ERROR);
    $pair=GF_Field_FileUpload::get_upload_root_info($f['form']);
    bcp_need(rtrim($pair['path'],'/')===rtrim($f['remap'],'/'),'fresh host remap reached');
    $entry=GFAPI::get_entry($f['id']);bcp_need($entry===$f['entry'],'historical Entry unchanged');
    foreach($f['urls'] as $url){
        $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($url);
        $saved=bcp_meta($f['id'],$key);
        bcp_need(is_array($saved)&&rtrim($saved['path'],'/')===rtrim($f['old_root'],'/'),'historical GF metadata retained');
    }
    // The historical original was created by a genuine GF submission and
    // independently located by filename AND input bytes before the remap.
    // Report only classifications and counts, never native source or paths.
    foreach($f['urls'] as $index=>$url){
        $filename=basename(parse_url($url,PHP_URL_PATH));
        $original=wp_normalize_path(rtrim($f['old_root'],'/').'/'.$filename);
        $current=wp_normalize_path(rtrim($f['remap'],'/').'/'.$filename);
        $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($url);
        $saved=bcp_meta($f['id'],$key);
        $original_exists=is_file($original);
        $classify=static function($native) use($original,$current):string {
            if(!is_string($native)||$native==='')return 'NO_PATH';
            $path=wp_normalize_path($native);
            if($path===$original)return 'HISTORICAL';
            if($path===$current)return 'CURRENT';
            return 'OTHER';
        };
        $with=GFFormsModel::get_physical_file_path($url,$f['id']);
        $row=['case'=>'HISTORICAL_NATIVE','index'=>$index,'original_exists'=>$original_exists,
            'saved_mapping'=>$classify($with),'native_file_exists'=>is_string($with)&&is_file($with)];
        bcp_need($row['saved_mapping']==='HISTORICAL' && $row['native_file_exists']===$original_exists,
            'native historical identity and presence agree with original fixture');
        // This is a controlled absence of synthetic metadata, not proof that
        // a real host-generated historical Entry normally lacks the mapping.
        if(function_exists('gform_delete_meta')){
            try{
                gform_delete_meta($f['id'],$key);
                $absent_meta=bcp_meta($f['id'],$key);
                bcp_need(in_array($absent_meta,[false,null,''],true),'synthetic mapping absence');
                $row['without_saved_mapping']=$classify(GFFormsModel::get_physical_file_path($url,$f['id']));
            }finally{bcp_meta_set($f['form'],$f['id'],$key,$saved);}
        }else{$row['without_saved_mapping']='NOT_RUN';}
        bcp_need(file_put_contents($lab.'/gfbrc-native-observations.jsonl',wp_json_encode($row)."\n",FILE_APPEND)!==false,'bounded observation');
    }
    if (!empty($f['admitted'])) {
        if (!empty($f['missing'])) {
            bcp_reject($f['form'],$f['id'],$entry,[$missing],$f['sources']);
            echo "PASS_GFBRC9_ADMITTED_HISTORICAL_MISSING_NO_SUBSTITUTE\n";
        } else {
            bcp_exact($f['form'],$f['id'],$f['expected'],$entry,$f['sources']);
            echo "PASS_GFBRC9_ADMITTED_HISTORICAL_EXACT_ZIP_DIAGNOSTIC\n";
            bcp_without_saved($f['form'],$f['id'],$f['urls'][0],static function() use($f,$entry,$outside){
                bcp_reject($f['form'],$f['id'],$entry,[$outside],$f['sources']);
            });
            echo "PASS_GFBRC9_HISTORICAL_WITHOUT_IDENTITY_UNKNOWN\n";
        }
    } else {
        bcp_reject($f['form'],$f['id'],$entry,[$outside],$f['sources']);
    }
    bcp_need(file_put_contents($lab.'/bc-path-child-result','PASS')===4,'historical child evidence');
    return;
}
function bcp_child(string $lab,array $f): void {
    bcp_need(file_put_contents($lab.'/bc-path-child-private.json',wp_json_encode($f))!==false,'historical fixture');
    $out=$lab.'/bc-path-child-result';if(is_file($out))unlink($out);
    $cmd=[PHP_BINARY,getenv('BRC_WP_CLI'),'--path='.getenv('BRC_WP_PATH'),'--user=bootstrap_admin','--quiet','eval-file',__FILE__];
    $env=getenv();$env['BRC_C_PATH_CHILD']='1';
    $proc=proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes,null,$env);
    bcp_need(is_resource($proc),'fresh child start');fclose($pipes[0]);$stdout=stream_get_contents($pipes[1]);fclose($pipes[1]);
    // Never print raw child output (it may contain paths or host internals).
    $stderr=stream_get_contents($pipes[2]);fclose($pipes[2]);$rc=proc_close($proc);
    $allowed=['PASS_GFBRC9_ADMITTED_HISTORICAL_MISSING_NO_SUBSTITUTE',
        'PASS_GFBRC9_ADMITTED_HISTORICAL_EXACT_ZIP_DIAGNOSTIC',
        'PASS_GFBRC9_HISTORICAL_WITHOUT_IDENTITY_UNKNOWN'];
    if($rc!==0){
        foreach(['planner must reject at source boundary','observer must not certify unavailable/unsafe source',
            'unresolved identity cannot certify a clean NEW result','native historical identity and presence agree with original fixture',
            'independently expected names and bytes','real NEW diagnostic positive','synthetic mapping absence'] as $label){
            if(str_contains($stderr,$label)||str_contains($stdout,$label))echo 'GFBRC9_CHILD_FAILED_ASSERTION '.$label.PHP_EOL;
        }
        echo 'GFBRC9_CHILD_EXIT '.(int)$rc.PHP_EOL;
    }
    bcp_need($rc===0&&is_file($out)&&file_get_contents($out)==='PASS','fresh remap rejection');
    foreach(preg_split('/\R/',$stdout) as $line)if(in_array($line,$allowed,true))echo $line.PHP_EOL;
}
$keys=['gf_bulk_rename_options','gf_bulk_rename_per_form_rules','gravityformsaddon_gravityformswebapi_settings'];
$before=array_map(static fn($k)=>get_option($k,false),$keys);
$forms=[];$entries=[];$owned=[];$mu=WPMU_PLUGIN_DIR.'/gfbrc-batch-c-path.php';
$filter=null;
try {
    bcp_need(!file_exists($mu)&&wp_mkdir_p(dirname($mu)),'unique MU fixture');
    update_option($keys[0],['form_id'=>0,'counter_field_id'=>0]);update_option($keys[1],[]);update_option($keys[2],['enabled'=>'1']);
    foreach(['DEFAULT','SEPARATE','OVERLAP','LEGACY','NOSLASH_SEPARATE','NOSLASH_OVERLAP','ADMITTED'] as $label)$forms[$label]=bcp_form($label,$label!=='LEGACY');
    $maps=[
        $forms['SEPARATE']=>['path'=>$lab.'/bc-path-separate/','url'=>home_url('/bc-path-separate/')],
        $forms['OVERLAP']=>['path'=>$lab.'/bc-path-overlap/','url'=>rtrim($wp['baseurl'],'/').'/bc-path-overlap/'],
        $forms['NOSLASH_SEPARATE']=>['path'=>$lab.'/bc-path-no-separate','url'=>home_url('/bc-path-no-separate')],
        $forms['NOSLASH_OVERLAP']=>['path'=>$lab.'/bc-path-no-overlap','url'=>rtrim($wp['baseurl'],'/').'/bc-path-no-overlap'],
        $forms['ADMITTED']=>['path'=>rtrim($wp['basedir'],'/').'/bc-path-admitted/','url'=>rtrim($wp['baseurl'],'/').'/bc-path-admitted/']
    ];
    foreach($maps as $m)bcp_need(wp_mkdir_p($m['path']),'configured root');
    bcp_mu($mu,$maps);$filter=static fn($info,$form)=>$maps[(int)$form]??$info;add_filter('gform_upload_path',$filter,10,2);
    foreach($forms as $label=>$form){
        $multi=$label!=='LEGACY';$valid=!str_starts_with($label,'NOSLASH');
        // Real two-file uploads for both valid custom roots; one-file malformed host controls.
        $expected=[];$paths=[];$source=[];$actual_by_name=[];
        $dir=$lab.'/bc-path-input-'.$form;bcp_need(wp_mkdir_p($dir),'input directory');
        for($i=0;$i<($multi&&$valid?2:1);$i++){
            $n='bc-path-'.$form.'-'.$i.'.txt';$bytes="independent host input $form $i\n";
            $p=$dir.'/'.$n;bcp_need(file_put_contents($p,$bytes)===strlen($bytes),'input write');
            $expected[$n]=$bytes;$paths[]=$p;$owned[$p]=true;
        }
        bcp_submit($form,$paths,$multi);
        $total=0;$rows=GFAPI::get_entries($form,['status'=>'active'],null,['offset'=>0,'page_size'=>5],$total);
        bcp_need(is_array($rows)&&count($rows)===1&&(int)$total===1,'real submission Entry');
        $entry=$rows[0];$id=(int)$entry['id'];$entries[$id]=$form;
        $raw=$entry['1'];$field=GFAPI::get_field($form,1);$urls=$field->to_array($raw);
        bcp_need(is_array($urls)&&count($urls)===count($expected),'native URL multiplicity');
        $root=$maps[$form]['path']??$wp['basedir'];
        foreach($expected as $n=>$bytes){
            $actual=bcp_find($root,$n,$bytes);$source[$actual]=$bytes;$actual_by_name[$n]=$actual;$owned[$actual]=true;
        }
        if(isset($maps[$form])){
            $expected_urls=[];foreach(array_keys($expected) as $n)$expected_urls[]=rtrim($maps[$form]['url'],'/').($valid?'/':'').$n;
            $actual_urls=$urls;sort($actual_urls);sort($expected_urls);
            bcp_need($actual_urls===$expected_urls,'host configured URL shape');
        }
        if(!$valid){bcp_reject($form,$id,$entry,[$outside],$source);echo 'PASS_BATCH_C_PATH_'.$label.PHP_EOL;continue;}
        bcp_exact($form,$id,$expected,$entry,$source);
        // Existing local-file policy excludes query/fragment components,
        // including empty values. Preserve original Entry and source; only
        // add separate synthetic unsupported-reference controls. No other
        // physical file is created by these controls.
        if ($label === 'LEGACY') {
            bcp_without_saved($form,$id,$urls[0],static function() use($form,$id,$expected,$entry,$source){
                bcp_exact($form,$id,$expected,$entry,$source);
            });
            echo "PASS_GFBRC9_UNAMBIGUOUS_LEGACY_WITHOUT_MAPPING\n";
            // A benign equivalent imported URI must still identify the original
            // through the unique configured mapping (not a generic native guess).
            $ref=$urls[0];$offset=strrpos($ref,'/');
            $encoded=substr($ref,0,$offset+1).'%62'.substr($ref,$offset+2);
            bcp_need(rawurldecode($encoded)===rawurldecode($ref),'equivalent imported reference');
            $import_id=(int)bcp_need(GFAPI::add_entry(['form_id'=>$form,'1'=>$encoded,'2'=>'Synthetic equivalent import']),'equivalent import');
            $import=GFAPI::get_entry($import_id);
            bcp_need(is_array($import)&&$import['1']===$encoded,'equivalent import readback');
            bcp_exact($form,$import_id,$expected,$import,$source);
            echo "PASS_GFBRC9_UNAMBIGUOUS_EQUIVALENT_IMPORT\n";
            $suffixes = ['?', '#', '?0', '#0', '?mode=preview', '#section'];
            foreach (['?', '#'] as $delimiter) {
                foreach (['', '0'] as $value) {
                    $suffixes[] = rawurlencode($delimiter) . $value;
                }
            }
            foreach ($suffixes as $suffix) {
                $modified = $urls[0] . $suffix;
                $test_id = (int)bcp_need(GFAPI::add_entry(['form_id'=>$form,
                    '1'=>$modified,'2'=>'Synthetic URL component control']),'synthetic URL control');
                $subject = GFAPI::get_entry($test_id);
                bcp_need(is_array($subject) && $subject['1'] === $modified,'synthetic URL readback');
                bcp_reject($form,$test_id,$subject,['Unsupported file URL'],$source);
            }
            bcp_exact($form,$id,$expected,$entry,$source);
            echo "PASS_BATCH_C_URL_COMPONENT_PRESENCE_FAIL_CLOSED\n";
        }
        if($label==='OVERLAP'){
            // Different configured identities remain ambiguous without an
            // Entry mapping, including when only the true original exists.
            bcp_without_saved($form,$id,$urls[0],static function() use($form,$id,$entry,$outside,$source){
                bcp_reject($form,$id,$entry,[$outside],$source);
            });
            echo "PASS_GFBRC9_AMBIGUOUS_SINGLE_PRESENT_UNKNOWN\n";
            $decoys=[];$historical_decoys=[];$new_root=$lab.'/bc-path-remapped';
            foreach($urls as $url){
                $n=basename(parse_url($url,PHP_URL_PATH));$relative=substr(parse_url($url,PHP_URL_PATH),strlen(rtrim(parse_url($wp['baseurl'],PHP_URL_PATH),'/'))+1);
                bcp_need(str_starts_with($relative,'bc-path-overlap/'),'valid overlap URL');
                $p=$wp['basedir'].'/'.$relative;bcp_need(wp_mkdir_p(dirname($p))&&!file_exists($p),'unique WP decoy');
                bcp_need(file_put_contents($p,'DECOY')===5,'write decoy');$owned[$p]=true;$decoys[$p]='DECOY';
                $new=$new_root.'/'.$n;bcp_need(wp_mkdir_p(dirname($new))&&!file_exists($new),'unique remap decoy');
                bcp_need(file_put_contents($new,'DECOY')===5,'write remap decoy');$owned[$new]=true;$historical_decoys[$new]='DECOY';
            }
            bcp_exact($form,$id,$expected,$entry,$source+$decoys);echo "PASS_BATCH_C_PATH_VALID_HOST_DECOY\n";
            bcp_without_saved($form,$id,$urls[0],static function() use($form,$id,$entry,$outside,$source,$decoys){
                bcp_reject($form,$id,$entry,[$outside],$source+$decoys);
            });
            echo "PASS_GFBRC9_AMBIGUOUS_BOTH_PRESENT_UNKNOWN\n";
            $url=$urls[0];$n=basename(parse_url($url,PHP_URL_PATH));$actual=$actual_by_name[$n];$held=$actual.'.held';
            bcp_need(!file_exists($held)&&rename($actual,$held),'hold synthetic source');
            try{
                $remaining=$source;unset($remaining[$actual]);$remaining[$held]=$source[$actual];
                bcp_reject($form,$id,$entry,[$missing],$remaining+$decoys);
                echo "PASS_BATCH_C_PATH_MISSING_WITH_WP_DECOY\n";
                $escape=$lab.'/bc-path-escape.txt';bcp_need(!file_exists($escape)&&file_put_contents($escape,'OUTSIDE')===7,'outside source');$owned[$escape]=true;
                bcp_need(symlink($escape,$actual),'synthetic symlink');
                try{bcp_reject($form,$id,$entry,[$missing],$remaining+$decoys+[$escape=>'OUTSIDE']);echo "PASS_BATCH_C_PATH_SYMLINK_ESCAPE\n";}
                finally{unlink($actual);}
            }finally{bcp_need(rename($held,$actual),'restore source');}
            $key=GF_Field_FileUpload::get_file_upload_path_meta_key_hash($url);
            $saved=bcp_meta($id,$key);bcp_need(is_array($saved)&&is_string($saved['path']??null)&&is_string($saved['url']??null),'actual saved root metadata');
            try {
                bcp_meta_set($form,$id,$key,'invalid');
                bcp_reject($form,$id,$entry,[$outside],$source+$decoys);
                echo "PASS_BATCH_C_PATH_MALFORMED_METADATA\n";
                $forged=$saved;$forged['path']=$new_root.'/';
                bcp_meta_set($form,$id,$key,$forged);
                bcp_reject($form,$id,$entry,[$outside],$source+$decoys+$historical_decoys);
                echo "PASS_BATCH_C_PATH_METADATA_CANNOT_AUTHORIZE_EXTERNAL_ROOT\n";
            }finally{bcp_meta_set($form,$id,$key,$saved);}
            $changed=$maps;$changed[$form]['path']=$new_root.'/';
            $f=['form'=>$form,'id'=>$id,'urls'=>$urls,'entry'=>$entry,'remap'=>$new_root,'old_root'=>$maps[$form]['path'],
                'sources'=>$source+$decoys+$historical_decoys];
            bcp_mu($mu,$changed);
            try {
                bcp_child($lab,$f);echo "PASS_BATCH_C_PATH_HISTORICAL_REMAP_REJECTS_DECOY\n";
                bcp_need(rename($actual,$held),'hold historical file');
                try{$f['sources'][$held]=$f['sources'][$actual];unset($f['sources'][$actual]);bcp_child($lab,$f);echo "PASS_BATCH_C_PATH_HISTORICAL_MISSING_REJECTS_DECOY\n";}
                finally{bcp_need(rename($held,$actual),'restore historical file');}
            }finally{bcp_mu($mu,$maps);}
            bcp_exact($form,$id,$expected,$entry,$source+$decoys+$historical_decoys);
            echo "PASS_BATCH_C_PATH_RESTORED\n";
        }
        if($label==='ADMITTED'){
            // The actual historical original is within the pre-existing WP
            // URL/path mapping; the changed GF mapping is also configured, but
            // must not replace the Entry-specific historical identity.
            $new_root=$lab.'/bc-path-admitted-remapped';$replacement=[];
            foreach($actual_by_name as $n=>$original){
                $new=$new_root.'/'.$n;
                bcp_need(wp_mkdir_p(dirname($new))&&!file_exists($new),'unique remap fixture');
                bcp_need(file_put_contents($new,'DECOY')===5,'remap fixture write');
                $owned[$new]=true;$replacement[$new]='DECOY';
                bcp_need(wp_normalize_path($original)===wp_normalize_path($wp['basedir'].'/bc-path-admitted/'.$n),'independent existing WP admission');
            }
            $changed=$maps;$changed[$form]['path']=$new_root.'/';
            $f=['form'=>$form,'id'=>$id,'urls'=>$urls,'entry'=>$entry,'remap'=>$new_root,'old_root'=>$maps[$form]['path'],
                'sources'=>$source+$replacement,'expected'=>$expected,'admitted'=>true];
            bcp_mu($mu,$changed);
            try {
                bcp_child($lab,$f);
                echo "PASS_GFBRC9_ADMITTED_HISTORICAL_CHILD\n";
                $actual=reset($actual_by_name);$held=$actual.'.held';
                bcp_need(!file_exists($held)&&rename($actual,$held),'hold admitted historical original');
                try {
                    $f['missing']=true;$f['sources'][$held]=$f['sources'][$actual];unset($f['sources'][$actual]);
                    bcp_child($lab,$f);echo "PASS_GFBRC9_ADMITTED_HISTORICAL_MISSING_CHILD\n";
                } finally {bcp_need(rename($held,$actual),'restore admitted historical original');}
            } finally {bcp_mu($mu,$maps);}
            bcp_exact($form,$id,$expected,$entry,$source+$replacement);
            echo "PASS_GFBRC9_ADMITTED_HISTORICAL_RESTORED\n";
        }
        echo 'PASS_BATCH_C_PATH_'.$label.PHP_EOL;
    }
    $facts=[];
    foreach(['GF_Field_FileUpload','GFFormsModel'] as $class){
        foreach(['get_upload_root_info','get_file_upload_path_info','get_file_upload_path_meta_key_hash','get_physical_file_path'] as $method){
            $row=['case'=>strtoupper($class.'_'.$method),'exists'=>method_exists($class,$method)];
            if($row['exists']){
                $ref=new ReflectionMethod($class,$method);
                $row['public']=$ref->isPublic();$row['static']=$ref->isStatic();
                $row['params']=$ref->getNumberOfParameters();$row['required']=$ref->getNumberOfRequiredParameters();
                $row['source_sha256']=strtoupper(hash_file('sha256',$ref->getFileName()));
            }
            $facts[]=$row;
        }
    }
    $lines=file($lab.'/gfbrc-native-observations.jsonl',FILE_IGNORE_NEW_LINES|FILE_SKIP_EMPTY_LINES);
    bcp_need(is_array($lines)&&count($lines)===8,'historical experiment inventory');
    foreach($lines as $line)$facts[]=json_decode($line,true,512,JSON_THROW_ON_ERROR);
    $current=file($lab.'/gfbrc-current-observations.jsonl',FILE_IGNORE_NEW_LINES|FILE_SKIP_EMPTY_LINES);
    bcp_need(is_array($current)&&count($current)>0&&count($current)===12,'current experiment inventory');
    foreach($current as $line)$facts[]=json_decode($line,true,512,JSON_THROW_ON_ERROR);
    $report=['scenario'=>'gfbrc-9-native-historical-mapping','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$facts];
    // Only bounded method metadata and classification/counts; never paths, source, or URLs.
    echo 'GFBRC9_NATIVE_MAPPING_OBSERVATIONS '.wp_json_encode($report).PHP_EOL;
    echo "PASS_BATCH_C_PATH_ACTUAL_GF_UPLOADS_EXACT_ZIP_AND_FAIL_CLOSED\n";
} finally {
    if($filter!==null)remove_filter('gform_upload_path',$filter,10);
    if(is_file($mu))unlink($mu);
    foreach($keys as $i=>$key){if($before[$i]===false)delete_option($key);else update_option($key,$before[$i]);}
    // Clear only generated fixtures after every preservation assertion; no native
    // deletion attempt may interpret malformed or remapped synthetic upload data.
    foreach($forms as $form){
        $ids=GFAPI::get_entry_ids($form,[],null,['offset'=>0,'page_size'=>20]);
        bcp_need(is_array($ids)&&count($ids)<20,'bounded fixture cleanup');
        foreach($ids as $id){
            $e=GFAPI::get_entry($id);bcp_need(is_array($e)&&(int)$e['form_id']===$form,'cleanup identity');
            bcp_need(GFAPI::update_entry_field($id,1,''),'cleanup clear');
            bcp_need((GFAPI::get_entry($id)['1']??'')==='','cleanup readback');
        }
        bcp_need(GFAPI::delete_form($form),'cleanup form');
    }
    foreach($owned as $p=>$_)if(is_file($p)||is_link($p))unlink($p);
    foreach(['bc-path-child-private.json','bc-path-child-result'] as $p)if(is_file($lab.'/'.$p))unlink($lab.'/'.$p);
}
