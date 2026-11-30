<?php
/** Genuine-GF test-only source reader; never imports a production Plan or ZIP member list. */
if (!defined('ABSPATH') || !class_exists('GFAPI')) {
    throw new RuntimeException('Recent Oracle requires genuine installed Gravity Forms');
}

/** Store a separate record for every GF field/file slot, even for identical URLs. */
function gfbrc_recent_oracle_entries(int $form_id, bool $named, string $fixture_dir, string $fixture_url): array {
    $form = GFAPI::get_form($form_id);
    if (!is_array($form) || (int)($form['id'] ?? 0) !== $form_id) {
        throw new RuntimeException('Independent Oracle cannot read genuine form');
    }
    $fields = [];
    foreach ($form['fields'] as $field) {
        if (($field->type ?? '') === 'fileupload') { $fields[] = (int)$field->id; }
    }
    if ($fields !== [1, 2]) { throw new RuntimeException('Independent Oracle fixture field layout changed'); }
    $ids = GFAPI::get_entry_ids($form_id, ['status' => 'active'],
        ['key' => 'id', 'direction' => 'DESC', 'is_numeric' => true],
        ['offset' => 0, 'page_size' => 510]);
    if (!is_array($ids) || is_wp_error($ids)) {
        throw new RuntimeException('Independent Oracle cannot read active GF Entry window');
    }
    $rows = [];
    $last_id = PHP_INT_MAX;
    $root = realpath($fixture_dir);
    if ($root === false) { throw new RuntimeException('Independent Oracle synthetic source root missing'); }
    foreach ($ids as $id) {
        $entry = GFAPI::get_entry((int)$id);
        if (!is_array($entry) || (int)($entry['id'] ?? 0) !== (int)$id ||
            (int)($entry['form_id'] ?? 0) !== $form_id || ($entry['status'] ?? '') !== 'active' ||
            (int)$id >= $last_id) {
            throw new RuntimeException('Independent Oracle received inconsistent active GF Entry');
        }
        $last_id = (int)$id;
        // Read native Bulk Download deletion metadata directly, not a plugin Plan.
        $deleted = maybe_unserialize(gform_get_meta((int)$id, 'bdfgf_deleted_file_urls'));
        $deleted_flag = gform_get_meta((int)$id, 'bdfgf_files_deleted');
        if (!in_array($deleted_flag, ['', 0, '0', 1, '1', false, true, null], true)) {
            throw new RuntimeException('Invalid synthetic deleted-file flag');
        }
        if ($deleted === '' || $deleted === false || $deleted === null) { $deleted = []; }
        if (!is_array($deleted) || array_values($deleted) !== $deleted ||
            count($deleted) !== count(array_unique($deleted))) {
            throw new RuntimeException('Invalid independent deleted-file evidence');
        }
        $occurrences = [];
        $seen_urls = [];
        foreach ($fields as $field_id) {
            $value = $entry[(string)$field_id] ?? '';
            if (!is_string($value)) { throw new RuntimeException('Invalid original GF file field'); }
            if ($value === '') { continue; }
            $decoded = json_decode($value, true);
            if (json_last_error() !== JSON_ERROR_NONE) { $decoded = [$value]; }
            if (!is_array($decoded) || array_values($decoded) !== $decoded) {
                throw new RuntimeException('Invalid GF multiple-file slot evidence');
            }
            foreach ($decoded as $slot => $url) {
                if (!is_string($url) || !str_starts_with($url, $fixture_url . '/')) {
                    throw new RuntimeException('GF source escaped controlled synthetic fixture URL');
                }
                $seen_urls[$url] = true;
                if (in_array($url, $deleted, true)) { continue; }
                $basename = substr($url, strlen($fixture_url) + 1);
                if (!preg_match('/\A[a-zA-Z0-9_-]+\.txt\z/D', $basename)) {
                    throw new RuntimeException('Unexpected synthetic source filename');
                }
                $source = realpath($root . DIRECTORY_SEPARATOR . $basename);
                if ($source === false || dirname($source) !== $root || !is_file($source)) {
                    throw new RuntimeException('Original GF source is not inside synthetic fixture');
                }
                $bytes = file_get_contents($source);
                if (!is_string($bytes)) { throw new RuntimeException('Original GF source bytes unreadable'); }
                $candidate = $basename;
                if ($named) {
                    $label = $entry['3'] ?? null;
                    if (!is_string($label) || !preg_match('/\Arecent-[0-9]+\z/D', $label)) {
                        throw new RuntimeException('Independent synthetic name field invalid');
                    }
                    $candidate = $label . '.txt';
                }
                // Append, never key by URL, source, expected member name or digest.
                $occurrences[] = [
                    'form_id' => $form_id, 'entry_id' => (int)$id, 'field_id' => $field_id,
                    'slot' => (int)$slot, 'url' => $url, 'source_path' => $source,
                    'size' => strlen($bytes), 'sha256' => hash('sha256', $bytes),
                    'candidate' => $candidate,
                ];
            }
        }
        foreach ($deleted as $deleted_url) {
            if (!isset($seen_urls[$deleted_url])) {
                throw new RuntimeException('Deleted synthetic URL not found in original Entry');
            }
        }
        $rows[] = ['form_id' => $form_id, 'id' => (int)$id, 'occurrences' => $occurrences];
    }
    return $rows;
}

function gfbrc_recent_oracle_build(int $main_form, int $small_form, string $fixture_dir, string $fixture_url): array {
    $head = getenv('BRC_CANDIDATE_HEAD');
    if (!is_string($head) || preg_match('/\A[0-9a-f]{40}\z/D', $head) !== 1) {
        throw new RuntimeException('Exact installed candidate Head not provided to independent Oracle');
    }
    $rules = get_option('gf_bulk_rename_per_form_rules', []);
    if (($rules[$main_form]['method'] ?? null) !== 'single' ||
        (int)($rules[$main_form]['field_id'] ?? 0) !== 3 || isset($rules[$small_form])) {
        throw new RuntimeException('Bounded synthetic naming rules differ from approved case');
    }
    $main = gfbrc_recent_oracle_entries($main_form, true, $fixture_dir, $fixture_url);
    $small = gfbrc_recent_oracle_entries($small_form, false, $fixture_dir, $fixture_url);
    if (count($main) !== 501 || count($small) !== 6) {
        throw new RuntimeException('Genuine GF fixture population is incomplete');
    }
    return [
        'schema' => 2, 'evidence_class' => 'AUTHENTIC_GF', 'repo' => 'rezahh107/GF-Bulk-Rename-Counter',
        'baseline' => 'dd4e91abb3388a96fb5fc5d0bbe63d2d80cafc1f',
        'main_form_id' => $main_form, 'small_form_id' => $small_form,
        'source_root' => (string)realpath($fixture_dir),
        'head' => $head, 'case_id' => 'recent-501-gf-original-before-mutation',
        'run_id' => (string)(getenv('GITHUB_RUN_ID') ?: 'local'),
        'attempt_id' => (string)(getenv('GITHUB_RUN_ATTEMPT') ?: 'local'),
        'lab_id' => 'native-wordpress-gf-browser-recent-501',
        'wordpress_version' => (string)get_bloginfo('version'),
        'php_version' => PHP_VERSION,
        'bulk_version' => defined('BDFGF_VERSION') ? BDFGF_VERSION : 'not-recorded',
        'dependency_identity_report' => 'reports/package-identities.txt',
        'main' => $main, 'small' => $small,
    ];
}
