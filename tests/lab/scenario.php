<?php
// Existing disposable focused lab; ordinary synthetic test accounts only.
if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_EVENT_NAME') !== 'push' ||
    getenv('GITHUB_WORKFLOW') !== 'Focused WordPress engineering laboratory' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    !class_exists('GFAPI') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic experiment required');
}
function need($value, $label) {
    if ($value === false || is_wp_error($value)) throw new RuntimeException($label);
    return $value;
}
$root = getenv('BRC_LAB_DIR');
if ($root !== '/tmp/brc-lab') throw new RuntimeException('Unexpected lab');
$file = $root.'/entry-review-fixture.json';
$action = getenv('BRC_REVIEW_ACTION');
if (in_array($action, ['read', 'trash', 'delete'], true)) {
    $f = json_decode(file_get_contents($file), true, 512, JSON_THROW_ON_ERROR);
    $entry = GFAPI::get_entry($f['ids']['D']);
    if ($action !== 'read') {
        if (!is_array($entry) || (int)$entry['form_id'] !== $f['form'] || $entry['5'] !== $f['markers']['D'])
            throw new RuntimeException('Synthetic target mismatch');
        if ($action === 'trash') {
            need(GFAPI::update_entry_property($f['ids']['D'], 'status', 'trash'), 'Trash fixture');
            if (GFAPI::get_entry($f['ids']['D'])['status'] !== 'trash') throw new RuntimeException('Trash not observed');
        } else {
            need(GFAPI::delete_entry($f['ids']['D']), 'Delete fixture');
            if (!is_wp_error(GFAPI::get_entry($f['ids']['D']))) throw new RuntimeException('Deletion not observed');
        }
        return;
    }
    $state = [get_option('gfbrc_new_coverage_'.$f['form'], false), get_option('gfbrc_new_pending_'.$f['form'], false)];
    foreach ($f['ids'] as $id) {
        $e = GFAPI::get_entry($id);
        // Native read flags may change during legitimate viewing; compare business state.
        $state[] = is_wp_error($e) ? 'ABSENT' : [(int)$e['id'], (int)$e['form_id'], $e['status'], $e['1'] ?? '', $e['5'] ?? ''];
    }
    echo 'STATE '.hash('sha256', wp_json_encode($state)).PHP_EOL;
    return;
}
if (file_exists($file)) throw new RuntimeException('Fixture exists');
$form = (int)need(GFAPI::add_form(['title'=>'Synthetic review mixed','fields'=>[
    ['id'=>1,'type'=>'fileupload','label'=>'Upload'],
    ['id'=>5,'type'=>'text','label'=>'Review identity']
], 'button'=>['type'=>'text','text'=>'Submit']]), 'Create form');
$upload = wp_upload_bits('gfbrc-review-source.txt', null, "synthetic review source\n");
if (!empty($upload['error'])) throw new RuntimeException('Synthetic upload failed');
$markers = ['A'=>'GFBRC_REVIEW_EMPTY_A','B'=>'GFBRC_REVIEW_FILE_B','D'=>'GFBRC_REVIEW_STALE_D'];
$ids = [];
foreach ($markers as $key=>$marker) {
    $data = ['form_id'=>$form, '5'=>$marker];
    if ($key === 'B') $data['1'] = $upload['url'];
    $id = (int)need(GFAPI::add_entry($data), 'Create entry');
    $entry = GFAPI::get_entry($id);
    if (!is_array($entry) || (int)$entry['form_id'] !== $form || $entry['5'] !== $marker)
        throw new RuntimeException('Fixture readback mismatch');
    $ids[$key] = $id;
}
add_role('gfbrc_review_viewer','Synthetic review viewer',['read'=>true,'gravityforms_view_entries'=>true]);
$accounts = [];
foreach (['admin'=>'administrator','viewer'=>'gfbrc_review_viewer','denied'=>'subscriber'] as $key=>$role) {
    $login = 'review_'.$key;
    $password = wp_generate_password(32, false);
    $uid = (int)need(wp_create_user($login, $password, $login.'@example.invalid'), 'Create fixture account');
    (new WP_User($uid))->set_role($role);
    wp_set_current_user($uid);
    if ((bool)GFCommon::current_user_can_any('gravityforms_view_entries') !== ($key !== 'denied') ||
        (bool)current_user_can('manage_options') !== ($key === 'admin')) throw new RuntimeException('Role mismatch');
    $accounts[$key] = ['login'=>$login, 'password'=>$password];
}
$data = ['form'=>$form,'list_url'=>admin_url('admin.php?page=gf_entries&id='.$form),'ids'=>$ids,'markers'=>$markers,'zero_expected'=>[$ids['A'],$ids['D']]];
foreach ([$file=>$data, $root.'/entry-review-accounts.json'=>$accounts] as $p=>$value) {
    if (file_put_contents($p, wp_json_encode($value), LOCK_EX) === false) throw new RuntimeException('Fixture write failed');
    chmod($p, 0600);
}
