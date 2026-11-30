<?php
/** Disposable synthetic CI only. Never part of the product archive. */
if (!defined('ABSPATH') || !getenv('BRC_LAB_DIR')) { return; }
// Isolated lab control request only: revalidate the temporarily patched PHP file
// in the HTTP worker (a separate WP-CLI process cannot invalidate its OPcache).
$revalidation = $_SERVER['HTTP_X_BRC_RECENT_ZERO_REVALIDATE'] ?? '';
if ($revalidation === '1' || $revalidation === 'all') {
    $files = $revalidation === '1' ? ['class-recent_download.php'] :
        ['class-all_download.php', 'class-flat_zip_download.php'];
    $invalidated = true;
    foreach ($files as $file) {
        $source = WP_PLUGIN_DIR . '/gf-bulk-rename-counter/includes/' . $file;
        if (!is_file($source)) { throw new RuntimeException('Missing installed test target'); }
        $invalidated = (function_exists('opcache_invalidate') && opcache_invalidate($source, true))
            && $invalidated;
    }
    header('X-GFBRC-Zero-Opcache: ' . ($invalidated ? 'invalidated' : 'not-cached-or-disabled'));
}
$fault = $_SERVER['HTTP_X_BRC_RECENT_FAULT'] ?? '';
if ($fault === 'memory') {
    add_action('wp_ajax_gfbrc_recent_prepare', static function () {
        ini_set('memory_limit', (string)(memory_get_usage(true) + 8 * 1048576));
    }, 1);
}
if ($fault === 'short-selection' || $fault === 'postwrite-source' || $fault === 'meta-read') {
    add_filter('query', static function ($sql) use ($fault) {
        if ($fault === 'short-selection' && preg_match("/ORDER BY id DESC LIMIT 50$/D", $sql)) {
            return substr($sql, 0, -2) . '49';
        }
        if ($fault === 'meta-read' && str_contains($sql, "meta_key='bdfgf_deleted_file_urls'")) {
            return 'SELECT * FROM missing_gfbrc_recent_lab_meta';
        }
        if ($fault === 'postwrite-source' && $sql === 'START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY') {
            static $reads = 0;
            if (++$reads === 2) {
                $fixture = json_decode(file_get_contents(getenv('BRC_LAB_DIR') . '/recent-fixture.json'), true);
                $path = $fixture['race_source']['path'];
                $bytes = file_get_contents($path);
                file_put_contents($path, 'X' . substr($bytes, 1));
            }
        }
        return $sql;
    });
}

// Test-only, source-backed actor contract shared by NC08 observation and fault.
function gfbrc_nc08_actor_facts(int $form_id): array {
    $facts = [
        'actor_authenticated' => is_user_logged_in(),
        'actor_identity_ok' => wp_get_current_user()->user_login === 'bootstrap_admin',
        'actor_session_ok' => wp_get_session_token() !== '',
        'actor_form_capability' => current_user_can('gravityforms_view_entries', $form_id),
        'actor_full_access' => current_user_can('gform_full_access'),
    ];
    $facts['actor_ok'] = $facts['actor_authenticated'] && $facts['actor_identity_ok'] &&
        $facts['actor_session_ok'] && ($facts['actor_form_capability'] || $facts['actor_full_access']);
    return $facts;
}

