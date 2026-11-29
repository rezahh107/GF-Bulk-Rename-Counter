<?php
/** Observe only the disposable CI admin-post request; never change routing or response. */
if (!defined('ABSPATH') || getenv('GITHUB_ACTIONS') !== 'true' || getenv('BRC_LAB_DIR') !== '/tmp/brc-lab') { return; }
$case = $_SERVER['HTTP_X_BRC_HOST_CASE'] ?? '';
$request_id = $_SERVER['HTTP_X_BRC_HOST_REQUEST'] ?? '';
if (!in_array($case, ['preflight', 'browser'], true) || !preg_match('/\A[a-f0-9]{32}\z/D', $request_id) ||
    ($_SERVER['REMOTE_ADDR'] ?? '') !== '127.0.0.1' || ($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' ||
    ($_SERVER['REQUEST_URI'] ?? '') !== '/wp-admin/admin-post.php' || ($_POST['action'] ?? '') !== 'gfbrc_flat_zip_download') { return; }
$record = static function ($origin, $default_handler) use ($case, $request_id) {
    $blob = static function ($file) {
        $bytes = file_get_contents($file);
        return sha1('blob ' . strlen($bytes) . "\0" . $bytes);
    };
    $hook = 'admin_post_gfbrc_flat_zip_download';
    $r = [
        'case' => $case, 'request_id' => $request_id,
        'run' => getenv('GITHUB_RUN_ID'), 'attempt' => getenv('GITHUB_RUN_ATTEMPT'),
        'wordpress' => get_bloginfo('version'), 'php' => PHP_VERSION,
        'action' => 'gfbrc_flat_zip_download', 'request_path' => '/wp-admin/admin-post.php', 'method' => 'POST',
        'anonymous' => !is_user_logged_in(),
        'authenticated_handler' => has_action($hook, ['GFBulkRename\\Flat_Zip_Download', 'download']) !== false,
        'nopriv_handler' => has_action('admin_post_nopriv_gfbrc_flat_zip_download') !== false,
        'host_blob' => $blob(ABSPATH . 'wp-admin/admin-post.php'),
        'die_handler_blob' => $blob(ABSPATH . 'wp-includes/functions.php'),
        'product_blob' => $blob(WP_PLUGIN_DIR . '/gf-bulk-rename-counter/includes/class-flat_zip_download.php'),
        'origin' => $origin, 'default_handler' => $default_handler,
    ];
    file_put_contents('/tmp/brc-lab/host-observer-' . $case . '.json', json_encode($r), LOCK_EX);
};
add_action('admin_init', static function () use ($record) { $record('NOT_OBSERVED', false); }, PHP_INT_MAX);
add_filter('wp_die_handler', static function ($handler) use ($record) {
    $origin = 'OTHER_WP_DIE';
    foreach (debug_backtrace(DEBUG_BACKTRACE_IGNORE_ARGS) as $frame) {
        if (($frame['function'] ?? '') === 'wp_die' && ($frame['file'] ?? '') === ABSPATH . 'wp-admin/admin-post.php' && ($frame['line'] ?? 0) === 47) {
            $origin = 'HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER';
        }
    }
    $record($origin, $handler === '_default_wp_die_handler');
    return $handler;
}, PHP_INT_MAX);
