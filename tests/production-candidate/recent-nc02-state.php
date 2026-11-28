<?php
/** Read-only snapshot of the NC02 synthetic fixture; never prints entries or credentials. */
if (!defined('ABSPATH') || !class_exists('GFAPI') || getenv('GITHUB_ACTIONS') !== 'true' ||
    getenv('BRC_BASE_URL') !== 'http://127.0.0.1:8080' || get_bloginfo('name') !== 'Synthetic BRC Lab') {
    throw new RuntimeException('NC02 synthetic laboratory guard');
}
require_once __DIR__ . '/recent-evidence.php';
$lab = getenv('BRC_LAB_DIR');
$f = json_decode(file_get_contents($lab . '/recent-fixture.json'), true, 512, JSON_THROW_ON_ERROR);
$root = realpath(wp_upload_dir()['basedir'] . '/gfbrc-recent-fixture');
if ($root !== getenv('BRC_TRUSTED_SOURCE_ROOT')) { throw new RuntimeException('NC02 root mismatch'); }
$now = gfbrc_recent_oracle_build((int)$f['form'], (int)$f['small'], $root,
    wp_upload_dir()['baseurl'] . '/gfbrc-recent-fixture');
if ($now !== $f['oracle']) { throw new RuntimeException('NC02 independent occurrence evidence changed'); }
$records = [];
foreach (['form','small','empty','zero','trashed'] as $key) {
    foreach (['active','spam','trash'] as $status) {
        $ids = GFAPI::get_entry_ids((int)$f[$key], ['status'=>$status],
            ['key'=>'id','direction'=>'DESC','is_numeric'=>true], ['offset'=>0,'page_size'=>520]);
        if (!is_array($ids) || count($ids) >= 520) { throw new RuntimeException('NC02 Entry snapshot failed'); }
        foreach ($ids as $id) {
            $entry = GFAPI::get_entry((int)$id);
            if (!is_array($entry)) { throw new RuntimeException('NC02 Entry read failed'); }
            ksort($entry);
            $records[] = [$key, $status, $entry, gform_get_meta((int)$id,'bdfgf_deleted_file_urls'),
                gform_get_meta((int)$id,'bdfgf_files_deleted')];
        }
    }
}
echo 'NC02_STATE ' . wp_json_encode(['entry_count'=>count($records),
    'entry_sha256'=>hash('sha256', wp_json_encode($records)),
    'oracle_sha256'=>hash('sha256', wp_json_encode($now))]) . PHP_EOL;