// NC08: correlate only the two real out-of-range requests and its intentional
// fault. This observer returns the original translation and never selects a locale.
$nc08_phase = $_SERVER['HTTP_X_BRC_NC08_PHASE'] ?? '';
$nc08_request = $_SERVER['HTTP_X_BRC_NC08_REQUEST'] ?? '';
if (getenv('GITHUB_ACTIONS') === 'true' && getenv('GITHUB_REPOSITORY') === 'rezahh107/GF-Bulk-Rename-Counter' &&
    getenv('BRC_LAB_DIR') === '/tmp/brc-lab' && realpath(ABSPATH) === '/tmp/brc-wordpress' &&
    ($_SERVER['REMOTE_ADDR'] ?? '') === '127.0.0.1' && ($_SERVER['REQUEST_URI'] ?? '') === '/wp-admin/admin-ajax.php' &&
    ($_SERVER['REQUEST_METHOD'] ?? '') === 'POST' && ($_POST['action'] ?? '') === 'gfbrc_recent_prepare' &&
    ($_POST['recent_n'] ?? '') === '501' && in_array($nc08_phase, ['earlier','baseline','fault'], true) &&
    preg_match('/\A[a-f0-9]{32}\z/D', $nc08_request)) {
    add_action('wp_ajax_gfbrc_recent_prepare', static function () use ($nc08_phase, $nc08_request) {
        if (home_url() !== 'http://127.0.0.1:8080' || get_bloginfo('name') !== 'Synthetic BRC Lab') { return; }
        $form = $_POST['form_id'] ?? '';
        $keys = array_keys($_POST); sort($keys);
        $canonical = is_string($form) && ctype_digit($form) && (string)(int)$form === $form && (int)$form > 0;
        $form_id = $canonical ? (int)$form : 0;
        $locale_class = static function ($locale) { return in_array($locale, ['en_US','fa_IR'], true) ? $locale : 'OTHER'; };
        $effective = $locale_class(determine_locale());
        $source = file_get_contents(WP_PLUGIN_DIR . '/gf-bulk-rename-counter/includes/class-recent_download.php');
        $request_ok = $canonical && $keys === ['_wpnonce','action','form_id','recent_n'];
        $actor = gfbrc_nc08_actor_facts($form_id);
        $nonce_ok = $canonical && is_string($_POST['_wpnonce'] ?? null) && (bool)wp_verify_nonce(wp_unslash($_POST['_wpnonce']), 'gfbrc_independent_flat_zip_' . $form_id);
        $handler_ok = has_action('wp_ajax_gfbrc_recent_prepare', ['GFBulkRename\\Recent_Download','prepare']) !== false;
        $lab_state_ok = is_file(WPMU_PLUGIN_DIR . '/gfbrc-nc08-control.php') === ($nc08_phase !== 'earlier') &&
            (($_SERVER['HTTP_X_BRC_NC08'] ?? '') === 'synthetic-control') === ($nc08_phase === 'fault') &&
            !is_file('/tmp/brc-lab/nc02/armed');
        $record = [
            'request_id' => $nc08_request, 'phase' => $nc08_phase,
            'run' => getenv('GITHUB_RUN_ID'), 'attempt' => getenv('GITHUB_RUN_ATTEMPT'),
            'form' => $form_id, 'effective_locale' => $effective,
            'site_locale' => $locale_class(get_option('WPLANG') ?: 'en_US'),
            'user_locale' => $locale_class(get_user_locale()), 'runtime_locale' => $locale_class(get_locale()),
            'product_blob' => sha1('blob ' . strlen($source) . "\0" . $source),
            'instrumentation_sha256' => is_file(WPMU_PLUGIN_DIR . '/gfbrc-nc08-control.php') ? hash_file('sha256', WPMU_PLUGIN_DIR . '/gfbrc-nc08-control.php') : null,
            ...$actor,
            'request_ok'=>$request_ok, 'nonce_ok'=>$nonce_ok, 'handler_ok'=>$handler_ok, 'lab_state_ok'=>$lab_state_ok,
            'state_ok'=>$request_ok && $actor['actor_ok'] && $nonce_ok && $handler_ok && $lab_state_ok,
        ];
        header('X-BRC-NC08-Observed: ' . base64_encode(json_encode($record)));
        add_filter('gettext', static function ($translation, $text, $domain) use ($effective, $locale_class) {
            if ($domain === 'gf-bulk-rename-counter' && $text === 'Invalid Recent N request') {
                $class = $locale_class(determine_locale()) !== $effective ? 'LOCALE_CHANGED' :
                    ($translation === 'Invalid Recent N request' ? 'EN' :
                    ($translation === 'درخواست دانلود ورودی‌های اخیر معتبر نیست.' ? 'FA' : 'OTHER'));
                header('X-BRC-NC08-Translation: ' . $class);
            }
            return $translation;
        }, PHP_INT_MAX, 3);
    }, -1001);
}
