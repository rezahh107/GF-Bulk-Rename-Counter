<?php
/** Focused ISS-57-005: benign URL representation and file identity.
 * Actual GF submissions, distinct input bytes, explicit synthetic import controls.
 * No alternate-root admission, traversal probes, production writes or raw paths in evidence.
 */
if (!defined('WP_CLI') || !WP_CLI ||
    getenv('GITHUB_WORKFLOW') !== 'Focused WordPress engineering laboratory' ||
    getenv('GITHUB_EVENT_NAME') !== 'push' || getenv('BRC_LAB_DIR') !== '/tmp/brc-lab' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    !class_exists('GFAPI') || !defined('BDFGF_VERSION') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic GF qualification required');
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

function url_original($root, $input): string {
    $hits = [];
    foreach (new RecursiveIteratorIterator(new RecursiveDirectoryIterator($root, FilesystemIterator::SKIP_DOTS)) as $f) {
        if ($f->isFile() && !$f->isLink() && $f->getSize() === strlen($input) &&
            file_get_contents($f->getPathname()) === $input) {
            $hits[] = $f->getPathname();
        }
    }
    bcp_need(count($hits) === 1, 'unique source by independent input bytes');
    return realpath($hits[0]);
}
function url_case(int $form, array $entry, string $expected, string $bytes, string $case): array {
    $id = (int)$entry['id'];
    $field = GFAPI::get_field($form,1);
    $refs = $field->to_array($entry['1']);
    bcp_need(is_array($refs) && count($refs) === 1 && is_string($refs[0]), 'native single file reference');
    $url = $refs[0]; $path = parse_url($url, PHP_URL_PATH);
    bcp_need(is_string($path), 'host URI path');
    $saved = maybe_unserialize(gform_get_meta($id,GF_Field_FileUpload::get_file_upload_path_meta_key_hash($url)));
    $native = GFFormsModel::get_physical_file_path($url,$id);
    $native_state = !is_string($native) || !is_file($native) ? 'UNAVAILABLE' :
        (realpath($native) === $expected ? 'EXACT' : 'OTHER');
    $planner = 'REJECTED'; $zip = 'NOT_RUN'; $name_same = false;
    try {
        $plan = Flat::plan($form,[$id]);
        if (count($plan) !== 1 || !is_string($plan[0]['source'] ?? null)) {
            $planner = 'INVALID_INVENTORY';
        } elseif (realpath($plan[0]['source']) !== $expected || $plan[0]['sha256'] !== hash('sha256',$bytes) ||
            $plan[0]['size'] !== strlen($bytes) || $plan[0]['url'] !== $url) {
            $planner = 'OTHER';
        } else {
            $planner = 'EXACT';
            $temp = Flat::write_verified_zip($plan);
            try {
                $archive = new ZipArchive();
                bcp_need($archive->open($temp) === true, 'ZIP open');
                try {
                    $zip = ($archive->numFiles === 1 && $archive->getFromIndex(0) === $bytes) ? 'EXACT' : 'MISMATCH';
                    $name_same = $archive->numFiles === 1 && $archive->getNameIndex(0) === basename($expected);
                } finally { $archive->close(); }
            } finally { Flat::release_owned_zip($temp); }
        }
    } catch (RuntimeException $e) { /* observable rejecting result, no raw diagnostic */ }
    $ob = Check::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
    $samples = Check::sample_sources($form,$ob);
    $diag = count($samples) === 1 && ($samples[0]['sha256'] ?? null) === hash('sha256',$bytes) &&
        ($samples[0]['size'] ?? null) === strlen($bytes) ? 'EXACT' :
        (count($samples) === 1 && $samples[0] === null ? 'UNKNOWN' : 'OTHER');
    bcp_need(GFAPI::get_entry($id) === $entry && file_get_contents($expected) === $bytes &&
        get_option('gfbrc_new_coverage_'.$form,false) === false &&
        get_option('gfbrc_new_pending_'.$form,false) === false,'original fixture and NEW state preserved');
    return ['case'=>$case,'percent_escape'=>preg_match('/%[0-9a-fA-F]{2}/',$path) === 1,
        'literal_plus'=>strpos($path,'+') !== false,'non_ascii'=>preg_match('/[^\x00-\x7f]/',$path) === 1,
        'saved_mapping'=>is_array($saved),'native'=>$native_state,'planner'=>$planner,
        'zip'=>$zip,'zip_name_same_basename'=>$name_same,'observer'=>$diag,'entry_unchanged'=>true,'source_unchanged'=>true];
}
$lab = getenv('BRC_LAB_DIR'); $wp = wp_upload_dir();
$keys=['gf_bulk_rename_options','gf_bulk_rename_per_form_rules','gravityformsaddon_gravityformswebapi_settings'];
$original = array_map(static fn($key)=>get_option($key,false),$keys);
$forms=[];$paths=[];$rows=[];
try {
    update_option($keys[0],['form_id'=>0,'counter_field_id'=>0]);
    update_option($keys[1],[]);
    update_option($keys[2],['enabled'=>'1']);
    foreach (['ASCII'=>'report-alpha.txt','SPACE'=>'report space.txt',
              'UNICODE'=>'گزارش-آزمون.txt','PERCENT'=>'report-50%.txt','PLUS'=>'report+alpha.txt'] as $case=>$name) {
        $form = bcp_form('URL '.$case,false); $forms[]=$form;
        $dir=$lab.'/url-input-'.$form;
        bcp_need(wp_mkdir_p($dir),'input directory');
        $input=$dir.'/'.$name;
        $bytes="GFBRC independent URL fixture ".$case." ".$form."\n";
        bcp_need(file_put_contents($input,$bytes)===strlen($bytes),'input write');
        $paths[]=$input;
        bcp_submit($form,[$input],false);
        $total=0;$entries=GFAPI::get_entries($form,['status'=>'active'],null,['offset'=>0,'page_size'=>5],$total);
        bcp_need(is_array($entries)&&count($entries)===1&&(int)$total===1,'actual GF submission persisted');
        $entry=$entries[0];
        $expected=url_original($wp['basedir'],$bytes); $paths[]=$expected;
        $rows[]=url_case($form,$entry,$expected,$bytes,$case.'_NATIVE');
        if ($case==='ASCII' || $case==='UNICODE') {
            // Encode an unreserved ASCII letter in the basename only. This is
            // a benign equivalent URI representation, not an escape/path probe.
            $ref=GFAPI::get_field($form,1)->to_array($entry['1'])[0];
            $slash=strrpos($ref,'/');
            bcp_need($slash!==false,'reference basename');
            $filename=substr($ref,$slash+1);
            $encoded=preg_replace_callback('/(?<!%)[g-zG-Z]/',static fn($m)=>'%'.strtoupper(bin2hex($m[0])),$filename,1,$count);
            if ($count===1 && is_string($encoded) && rawurldecode($encoded)===rawurldecode($filename)) {
                $variant=substr($ref,0,$slash+1).$encoded;
                $new=bcp_need(GFAPI::add_entry(['form_id'=>$form,'1'=>$variant,'2'=>'Synthetic import representation']),'synthetic import');
                $record=GFAPI::get_entry((int)$new);
                bcp_need(is_array($record)&&$record['1']===$variant,'import exact stored reference');
                $rows[]=url_case($form,$record,$expected,$bytes,$case.'_ENCODED_IMPORT');
            }
        }
    }
    bcp_need(count($rows)>=6,'missing representation controls');
    bcp_need($rows[0]['native']==='EXACT'&&$rows[0]['planner']==='EXACT'&&
        $rows[0]['zip']==='EXACT'&&$rows[0]['observer']==='EXACT','ASCII healthy control');
    $report=['scenario'=>'gfbrc-9-benign-url-identity','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$rows];
    bcp_need(file_put_contents($lab.'/focused-result.json',wp_json_encode($report))!==false,'bounded evidence');
} finally {
    foreach ($keys as $i=>$key) {
        if ($original[$i]===false) delete_option($key); else update_option($key,$original[$i]);
    }
    foreach ($forms as $form) {
        $ids=GFAPI::get_entry_ids($form,[],null,['offset'=>0,'page_size'=>10]);
        bcp_need(is_array($ids)&&count($ids)<10,'synthetic cleanup inventory');
        foreach ($ids as $id) {
            $entry=GFAPI::get_entry($id);
            bcp_need(is_array($entry)&&(int)$entry['form_id']===$form,'synthetic cleanup identity');
            bcp_need(GFAPI::update_entry_field($id,1,''),'clear only synthetic reference');
            bcp_need((GFAPI::get_entry($id)['1']??'')==='','synthetic cleanup readback');
        }
        bcp_need(GFAPI::delete_form($form),'synthetic form cleanup');
    }
    foreach ($paths as $path) if (is_file($path)) unlink($path);
}
