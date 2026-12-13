<?php
/** Real GFAPI creation/status-change fixtures for the NEW browser journey. */
if (!defined('ABSPATH') || !class_exists('GFAPI')) { throw new RuntimeException('Real GF API required'); }
$lab = getenv('BRC_LAB_DIR');
$cases = json_decode(file_get_contents($lab . '/independent.json'), true, 512, JSON_THROW_ON_ERROR)['cases'];
$action = (string)getenv('BRC_NEW_ACTION');
$lifecycle = getenv('BRC_NEW_LIFECYCLE') === '1';
require_once __DIR__.'/new-fixture-identity.php';
$scope = getenv('BRC_NEW_FIXTURE');
$scope = $scope === false || $scope === '' ? ($lifecycle ? 'upgrade' : 'browser') : $scope;
[$fixture_path,$old_key,$zero_key,$fixture_title] = gfbrc_fixture_identity($lab,$scope,$lifecycle);
$setup = $action === 'setup' || ($lifecycle && $action === 'setup_lifecycle');
$form = $setup ? 0 : (int)(json_decode(file_get_contents($fixture_path), true)['form'] ?? 0);
if ($lifecycle && (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_WORKFLOW') !== 'Native WordPress ZIP qualification' ||
    $lab !== '/tmp/brc-lab' || get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080')) {
    throw new RuntimeException('Disposable authentic lifecycle lab required');
}
if (!$setup) {
    $fixture_form = GFAPI::get_form($form);
    if (!is_array($fixture_form) || ($fixture_form['title'] ?? null) !== $fixture_title) {
        throw new RuntimeException('NEW fixture identity changed');
    }
}
$source = GFAPI::get_entry((int)$cases['one']['entry_ids'][0]);
$url = (string)$source['1'];
$report = ['form' => $form, 'action' => $action];
if ($setup) {
    if (file_exists($fixture_path)) { throw new RuntimeException('NEW fixture already bound'); }
    $form = GFAPI::add_form([
        'title' => $fixture_title,
        'fields' => [
            ['id' => 1, 'type' => 'fileupload', 'label' => 'Single'],
            ['id' => 2, 'type' => 'fileupload', 'label' => 'Multiple', 'multipleFiles' => true],
            ['id' => 5, 'type' => 'text', 'label' => 'Group'],
        ],
        'button' => ['type' => 'text', 'text' => 'Submit'],
    ]);
    if (is_wp_error($form) || (int)$form < 1) {
        throw new RuntimeException('Isolated NEW form creation failed');
    }
    $form = (int)$form;
    $entry_ids = [];
    for ($i = 0; $i < ($lifecycle ? 1 : 154); $i++) {
        $row = ['form_id' => $form, '5' => $i < 77 ? 'group-a' : 'group-b'];
        if ($lifecycle) { $row['5'] = '125'; $row['1'] = $url; }
        else {
            if ($i > 0) { $row['1'] = $url; }
            if ($i === 1) { $row['2'] = wp_json_encode([$url, $url]); }
        }
        $id = GFAPI::add_entry($row);
        if (is_wp_error($id) || (int)$id < 1) { throw new RuntimeException('Isolated NEW fixture creation failed'); }
        $entry_ids[] = (int)$id;
    }
    if (!$lifecycle && str_starts_with($scope, 'ack-')) {
        // Independent expected zero set: one genuinely empty Entry plus one deleted upload.
        gform_update_meta($entry_ids[2], 'bdfgf_deleted_file_urls', [$url], $form);
        gform_update_meta($entry_ids[2], 'bdfgf_files_deleted', 1, $form);
    }
    gfbrc_fixture_bind($fixture_path,$form);
    $report['form'] = $form;
    $report['entries'] = $lifecycle ? 1 : 154;
    $report['files'] = $lifecycle ? 1 : (str_starts_with($scope, 'ack-') ? 154 : 155);
    $report['entry_ids'] = $entry_ids;
    $report['fixture_user'] = get_current_user_id();
} elseif ($action === 'mark_old_inactive') {
    $id = GFAPI::add_entry(['form_id' => $form, '5' => 'historical-inactive']);
    if (is_wp_error($id)) { throw new RuntimeException('Could not create inactive historical Entry'); }
    $ok = GFAPI::update_entry_property((int)$id, 'status', 'spam');
    if (is_wp_error($ok) || $ok === false) { throw new RuntimeException('Could not make old Entry inactive'); }
    file_put_contents($old_key, (string)(int)$id);
    $report['id'] = (int)$id;
} elseif ($action === 'restore_old_with_upload') {
    $old = (int)file_get_contents($old_key);
    $entry = GFAPI::get_entry($old);
    if (!is_array($entry) || (int)$entry['form_id'] !== $form) { throw new RuntimeException('Wrong inactive fixture Entry'); }
    $entry['status'] = 'active';
    $entry['1'] = $url;
    $ok = GFAPI::update_entry($entry);
    if (is_wp_error($ok) || $ok === false) { throw new RuntimeException('Could not restore old Entry/upload'); }
    $report['id'] = $old;
} elseif (in_array($action, ['add_backdated', 'add_zero', 'add_missing'], true)) {
    $row = ['form_id' => $form, '5' => 'group-a'];
    if ($action === 'add_backdated') {
        $row['1'] = $url;
        if ($lifecycle) {
            $manifest = json_decode(file_get_contents($lab.'/manifest.json'), true, 512, JSON_THROW_ON_ERROR);
            $row['1'] = $manifest['scenarios']['shared']['uploads'][0]['url'];
            $row['5'] = '222';
        }
        $row['date_created'] = '2011-02-03 04:05:06';
    } elseif ($action === 'add_missing') {
        $row['1'] = 'http://127.0.0.1:8080/wp-content/uploads/gravity_forms/' . $form . '/not-present/new.jpg';
    }
    $id = GFAPI::add_entry($row);
    if (is_wp_error($id)) { throw new RuntimeException($id->get_error_message()); }
    $report['id'] = (int)$id;
    if ($action === 'add_zero') {
        file_put_contents($zero_key, (string)(int)$id);
    }
    $report['backdated'] = $action === 'add_backdated' && (GFAPI::get_entry((int)$id)['date_created'] ?? '') === $row['date_created'];
} elseif ($action === 'attach_latest_zero') {
    $id = (int)file_get_contents($zero_key);
    $entry = GFAPI::get_entry($id);
    if (!is_array($entry) || (int)$entry['form_id'] !== $form) { throw new RuntimeException('Wrong zero fixture Entry'); }
    $ok = GFAPI::update_entry_field($id, 1, $url);
    if (is_wp_error($ok) || $ok === false) {
        throw new RuntimeException('Could not mutate file-free Entry before confirmation');
    }
    $report['id'] = $id;
} elseif ($action === 'read_lifecycle_snapshot') {
    // Strictly read both synthetic forms' DB state, independently of the
    // installed product's state decoder, including JSON object/list types.
    if (!defined('WP_CLI') || !WP_CLI || getenv('GITHUB_WORKFLOW') !== 'Native WordPress ZIP qualification' ||
        $lab !== '/tmp/brc-lab' || get_bloginfo('name') !== 'Synthetic BRC Lab' ||
        home_url() !== 'http://127.0.0.1:8080') {
        throw new RuntimeException('Disposable lifecycle witness required');
    }
    $fixture_form = GFAPI::get_form($form);
    $title = $lifecycle ? 'GFBRC lifecycle upgrade' : 'GFBRC NEW isolated browser 154';
    if ($scope !== ($lifecycle ? 'upgrade' : 'browser')) { throw new RuntimeException('Wrong lifecycle witness scope'); }
    if (!is_array($fixture_form) || ($fixture_form['title'] ?? null) !== $title) {
        throw new RuntimeException('Wrong lifecycle witness form');
    }
    global $wpdb;
    $coverage = $wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name = %s", 'gfbrc_new_coverage_' . $form));
    $pending = $wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name = %s", 'gfbrc_new_pending_' . $form));
    if (!is_string($coverage) || !is_string($pending)) { throw new RuntimeException('Missing lifecycle history'); }
    require_once __DIR__.'/new-lifecycle-raw-state.php';
    $raw_witness = gfbrc_lifecycle_raw_witness($coverage, $pending);
    $c = json_decode($coverage, false, 512, JSON_THROW_ON_ERROR);
    $p = json_decode($pending, false, 512, JSON_THROW_ON_ERROR);
    if (!is_object($c) || !is_object($p) || !is_string($p->id ?? null) ||
        !preg_match('/^[0-9a-f]{32}$/D', $p->id) || isset($p->id_hash)) {
        throw new RuntimeException('Invalid lifecycle state or operation identity');
    }
    $p->id_hash = hash('sha256', $p->id);
    unset($p->id);
    $table = GFFormsModel::get_entry_table_name();
    if (!preg_match('/^[A-Za-z0-9_]+$/D', $table)) { throw new RuntimeException('Invalid fixture table'); }
    $ids = $wpdb->get_col($wpdb->prepare("SELECT id FROM {$table} WHERE form_id = %d ORDER BY id ASC LIMIT 501", $form));
    if (!is_array($ids) || !$ids || count($ids) > 500 || $wpdb->last_error !== '') {
        throw new RuntimeException('Incomplete lifecycle Entry inventory');
    }
    $entries = [];
    $ids = array_map('intval', $ids);
    foreach ($ids as $id) {
        $entry = GFAPI::get_entry($id);
        if (!is_array($entry) || (int)$entry['form_id'] !== $form || (int)$entry['id'] !== $id) {
            throw new RuntimeException('Wrong lifecycle Entry identity');
        }
        ksort($entry, SORT_STRING);
        $entries[] = $entry;
    }
    $report['snapshot'] = ['form'=>$form, 'coverage'=>$c, 'pending'=>$p,
        'base_matches_coverage'=>($p->base ?? null) === hash('sha256', $coverage),
        'raw_state_contract'=>$raw_witness,
        'entry_ids'=>$ids, 'entry_sha256'=>hash('sha256', wp_json_encode($entries))];
} elseif ($action === 'read_pending') {
    global $wpdb;
    $raw = $wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name = %s", 'gfbrc_new_pending_' . $form));
    $report['state'] = is_string($raw) ? json_decode($raw, true, 512, JSON_THROW_ON_ERROR) : null;
    if ($lifecycle && is_array($report['state'])) {
        $cov = $wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name = %s", 'gfbrc_new_coverage_' . $form));
        $report['base_matches_coverage'] = is_string($cov) && ($report['state']['base'] ?? '') === hash('sha256',$cov);
        $report['state']['id_hash'] = hash('sha256', $report['state']['id']);
        unset($report['state']['id']);
    }
} elseif ($action === 'read_coverage') {
    global $wpdb;
    $raw = $wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name = %s", 'gfbrc_new_coverage_' . $form));
    $report['state'] = is_string($raw) ? json_decode($raw, true, 512, JSON_THROW_ON_ERROR) : null;
} elseif ($lifecycle && $action === 'create_auth') {
    $user = get_user_by('login','bootstrap_admin');
    if (!$user) { throw new RuntimeException('Missing synthetic lab admin'); }
    wp_set_current_user((int)$user->ID);
    $expires = time()+1800;
    $token = WP_Session_Tokens::get_instance((int)$user->ID)->create($expires);
    $logged = wp_generate_auth_cookie((int)$user->ID,$expires,'logged_in',$token);
    $_COOKIE[LOGGED_IN_COOKIE] = $logged;
    $cookie = AUTH_COOKIE.'='.wp_generate_auth_cookie((int)$user->ID,$expires,'auth',$token).'; '.LOGGED_IN_COOKIE.'='.$logged;
    $private = $lab.'/new-lifecycle-private.json';
    $mu = WPMU_PLUGIN_DIR.'/gfbrc-lifecycle-version.php';
    if (file_exists($private) || file_exists($mu) || !wp_mkdir_p(dirname($mu))) {
        throw new RuntimeException('Lifecycle observer already exists or is unavailable');
    }
    if (file_put_contents($private,wp_json_encode([
        'form'=>$form,'cookie'=>$cookie,'nonce'=>wp_create_nonce('gfbrc_new_'.$form),'user'=>(int)$user->ID
    ])) === false || !chmod($private,0600)) {
        if (is_file($private)) { unlink($private); }
        throw new RuntimeException('Private lifecycle auth fixture failed');
    }
    $observer = <<<'PHP'
<?php
$observe = static function () {
    if (get_bloginfo('name') === 'Synthetic BRC Lab' && home_url() === 'http://127.0.0.1:8080' &&
        defined('GFBULKRENAME_VERSION') && class_exists('\GFBulkRename\New_Download')) {
        header('X-GFBRC-Lifecycle-Version: '.GFBULKRENAME_VERSION);
        $class = new ReflectionClass('\GFBulkRename\New_Download');
        header('X-GFBRC-Lifecycle-Source: '.hash_file('sha256',$class->getFileName()));
    }
};
foreach (['prepare','download','ack'] as $action) {
    add_action('wp_ajax_gfbrc_new_'.$action,$observe,0);
}
PHP;
    if (file_put_contents($mu,$observer) === false) {
        if (is_file($mu)) { unlink($mu); }
        unlink($private);
        throw new RuntimeException('Lifecycle runtime observer failed');
    }
    $report['auth_created'] = true;
} elseif ($lifecycle && $action === 'add_fresh') {
    $id = GFAPI::add_entry(['form_id'=>$form,'1'=>$url,'5'=>'333']);
    if (is_wp_error($id) || (int)$id < 1) { throw new RuntimeException('Lifecycle fresh Entry failed'); }
    $report['id'] = (int)$id;
} elseif ($lifecycle && $action === 'cleanup_auth') {
    foreach ([$lab.'/new-lifecycle-private.json',WPMU_PLUGIN_DIR.'/gfbrc-lifecycle-version.php'] as $file) {
        if (is_file($file) && !unlink($file)) { throw new RuntimeException('Lifecycle observer cleanup failed'); }
    }
    $report['auth_cleaned'] = true;
} else {
    throw new RuntimeException('Invalid NEW fixture mutation action');
}
echo 'GFBRC_NEW_MUTATION ' . wp_json_encode($report, JSON_PRESERVE_ZERO_FRACTION) . PHP_EOL;
