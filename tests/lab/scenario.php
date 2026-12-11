<?php
// Disposable synthetic fixture only; no candidate/host source modifications.
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_EVENT_NAME') !== 'push' ||
    getenv('GITHUB_WORKFLOW') !== 'Focused WordPress engineering laboratory' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    !class_exists('GFAPI') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic experiment required');
}
function need($x, $label) {
    if ($x === false || is_wp_error($x)) throw new RuntimeException($label);
    return $x;
}
$root=getenv('BRC_LAB_DIR');
$file=$root.'/entry-review-fixture.json';
if (getenv('BRC_REVIEW_ACTION')==='read') {
    $f=json_decode(file_get_contents($file),true,512,JSON_THROW_ON_ERROR);
    $state=[];
    foreach ([$f['mixed'],$f['zero']] as $id) {
        $state[]=[get_option('gfbrc_new_coverage_'.$id,false),get_option('gfbrc_new_pending_'.$id,false)];
    }
    echo 'STATE '.hash('sha256',wp_json_encode($state)).PHP_EOL;
    return;
}
if (getenv('BRC_REVIEW_ACTION')==='delete') {
    $f=json_decode(file_get_contents($file),true,512,JSON_THROW_ON_ERROR);
    need(GFAPI::delete_entry($f['deleted']),'delete synthetic entry');
    if (!is_wp_error(GFAPI::get_entry($f['deleted']))) throw new RuntimeException('Deletion not observed');
    return;
}
if (file_exists($file)) throw new RuntimeException('fixture exists');
function form($title) {
    return (int)need(GFAPI::add_form(['title'=>$title,'fields'=>[
        ['id'=>1,'type'=>'fileupload','label'=>'Upload'],
        ['id'=>2,'type'=>'fileupload','label'=>'Multiple','multipleFiles'=>true],
        ['id'=>5,'type'=>'text','label'=>'Review identity']
    ],'button'=>['type'=>'text','text'=>'Submit']]),'create form');
}
function row($f,$marker,$fields=[]) {
    $id=(int)need(GFAPI::add_entry(['form_id'=>$f,'5'=>$marker]+$fields),'create entry');
    $e=GFAPI::get_entry($id);
    if (!is_array($e)||(int)$e['form_id']!==$f||$e['5']!==$marker) throw new RuntimeException('fixture readback mismatch');
    return $id;
}
function exclude_upload($id,$f,$url) {
    gform_update_meta($id,'bdfgf_deleted_file_urls',[$url],$f);
    gform_update_meta($id,'bdfgf_files_deleted',1,$f);
}
function cookies($uid,$role) {
    $expires=time()+1800;
    $token=WP_Session_Tokens::get_instance($uid)->create($expires);
    $result=[];
    foreach ([AUTH_COOKIE=>wp_generate_auth_cookie($uid,$expires,'auth',$token),
              LOGGED_IN_COOKIE=>wp_generate_auth_cookie($uid,$expires,'logged_in',$token)] as $name=>$value) {
        $result[]=['name'=>$name,'value'=>$value,'domain'=>'127.0.0.1','path'=>'/',
            'secure'=>false,'httpOnly'=>true,'expires'=>$expires];
    }
    $p=getenv('BRC_LAB_DIR').'/entry-review-'.$role.'.json';
    file_put_contents($p,wp_json_encode($result));chmod($p,0600);
}
$m=form('Synthetic review mixed');
$z=form('Synthetic review zero');
$other=form('Synthetic review other');
$upload=wp_upload_bits('gfbrc-review-source.txt',null,"synthetic review source\n");
if (!empty($upload['error'])) throw new RuntimeException('synthetic upload failed');
$url=$upload['url'];
$markers=['A'=>'GFBRC_REVIEW_EMPTY_A','B'=>'GFBRC_REVIEW_REPEAT_B','C'=>'GFBRC_REVIEW_EXCLUDED_C',
'D'=>'GFBRC_REVIEW_STALE_D','T'=>'GFBRC_REVIEW_TRASH_T','E'=>'GFBRC_REVIEW_ZERO_E',
'F'=>'GFBRC_REVIEW_ZERO_F','X'=>'GFBRC_REVIEW_OTHER_X'];
$a=row($m,$markers['A']);
$b=row($m,$markers['B'],['2'=>wp_json_encode([$url,$url])]);
$c=row($m,$markers['C'],['1'=>$url]);exclude_upload($c,$m,$url);
$d=row($m,$markers['D']);
$t=row($m,$markers['T']);need(GFAPI::update_entry_property($t,'status','trash'),'trash synthetic entry');
$e=row($z,$markers['E']);
$f=row($z,$markers['F'],['1'=>$url]);exclude_upload($f,$z,$url);
$x=row($other,$markers['X']);
if (GFAPI::get_entry($t)['status']!=='trash') throw new RuntimeException('trash not observed');
$admin=(int)get_user_by('login','bootstrap_admin')->ID;
add_role('gfbrc_review_viewer','Synthetic review viewer',['read'=>true,'gravityforms_view_entries'=>true]);
foreach (['viewer'=>'gfbrc_review_viewer','denied'=>'subscriber'] as $role=>$wp_role) {
    $uid=(int)need(wp_create_user('review_'.$role,wp_generate_password(32),'review_'.$role.'@example.invalid'),'user');
    (new WP_User($uid))->set_role($wp_role);
    wp_set_current_user($uid);
    if ((bool)GFCommon::current_user_can_any('gravityforms_view_entries')!==($role==='viewer') || current_user_can('manage_options'))
        throw new RuntimeException('role mismatch');
    cookies($uid,$role);
}
wp_set_current_user($admin);cookies($admin,'admin');
$data=['mixed'=>$m,'zero'=>$z,'other'=>$other,'a'=>$a,'b'=>$b,'c'=>$c,'deleted'=>$d,'trash'=>$t,
 'e'=>$e,'f'=>$f,'x'=>$x,'markers'=>$markers,'mixed_expected'=>[$a,$c,$d],'zero_expected'=>[$e,$f]];
file_put_contents($file,wp_json_encode($data));chmod($file,0600);
