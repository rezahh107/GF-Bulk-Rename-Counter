<?php
/** Isolated producer-path tests. GFAPI is stubbed: this is NOT genuine GF qualification. */
define('ABSPATH', __DIR__);
class GFAPI {
    public static array $forms = [];
    public static array $entries = [];
    public static ?array $forced_ids = null;
    public static function get_form(int $form_id): array { return self::$forms[$form_id] ?? []; }
    public static function get_entry_ids(int $form_id, array $criteria, array $sort, array $page): array {
        if ($criteria !== ['status' => 'active'] || $sort['key'] !== 'id' || $sort['direction'] !== 'DESC' ||
            $page['offset'] !== 0 || $page['page_size'] !== 510) {
            throw new RuntimeException('Producer used a different GF selection contract');
        }
        if (self::$forced_ids !== null) { return self::$forced_ids; }
        $ids = array_keys(array_filter(self::$entries, static fn($e) =>
            $e['form_id'] === $form_id && $e['status'] === 'active'));
        rsort($ids, SORT_NUMERIC);
        return $ids;
    }
    public static function get_entry(int $entry_id): array { return self::$entries[$entry_id] ?? []; }
}
function is_wp_error($v): bool { return false; }
function maybe_unserialize($v) { return $v; }
$deletions = [];
function gform_get_meta(int $entry_id, string $key) {
    global $deletions;
    return $deletions[$entry_id][$key] ?? false;
}
require_once __DIR__ . '/recent-evidence.php';

function need(bool $ok, string $reason): void {
    if (!$ok) { throw new RuntimeException($reason); }
}
$dir = sys_get_temp_dir() . '/gfbrc-producer-' . bin2hex(random_bytes(6));
if (!mkdir($dir, 0700)) { throw new RuntimeException('Cannot create isolated fixture'); }
try {
    $baseurl = 'https://example.invalid/wp-content/uploads/gfbrc-recent-fixture';
    file_put_contents("$dir/primary.txt", "Original controlled primary\n");
    file_put_contents("$dir/extra.txt", "Original controlled repeated source\n");
    $url = "$baseurl/primary.txt";
    $extra = "$baseurl/extra.txt";
    foreach ([10, 11] as $form) {
        GFAPI::$forms[$form] = ['id' => $form, 'fields' => [
            (object)['type' => 'fileupload', 'id' => 1],
            (object)['type' => 'fileupload', 'id' => 2],
        ]];
    }
    GFAPI::$entries = [
        30 => ['id' => 30, 'form_id' => 10, 'status' => 'active', '1' => $url,
               '2' => json_encode([$extra, $extra]), '3' => 'recent-30'],
        20 => ['id' => 20, 'form_id' => 10, 'status' => 'active', '1' => '', '2' => ''],
        10 => ['id' => 10, 'form_id' => 10, 'status' => 'active', '1' => $url],
        5 => ['id' => 5, 'form_id' => 11, 'status' => 'active', '1' => $extra],
    ];
    $deletions[10] = ['bdfgf_deleted_file_urls' => [$url], 'bdfgf_files_deleted' => 1];
    $rows = gfbrc_recent_oracle_entries(10, true, $dir, $baseurl);
    need(array_column($rows, 'id') === [30, 20, 10], 'Wrong highest-active-ID ordering');
    need(array_map(static fn($r) => count($r['occurrences']), $rows) === [3, 0, 0],
        'Producer dropped multiplicity, file-free Entry, or deleted-file policy');
    need(array_column($rows[0]['occurrences'], 'slot') === [0, 0, 1],
        'Producer collapsed identical GF multi-file slots');
    need($rows[0]['occurrences'][1]['source_path'] === $rows[0]['occurrences'][2]['source_path'],
        'Control did not actually exercise same-source multiplicity');
    need($rows[0]['occurrences'][1]['sha256'] === $rows[0]['occurrences'][2]['sha256'],
        'Control did not actually exercise same-byte multiplicity');
    need($rows[0]['occurrences'][1]['form_id'] === 10 && $rows[0]['occurrences'][1]['entry_id'] === 30,
        'Producer lost form/Entry identity');
    $encoded = json_encode($rows, JSON_THROW_ON_ERROR);
    $decoded = json_decode($encoded, true, 512, JSON_THROW_ON_ERROR);
    need(count($decoded[0]['occurrences']) === 3 &&
        $decoded[0]['occurrences'][1]['slot'] === 0 &&
        $decoded[0]['occurrences'][2]['slot'] === 1,
        'Serialization collapsed same-source occurrences');
    $bad = GFAPI::$entries[30];
    GFAPI::$entries[30]['form_id'] = 11;
    GFAPI::$forced_ids = [30, 20, 10];
    $rejected = false;
    try { gfbrc_recent_oracle_entries(10, true, $dir, $baseurl); }
    catch (RuntimeException $e) { $rejected = str_contains($e->getMessage(), 'inconsistent'); }
    need($rejected, 'Form identity corruption did not fail closed');
    GFAPI::$entries[30] = $bad;
    GFAPI::$forced_ids = null;
    // A symlink to arbitrary data must never be read as a controlled GF source.
    $outside = "$dir-outside.txt";
    file_put_contents($outside, 'forbidden');
    try {
        symlink($outside, "$dir/link.txt");
        GFAPI::$entries[30]['1'] = "$baseurl/link.txt";
        $rejected = false;
        try { gfbrc_recent_oracle_entries(10, true, $dir, $baseurl); }
        catch (RuntimeException $e) { $rejected = str_contains($e->getMessage(), 'not inside synthetic fixture'); }
        need($rejected, 'Fixture source symlink escape did not fail closed');
    } finally { @unlink($outside); @unlink("$dir/link.txt"); }
    echo "PASS_ISOLATED_PHP_ORACLE_PRODUCER same_url_slots=2 form_identity=verified deleted=1 empty=1 serialization=verified\n";
} finally {
    foreach (glob("$dir/*") as $file) { @unlink($file); }
    @rmdir($dir);
}
