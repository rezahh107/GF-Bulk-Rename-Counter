<?php
/** Independent read-only DB witness for the disposable NEW interruption fixture. */
if (!defined('WP_CLI') || !WP_CLI ||
    getenv('GITHUB_WORKFLOW') !== 'Native WordPress ZIP qualification' ||
    getenv('BRC_LAB_DIR') !== '/tmp/brc-lab' ||
    get_bloginfo('name') !== 'Synthetic BRC Lab' || home_url() !== 'http://127.0.0.1:8080' ||
    !class_exists('GFAPI')) {
    throw new RuntimeException('Disposable authentic lab required');
}
$cfg = json_decode(file_get_contents(getenv('BRC_LAB_DIR').'/interrupt-input.json'), true, 512, JSON_THROW_ON_ERROR);
$form = (int)$cfg['form'];
$native = GFAPI::get_form($form);
if ($form < 1 || !is_array($native) || ($native['title'] ?? null) !== 'Synthetic interruption') {
    throw new RuntimeException('Wrong fixture form');
}
global $wpdb;
$read = static function (string $key) use ($wpdb) {
    $raw = $wpdb->get_var($wpdb->prepare("SELECT option_value FROM {$wpdb->options} WHERE option_name = %s", $key));
    if ($wpdb->last_error !== '') { throw new RuntimeException('Independent state read failed'); }
    return $raw === null ? null : json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
};
$coverage = $read('gfbrc_new_coverage_'.$form);
$pending = $read('gfbrc_new_pending_'.$form);
if ($pending !== null) {
    if (!is_array($pending) || !is_string($pending['id'] ?? null)) {
        throw new RuntimeException('Invalid pending fixture');
    }
    // Never print the usable operation token.
    $pending['id_hash'] = hash('sha256', $pending['id']);
    unset($pending['id']);
}
$entry = GFAPI::get_entry((int)$cfg['entry']);
if (!is_array($entry) || (int)($entry['form_id'] ?? 0) !== $form) {
    throw new RuntimeException('Independent Entry witness unavailable');
}
echo 'GFBRC_INTERRUPT_STATE '.wp_json_encode(['coverage'=>$coverage,'pending'=>$pending,
    'entry_sha256'=>hash('sha256',wp_json_encode($entry))]).PHP_EOL;
