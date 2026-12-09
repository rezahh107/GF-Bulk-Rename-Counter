<?php
/** Batch C / PR53-005: authentic GF roundtrip, independent expected ZIP bytes. */
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_WORKFLOW') !== 'Native WordPress ZIP qualification' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    getenv('BRC_LAB_DIR') !== '/tmp/brc-lab' || !class_exists('GFAPI') ||
    !defined('BDFGF_VERSION') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic qualification required');
}
use GFBulkRename\Flat_Zip_Download as Flat;
use GFBulkRename\New_Identity_Crosscheck as Check;
use GFBulkRename\No_Eligible_Files_Exception;

function bc_parser_need($ok, string $label) {
    if (!$ok || is_wp_error($ok)) throw new RuntimeException($label);
    return $ok;
}
function bc_parser_form(bool $multi): int {
    return (int)bc_parser_need(GFAPI::add_form(['title'=>'Batch C synthetic parser',
        'fields'=>[['id'=>1,'type'=>'fileupload','label'=>'Files','multipleFiles'=>$multi,
            'storageType'=>$multi?'JSON':'','allowedExtensions'=>'txt']],
        'button'=>['type'=>'text','text'=>'Submit']]),'form creation');
}
function bc_parser_zip(array $plan,array $expected): void {
    $file=Flat::write_verified_zip($plan);
    try {
        $z=new ZipArchive();bc_parser_need($z->open($file)===true,'ZIP open');
        try {
            bc_parser_need($z->numFiles===count($expected),'exact member count');
            $actual=[];
            for($i=0;$i<$z->numFiles;$i++){
                $name=$z->getNameIndex($i);$bytes=$z->getFromIndex($i);
                bc_parser_need(is_string($name)&&is_string($bytes)&&!array_key_exists($name,$actual),'unique readable member');
                $actual[$name]=$bytes;
            }
            ksort($actual);ksort($expected);
            bc_parser_need($actual===$expected,'independently expected names and bytes');
        } finally {$z->close();}
    } finally {unlink($file);}
}
$keys=['gf_bulk_rename_options','gf_bulk_rename_per_form_rules'];
$before=array_map(static fn($k)=>get_option($k,false),$keys);
$forms=[];$sources=[];$entries=[];
try {
    update_option($keys[0],['form_id'=>0,'counter_field_id'=>0]);update_option($keys[1],[]);
    $forms[]=$multi=bc_parser_form(true);$forms[]=$single=bc_parser_form(false);
    $a=wp_upload_bits('bc-parser-a.txt',null,"alpha\n");$b=wp_upload_bits('bc-parser-b.txt',null,"bravo\n");
    bc_parser_need(empty($a['error'])&&empty($b['error']),'independent sources');
    $sources=[$a['file']=>"alpha\n",$b['file']=>"bravo\n"];
    $ua=$a['url'];$ub=$b['url'];$na=basename($a['file']);$nb=basename($b['file']);
    // Explicit independent outcomes, not derived from candidate parser or plan.
    $cases=[
        ['LIST',$multi,wp_json_encode([$ua,$ub]),'ZIP',[$na=>"alpha\n",$nb=>"bravo\n"],2],
        ['REPEAT',$multi,wp_json_encode([$ua,$ua]),'ZIP',[],2],
        ['LEGACY',$single,$ua,'ZIP',[$na=>"alpha\n"],1],
        ['EMPTY_ARRAY',$multi,'[]','EMPTY',[],0],
        ['EMPTY_FIELD',$multi,'','EMPTY',[],0],
        ['EMPTY_OBJECT',$multi,'{}','MULTIFILE',[],null],
        ['NUMERIC_OBJECT',$multi,wp_json_encode((object)[$ua,$ub]),'MULTIFILE',[],null],
        ['DUPLICATE_KEY',$multi,'{"0":'.wp_json_encode($ua).',"0":'.wp_json_encode($ub).'}','MULTIFILE',[],null],
        ['NAMED_OBJECT',$multi,wp_json_encode(['name'=>$ua]),'MULTIFILE',[],null],
        ['MIXED_INVALID',$multi,wp_json_encode([$ua,(object)[]]),'REFERENCE',[],null],
        ['NESTED_ARRAY',$multi,wp_json_encode([$ua,[$ub]]),'REFERENCE',[],null],
        ['EMPTY_ITEM',$multi,wp_json_encode([$ua,' ']),'REFERENCE',[],null],
    ];
    foreach($cases as [$name,$form,$raw,$expected,$members,$count]){
        $id=(int)bc_parser_need(GFAPI::add_entry(['form_id'=>$form,'1'=>$raw]),'entry creation');
        $entries[$id]=$form;
        $entry=GFAPI::get_entry($id);
        bc_parser_need(is_array($entry)&&($entry['1']??'')===$raw&&($entry['status']??null)==='active','exact stored GF value');
        if($name==='REPEAT'){
            $suffix=pathinfo($na,PATHINFO_FILENAME).'-'.$id.'.'.pathinfo($na,PATHINFO_EXTENSION);
            $members=[$na=>"alpha\n",$suffix=>"alpha\n"];
        }
        foreach([false,true] as $bounded){
            $outcome='ZIP';$plan=[];
            try {
                $admit=$bounded?static function($bytes){bc_parser_need(is_int($bytes)&&$bytes>=0,'bounded source size');}:null;
                $plan=Flat::plan($form,[$id],$admit);
            } catch(No_Eligible_Files_Exception $e){$outcome='EMPTY';}
            catch(RuntimeException $e){
                $outcome=match($e->getMessage()){
                    'Invalid stored multi-file data'=>'MULTIFILE',
                    'Invalid stored upload reference'=>'REFERENCE',
                    default=>'OTHER'
                };
            }
            bc_parser_need($outcome===$expected,'parser outcome '.$name.' '.($bounded?'BOUNDED':'SHARED'));
            if($outcome==='ZIP'){
                bc_parser_need(count($plan)===$count,'exact planned count');
                bc_parser_zip($plan,$members);
            }
        }
        $ob=Check::observe($form,[['id'=>$id,'status'=>'active']],[],[]);
        bc_parser_need(($ob['complete']??false)===($count!==null),'observer validity '.$name);
        if($count!==null)bc_parser_need(count($ob['occurrences'])===$count,'observer multiplicity '.$name);
        bc_parser_need(GFAPI::get_entry($id)===$entry,'original Entry unchanged');
        foreach($sources as $path=>$bytes)bc_parser_need(file_get_contents($path)===$bytes,'original source unchanged');
        bc_parser_need(get_option('gfbrc_new_coverage_'.$form,false)===false &&
            get_option('gfbrc_new_pending_'.$form,false)===false,'no NEW/ACK state creation');
        echo 'PASS_BATCH_C_PARSER_'.$name.PHP_EOL;
    }
    echo "PASS_BATCH_C_PARSER_SHARED_BOUNDED_NEW_OBSERVER_EXACT_BYTES\n";
} finally {
    foreach($keys as $i=>$key){if($before[$i]===false)delete_option($key);else update_option($key,$before[$i]);}
    // The host's deletion routine cannot consume intentionally malformed upload JSON.
    // Normalize only our tracked disposable fixtures, after all preservation assertions.
    foreach($entries as $id=>$form){
        $entry=GFAPI::get_entry($id);
        bc_parser_need(is_array($entry)&&(int)$entry['form_id']===$form,'cleanup fixture identity');
        bc_parser_need(GFAPI::update_entry_field($id,1,''),'cleanup clear synthetic upload');
        $cleared=GFAPI::get_entry($id);
        bc_parser_need(is_array($cleared)&&($cleared['1']??'')==='','cleanup clear readback');
    }
    foreach($forms as $form)bc_parser_need(GFAPI::delete_form($form),'cleanup form deletion');
    foreach($sources as $path=>$_)if(is_file($path))unlink($path);
}
