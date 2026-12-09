<?php
// GFBRC-8: rejecting regression on the authentic installed subject.
if (!defined('WP_CLI') || !WP_CLI || get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    !class_exists('GFAPI') || BDFGF_VERSION !== '4.2.0') {
    throw new RuntimeException('Disposable authentic experiment required');
}
function need($ok, $why) { if (!$ok || is_wp_error($ok)) throw new RuntimeException($why); return $ok; }
$lab = getenv('BRC_LAB_DIR');
$saved_options=[get_option('gf_bulk_rename_options',false),get_option('gf_bulk_rename_per_form_rules',false)];
$form = (int)need(GFAPI::add_form(['title'=>'Synthetic interruption','fields'=>[
    ['id'=>1,'type'=>'fileupload','label'=>'File'],['id'=>5,'type'=>'text','label'=>'Counter']
], 'button'=>['type'=>'text','text'=>'Submit']]), 'form');
$bytes = random_bytes(24 * 1024 * 1024);
$upload = wp_upload_bits('focused-interruption-source.txt', null, $bytes);
need(empty($upload['error']), 'upload');
unset($bytes);
$id = (int)need(GFAPI::add_entry(['form_id'=>$form, '1'=>$upload['url'], '5'=>'125']), 'entry');
$entry = GFAPI::get_entry($id);
$sha = hash_file('sha256', $upload['file']);
update_option('gf_bulk_rename_options', ['form_id'=>0,'counter_field_id'=>5]);
update_option('gf_bulk_rename_per_form_rules', []);
$user = get_user_by('login','bootstrap_admin');
need($user, 'admin');
wp_set_current_user((int)$user->ID);
$expires = time()+1800;
$token = WP_Session_Tokens::get_instance((int)$user->ID)->create($expires);
$logged = wp_generate_auth_cookie((int)$user->ID,$expires,'logged_in',$token);
$_COOKIE[LOGGED_IN_COOKIE] = $logged;
$cookie = AUTH_COOKIE.'='.wp_generate_auth_cookie((int)$user->ID,$expires,'auth',$token).'; '.LOGGED_IN_COOKIE.'='.$logged;
$input = ['form'=>$form,'entry'=>$id,'nonce'=>wp_create_nonce('gfbrc_independent_flat_zip_'.$form),
    'cookie'=>$cookie,'temp'=>get_temp_dir(),'sha'=>$sha,'source_size'=>filesize($upload['file']),
    'new_nonce'=>wp_create_nonce('gfbrc_new_'.$form)];
$private = $lab.'/interrupt-input.json';
need(file_put_contents($private,wp_json_encode($input))!==false,'input');
chmod($private,0600);
$mu = WP_CONTENT_DIR.'/mu-plugins/gfbrc-focused-abort-observer.php';
need(!file_exists($mu), 'observer already exists');
if (!is_dir(dirname($mu))) need(wp_mkdir_p(dirname($mu)), 'mu directory');
$observer = <<<'PHP'
<?php
// Disposable, read-only server shutdown witness. No product cleanup.
$gfbrc_observe_abort = static function () {
    if (get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080') return;
    if (($_SERVER['HTTP_X_GFBRC_TEST_IGNORE'] ?? '') === '1') ignore_user_abort(true);
    register_shutdown_function(static function () {
        file_put_contents('/tmp/brc-lab/interrupt-shutdown.json', wp_json_encode([
            'aborted'=>connection_aborted(), 'status'=>connection_status(),
            'ignore_abort'=>ignore_user_abort()
        ]));
    });
};
add_action('admin_post_gfbrc_flat_zip_download', $gfbrc_observe_abort, 0);
add_action('wp_ajax_gfbrc_new_download', $gfbrc_observe_abort, 0);
PHP;
need(file_put_contents($mu,$observer)!==false,'observer');
try {
    $cmd = ['python3', dirname(__FILE__).'/interrupt-http.py', $lab];
    $proc=proc_open($cmd,[0=>['pipe','r'],1=>['pipe','w'],2=>['pipe','w']],$pipes);
    need(is_resource($proc),'client');
    fclose($pipes[0]); $out=stream_get_contents($pipes[1]); fclose($pipes[1]);
    $err=stream_get_contents($pipes[2]); fclose($pipes[2]);
    $status=proc_close($proc);
    if ($status!==0) throw new RuntimeException('HTTP observer failed: '.$err);
    $cases=json_decode($out,true,512,JSON_THROW_ON_ERROR);
    need(GFAPI::get_entry($id)===$entry && hash_file('sha256',$upload['file'])===$sha, 'original changed');
    foreach ($cases as $case) need($case['cleanup']===true,'temporary ZIP not cleaned');
    $cases[]=['case'=>'ORIGINAL_DATA','entry_unchanged'=>true,'source_unchanged'=>true];
    $report=['scenario'=>'gfbrc-8-http-interruption','scenario_source_sha256'=>hash_file('sha256',__FILE__),'cases'=>$cases];
    echo wp_json_encode($report).PHP_EOL;
    } finally {
    unlink($mu); unlink($private);
    foreach (['gf_bulk_rename_options','gf_bulk_rename_per_form_rules'] as $i=>$key) {
        if ($saved_options[$i]===false) delete_option($key); else update_option($key,$saved_options[$i]);
    }
    // Only the fresh synthetic form's two NEW options, after the consumer checks.
    delete_option('gfbrc_new_coverage_'.$form);
    delete_option('gfbrc_new_pending_'.$form);
    GFAPI::delete_form($form);
    if (is_file($upload['file'])) unlink($upload['file']);
}
