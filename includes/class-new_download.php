<?php
/**
 * Creation-only incremental Entry downloads. The per-form observed-identity
 * baseline is separate from the exact acknowledged eligible Entry coverage.
 * The temporary operation is not a download ledger or durable ZIP storage.
 */
namespace GFBulkRename;

use RuntimeException;
use Throwable;

if (!defined('ABSPATH')) { exit; }

final class New_Download {
    private const STATE_PREFIX = 'gfbrc_new_coverage_';
    private const OP_PREFIX = 'gfbrc_new_pending_';
    private const TTL = 900;
    private const MAX_ENTRIES = 500;
    private const MAX_HISTORY = 50000;
    private const MAX_STATE_BYTES = 1048576;
    private const MAX_ZIP_BYTES = 134217728; // Browser fetch digest/download envelope: 128 MiB.

    public static function register(): void {
        add_action('admin_footer', [__CLASS__, 'footer']);
        foreach (['prepare', 'download', 'ack'] as $task) {
            add_action('wp_ajax_gfbrc_new_' . $task, [__CLASS__, $task]);
        }
    }

    private static function key(int $form): string {
        return self::STATE_PREFIX . $form;
    }

    private static function pending_key(int $form): string {
        return self::OP_PREFIX . $form;
    }


    /** Nonautoloaded single authoritative pending row; old transients expire. */
    private static function seed_pending(int $form): string {
        $idle = wp_json_encode(['v' => 2, 'id' => '', 'status' => 'idle', 'expires' => 0]);
        add_option(self::pending_key($form), $idle, '', false);
        return self::pending_raw($form);
    }

    private static function pending_raw(int $form, bool $lock = false): string {
        global $wpdb;
        $value = $wpdb->get_var($wpdb->prepare(
            "SELECT option_value FROM {$wpdb->options} WHERE option_name = %s" .
            ($lock ? " FOR UPDATE" : ""), self::pending_key($form)
        ));
        if (!is_string($value) || $value === '') {
            throw new RuntimeException(__('Authoritative pending NEW row unavailable', 'gf-bulk-rename-counter'));
        }
        return $value;
    }

    private static function pending_decode(string $raw): array {
        if (strlen($raw) > self::MAX_STATE_BYTES) {
            throw new RuntimeException(__('Pending NEW operation too large', 'gf-bulk-rename-counter'));
        }
        $op = json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
        if (!is_array($op) || ($op['v'] ?? null) !== 2 ||
            !is_string($op['id'] ?? null) ||
            !is_string($op['status'] ?? null) ||
            !is_int($op['expires'] ?? null)) {
            throw new RuntimeException(__('Invalid pending-operation schema', 'gf-bulk-rename-counter'));
        }
        return $op;
    }

    /**
     * The NEW consistent read and ACK both depend on InnoDB semantics in
     * Gravity Forms' live Entry identity and field-metadata storage. Engine
     * admission is capability-based, never a pinned-GF-version whitelist.
     */
    private static function require_transactional_gf_storage(): void {
        global $wpdb;
        if (!class_exists('\GFFormsModel') ||
            !method_exists('\GFFormsModel', 'get_entry_table_name') ||
            !method_exists('\GFFormsModel', 'get_entry_meta_table_name')) {
            throw new RuntimeException(__('Gravity Forms transactional Entry storage unavailable', 'gf-bulk-rename-counter'));
        }
        foreach ([
            \GFFormsModel::get_entry_table_name(),
            \GFFormsModel::get_entry_meta_table_name(),
        ] as $table) {
            if (!is_string($table) || !preg_match('/^[A-Za-z0-9_]+$/', $table)) {
                throw new RuntimeException(__('Unrecognized Gravity Forms Entry storage identifier', 'gf-bulk-rename-counter'));
            }
            $engine = $wpdb->get_var($wpdb->prepare(
                'SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s',
                $table
            ));
            if ($engine !== 'InnoDB') {
                throw new RuntimeException(__('NEW requires transactional Gravity Forms Entry and field storage', 'gf-bulk-rename-counter'));
            }
        }
    }

    private static function begin_operation_transaction(): void {
        global $wpdb;
        self::require_transactional_gf_storage();
        if ($wpdb->query('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ') === false) {
            throw new RuntimeException(__('NEW metadata range-lock isolation unavailable', 'gf-bulk-rename-counter'));
        }
        $engine = $wpdb->get_var($wpdb->prepare(
            'SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s',
            $wpdb->options
        ));
        if ($engine !== 'InnoDB' || $wpdb->query('START TRANSACTION') === false) {
            throw new RuntimeException(__('Atomic pending-operation database unavailable', 'gf-bulk-rename-counter'));
        }
    }

    /**
     * Serialize the exact GFAPI upload mutation path, not merely an unrelated
     * Entry identity row. The pinned GFAPI::update_entry_field writes UPDATE or
     * INSERT into the InnoDB Entry Meta table. Under REPEATABLE READ, an
     * entry_id-indexed locking range read protects BOTH existing rows and the
     * insertion gap for an initially absent upload field.
     *
     * Do not continue without a leading entry_id index: an unindexed locking
     * table scan is neither bounded nor an acceptable concurrency contract.
     */
    private static function lock_entry_metadata(array $ids): void {
        global $wpdb;
        $table = \GFFormsModel::get_entry_meta_table_name();
        if (!is_string($table) || !preg_match('/^[A-Za-z0-9_]+$/', $table)) {
            throw new RuntimeException(__('GF upload metadata table unavailable', 'gf-bulk-rename-counter'));
        }
        $indexes = $wpdb->get_results("SHOW INDEX FROM {$table}", ARRAY_A);
        if (!is_array($indexes)) {
            throw new RuntimeException(__('GF upload metadata index inventory unavailable', 'gf-bulk-rename-counter'));
        }
        $index = null;
        foreach ($indexes as $row) {
            if (($row['Column_name'] ?? null) === 'entry_id' &&
                (int)($row['Seq_in_index'] ?? 0) === 1 &&
                is_string($row['Key_name'] ?? null) &&
                preg_match('/^[A-Za-z0-9_]+$/', $row['Key_name'])) {
                $index = $row['Key_name'];
                break;
            }
        }
        if ($index === null) {
            throw new RuntimeException(__('GF upload metadata requires a leading Entry identity index', 'gf-bulk-rename-counter'));
        }
        $ids = array_values(array_unique($ids));
        sort($ids, SORT_NUMERIC);
        foreach ($ids as $entry_id) {
            if (!is_int($entry_id) || $entry_id < 1) {
                throw new RuntimeException(__('Invalid GF Entry identity for upload lock', 'gf-bulk-rename-counter'));
            }
            $rows = $wpdb->get_results($wpdb->prepare(
                "SELECT id FROM {$table} FORCE INDEX (`{$index}`)
                 WHERE entry_id = %d FOR UPDATE",
                $entry_id
            ), ARRAY_A);
            // WPDB may return an empty array on SQL failure as well as for
            // a legitimate absent-field range. Never mistake an invalid
            // locking statement for a successfully protected empty gap.
            if (!is_array($rows) || $wpdb->last_error !== '') {
                throw new RuntimeException(__('Unable to lock GF upload rows and insertion gap', 'gf-bulk-rename-counter'));
            }
        }
    }

    private static function locked_coverage(int $form): string {
        global $wpdb;
        $value = $wpdb->get_var($wpdb->prepare(
            "SELECT option_value FROM {$wpdb->options} WHERE option_name = %s FOR UPDATE",
            self::key($form)
        ));
        if (!is_string($value) || $value === '') {
            throw new RuntimeException(__('Locked NEW coverage record unavailable', 'gf-bulk-rename-counter'));
        }
        return $value;
    }

    private static function update_pending(int $form, array $op): void {
        global $wpdb;
        $json = wp_json_encode($op);
        if (!is_string($json) || strlen($json) > self::MAX_STATE_BYTES) {
            throw new RuntimeException(__('Pending NEW operation exceeds bounded storage', 'gf-bulk-rename-counter'));
        }
        $changed = $wpdb->query($wpdb->prepare(
            "UPDATE {$wpdb->options} SET option_value = %s WHERE option_name = %s",
            $json, self::pending_key($form)
        ));
        if ($changed !== 1) {
            throw new RuntimeException(__('Pending-operation generation transition did not persist', 'gf-bulk-rename-counter'));
        }
    }

    private static function clear_pending_cache(int $form): void {
        wp_cache_delete(self::pending_key($form), 'options');
        wp_cache_delete('notoptions', 'options');
        wp_cache_delete('alloptions', 'options');
    }

    /** Atomically replace only the generation observed before slow preparation. */
    private static function publish_prepared(int $form, string $coverage,
        string $observed_pending, array $candidate): void {
        global $wpdb;
        self::begin_operation_transaction();
        $committed = false;
        try {
            $current_coverage = self::locked_coverage($form);
            $pending = self::pending_raw($form, true);
            if (!hash_equals($coverage, $current_coverage) ||
                !hash_equals($observed_pending, $pending)) {
                throw new RuntimeException(__('NEW operation or coverage changed; reload and retry', 'gf-bulk-rename-counter'));
            }
            self::update_pending($form, $candidate);
            if ($wpdb->query('COMMIT') === false) {
                throw new RuntimeException(__('Pending-operation COMMIT failed', 'gf-bulk-rename-counter'));
            }
            $committed = true;
        } finally {
            if (!$committed) { $wpdb->query('ROLLBACK'); }
            self::clear_pending_cache($form);
        }
    }

    private static function check(): int {
        if ($_SERVER['REQUEST_METHOD'] !== 'POST' ||
            !\GFCommon::current_user_can_any('gravityforms_view_entries')) {
            throw new RuntimeException(__('Not authorized', 'gf-bulk-rename-counter'));
        }
        $raw = $_POST['form_id'] ?? null;
        if (!is_string($raw) || !ctype_digit($raw) || (string)(int)$raw !== $raw || (int)$raw < 1) {
            throw new RuntimeException(__('Invalid form', 'gf-bulk-rename-counter'));
        }
        $form = (int)$raw;
        $nonce = $_POST['_wpnonce'] ?? null;
        if (!is_string($nonce) || !wp_verify_nonce(sanitize_text_field(wp_unslash($nonce)), 'gfbrc_new_' . $form)) {
            throw new RuntimeException(__('Invalid request nonce', 'gf-bulk-rename-counter'));
        }
        if (!is_array(\GFAPI::get_form($form))) {
            throw new RuntimeException(__('Form unavailable', 'gf-bulk-rename-counter'));
        }
        return $form;
    }

    private static function fail(Throwable $e): void {
        wp_send_json_error(['message' => $e->getMessage()], 422);
    }

    private static function raw(int $form): string {
        global $wpdb;
        $value = $wpdb->get_var($wpdb->prepare(
            "SELECT option_value FROM {$wpdb->options} WHERE option_name = %s", self::key($form)
        ));
        if (!is_string($value) || $value === '') {
            throw new RuntimeException(__('NEW coverage state missing or unreadable', 'gf-bulk-rename-counter'));
        }
        return $value;
    }

    private static function ranges(array $ranges): void {
        $last = 0;
        foreach ($ranges as $range) {
            if (!is_array($range) || count($range) !== 2 ||
                !is_int($range[0]) || !is_int($range[1]) ||
                $range[0] <= $last || $range[1] < $range[0]) {
                throw new RuntimeException(__('Invalid or overlapping coverage ranges', 'gf-bulk-rename-counter'));
            }
            $last = $range[1];
        }
    }

    private static function state(string $raw): array {
        if (strlen($raw) > self::MAX_STATE_BYTES) {
            throw new RuntimeException(__('NEW history exceeds bounded storage', 'gf-bulk-rename-counter'));
        }
        $state = json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
        if (!is_array($state) || ($state['schema'] ?? null) !== 1 ||
            !is_int($state['rev'] ?? null) || $state['rev'] < 0 ||
            !is_array($state['known'] ?? null) || !is_array($state['covered'] ?? null)) {
            throw new RuntimeException(__('Unsupported NEW coverage state', 'gf-bulk-rename-counter'));
        }
        self::ranges($state['known']);
        self::ranges($state['covered']);
        return $state;
    }

    private static function seed(int $form): string {
        global $wpdb;
        $default = wp_json_encode(['schema' => 1, 'rev' => 0, 'known' => [], 'covered' => []]);
        // A failed add_option may simply mean another tab won initialization.
        add_option(self::key($form), $default, '', false);
        $raw = self::raw($form);
        self::state($raw);
        return $raw;
    }

    private static function clear_cache(int $form): void {
        wp_cache_delete(self::key($form), 'options');
        wp_cache_delete('notoptions', 'options');
        wp_cache_delete('alloptions', 'options');
    }

    private static function union(array $ranges, array $ids): array {
        foreach ($ids as $id) {
            if (!is_int($id) || $id < 1) { throw new RuntimeException(__('Invalid Entry identity', 'gf-bulk-rename-counter')); }
            $ranges[] = [$id, $id];
        }
        usort($ranges, static fn($a, $b) => $a[0] <=> $b[0]);
        $result = [];
        foreach ($ranges as $range) {
            $last = count($result) - 1;
            if ($last >= 0 && $range[0] <= $result[$last][1] + 1) {
                $result[$last][1] = max($result[$last][1], $range[1]);
            } else {
                $result[] = $range;
            }
        }
        return $result;
    }

    private static function known(array $ranges, int $id): bool {
        $low = 0; $high = count($ranges) - 1;
        while ($low <= $high) {
            $mid = intdiv($low + $high, 2);
            if ($id < $ranges[$mid][0]) { $high = $mid - 1; }
            elseif ($id > $ranges[$mid][1]) { $low = $mid + 1; }
            else { return true; }
        }
        return false;
    }

    /**
     * One real consistent InnoDB read view for ALL existing IDs (including
     * inactive) and GFAPI's eligible active IDs. A new lower ID committed
     * after this snapshot stays unseen and remains discoverable next time.
     */
    private static function snapshot(int $form, array $state): array {
        global $wpdb;
        if (!class_exists('\GFFormsModel') || !method_exists('\GFFormsModel', 'get_entry_table_name')) {
            throw new RuntimeException(__('Installed GF Entry storage contract unavailable', 'gf-bulk-rename-counter'));
        }
        self::require_transactional_gf_storage();
        $table = \GFFormsModel::get_entry_table_name();
        if (!preg_match('/^[a-zA-Z0-9_]+$/', $table) ||
            $wpdb->query('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ') === false ||
            $wpdb->query('START TRANSACTION WITH CONSISTENT SNAPSHOT') === false) {
            throw new RuntimeException(__('Consistent NEW snapshot unavailable', 'gf-bulk-rename-counter'));
        }
        $committed = false;
        try {
            $rows = $wpdb->get_results($wpdb->prepare(
                "SELECT id, status FROM {$table} WHERE form_id = %d ORDER BY id ASC LIMIT %d",
                $form, self::MAX_HISTORY + 1
            ), ARRAY_A);
            if (!is_array($rows) || count($rows) > self::MAX_HISTORY) {
                throw new RuntimeException(__('Form has too many historical Entries for safe NEW enumeration', 'gf-bulk-rename-counter'));
            }
            $all = []; $sql_active = [];
            foreach ($rows as $row) {
                $id = (int)$row['id'];
                if ($id < 1 || isset($all[$id])) { throw new RuntimeException(__('Invalid stored Entry identity', 'gf-bulk-rename-counter')); }
                $all[$id] = $id;
                if ($row['status'] === 'active') { $sql_active[$id] = $id; }
            }
            $gf_active = []; $total = 0;
            for ($offset = 0; $offset <= self::MAX_HISTORY; $offset += 200) {
                $part = \GFAPI::get_entry_ids($form, ['status' => 'active'],
                    ['key' => 'id', 'direction' => 'ASC', 'is_numeric' => true],
                    ['offset' => $offset, 'page_size' => 200], $total);
                if (!is_array($part)) { throw new RuntimeException(__('GFAPI Entry enumeration unavailable', 'gf-bulk-rename-counter')); }
                foreach ($part as $id) {
                    $id = (int)$id;
                    if ($id < 1 || isset($gf_active[$id])) {
                        throw new RuntimeException(__('Duplicate or invalid GFAPI Entry identity', 'gf-bulk-rename-counter'));
                    }
                    $gf_active[$id] = $id;
                }
                if (count($part) < 200) { break; }
            }
            ksort($gf_active, SORT_NUMERIC);
            if (count($gf_active) !== (int)$total ||
                array_values($gf_active) !== array_values($sql_active)) {
                throw new RuntimeException(__('GFAPI and stored active Entry snapshot differ', 'gf-bulk-rename-counter'));
            }
            // Independent GF Entry/field observation shares this same InnoDB read view.
            // It is not derived from NEW's candidate list or ZIP plan.
            $independent = New_Identity_Crosscheck::observe($form, $rows,
                $state['known'], $state['covered']);
            if ($wpdb->query('COMMIT') === false) { throw new RuntimeException(__('Snapshot commit failed', 'gf-bulk-rename-counter')); }
            $committed = true;
            $new = [];
            foreach ($gf_active as $id) {
                if (!self::known($state['known'], $id)) { $new[] = $id; }
            }
            if (count($new) > self::MAX_ENTRIES) {
                throw new RuntimeException(__('NEW exceeds 500 eligible Entries; no partial coverage will be committed', 'gf-bulk-rename-counter'));
            }
            return [array_values($all), $new, $independent];
        } finally {
            if (!$committed) { $wpdb->query('ROLLBACK'); }
        }
    }

    private static function plan(int $form, array $ids): array {
        if (!$ids) { return []; }
        try {
            return Flat_Zip_Download::plan($form, $ids);
        } catch (No_Eligible_Files_Exception $e) {
            return [];
        }
    }

    /** Preview and final response must agree on every verified occurrence. */
    private static function fingerprint(array $plan): string {
        $items = [];
        foreach ($plan as $item) {
            $items[] = [(int)$item['entry_id'], (string)$item['field_id'],
                (string)$item['url'], (string)$item['name'],
                (int)$item['size'], (string)$item['sha256']];
        }
        return hash('sha256', wp_json_encode($items, JSON_UNESCAPED_SLASHES));
    }

    public static function prepare(): void {
        try {
            $form = self::check();
            $old = self::seed($form);
            $observed_pending = self::seed_pending($form);
            self::pending_decode($observed_pending);
            $state = self::state($old);
            [$all, $new, $independent] = self::snapshot($form, $state);
            // These physical reads are intentionally outside the DB transaction.
            // If sources/status change, the independent verdict is inconclusive.
            try { $source_before = New_Identity_Crosscheck::sample_sources($form, $independent); }
            catch (Throwable $ignored) { $source_before = []; }
            // A planner can read a different live form definition than the
            // independent observer. Do not trust an omission across schema drift.
            $schema_before_plan = New_Identity_Crosscheck::stable_upload_schema($form, $independent);
            $plan = self::plan($form, $new);
            try {
                $source_after = New_Identity_Crosscheck::sample_sources($form, $independent);
                $stable = $schema_before_plan &&
                    New_Identity_Crosscheck::stable_entries($form, $independent);
                $diagnostic = New_Identity_Crosscheck::evaluate($independent, $new, $plan,
                    $source_before, $source_after, $stable);
            } catch (Throwable $ignored) {
                $diagnostic = ['classification' => 'INCONCLUSIVE',
                    'reason' => 'independent_check_unavailable'];
            }
            // Preserve the original empty-result behavior and never create an
            // operation or ACK just to display a diagnostic.
            if (!$new && $state['rev'] > 0) {
                if (!hash_equals($old, self::raw($form))) {
                    $diagnostic = ['classification' => 'INCONCLUSIVE',
                        'reason' => 'coverage_changed_during_check'];
                }
                wp_send_json_success(['op' => null, 'entries' => 0, 'files' => 0,
                    'zero_entries' => 0, 'zero_entry_ids' => [], 'form_id' => $form, 'zero' => true, 'first' => false,
                    'expires' => 0, 'diagnostic' => $diagnostic]);
            }
            $with_files = [];
            foreach ($plan as $item) { $with_files[(int)$item['entry_id']] = true; }
            $zero_ids = array_values(array_filter($new, static fn($id) => !isset($with_files[(int)$id])));
            $zero_entries = count($zero_ids);
            $op = [
                'v' => 2, 'id' => bin2hex(random_bytes(16)),
                'user' => get_current_user_id(), 'form' => $form,
                'expires' => time() + self::TTL, 'base' => hash('sha256', $old),
                'all' => $all, 'ids' => $new,
                'files' => count($plan), 'zero_entries' => $zero_entries,
                'fingerprint' => self::fingerprint($plan),
                'zip_sha' => '', 'zero' => count($plan) === 0,
                'status' => 'prepared',
            ];
            self::publish_prepared($form, $old, $observed_pending, $op);
            wp_send_json_success([
                'op' => $op['id'], 'entries' => count($new),
                'files' => $op['files'], 'zero_entries' => $zero_entries,
                'zero_entry_ids' => $zero_ids, 'form_id' => $form,
                'zero' => $op['zero'],
                'first' => $state['rev'] === 0,
                'expires' => self::TTL,
                'diagnostic' => $diagnostic,
            ]);
        } catch (Throwable $e) { self::fail($e); }
    }


    private static function operation_id(): string {
        $id = $_POST['operation'] ?? null;
        if (!is_string($id) || !preg_match('/^[a-f0-9]{32}$/', $id)) {
            throw new RuntimeException(__('Invalid NEW operation identity', 'gf-bulk-rename-counter'));
        }
        return $id;
    }

    private static function operation(int $form, string $id, bool $lock = false): array {
        $op = self::pending_decode(self::pending_raw($form, $lock));
        if (!hash_equals($op['id'], $id) ||
            ($op['user'] ?? null) !== get_current_user_id() ||
            ($op['form'] ?? null) !== $form ||
            $op['expires'] < time()) {
            throw new RuntimeException(__('NEW operation expired or superseded by a newer generation', 'gf-bulk-rename-counter'));
        }
        return $op;
    }

    /** A superseded download cannot restore its prior ready record. */
    private static function mark_ready(int $form, string $id, string $sha): void {
        global $wpdb;
        self::begin_operation_transaction();
        $committed = false;
        try {
            $op = self::operation($form, $id, true);
            if ($op['zero'] || !in_array($op['status'], ['prepared', 'ready'], true)) {
                throw new RuntimeException(__('NEW download generation is no longer active', 'gf-bulk-rename-counter'));
            }
            // Retrying the exact same verified ZIP may legitimately be a
            // no-op; generation validation is still enforced by FOR UPDATE.
            if ($op['status'] !== 'ready' || !hash_equals((string)$op['zip_sha'], $sha)) {
                $op['zip_sha'] = $sha;
                $op['status'] = 'ready';
                self::update_pending($form, $op);
            }
            if ($wpdb->query('COMMIT') === false) {
                throw new RuntimeException(__('NEW download generation COMMIT failed', 'gf-bulk-rename-counter'));
            }
            $committed = true;
        } finally {
            if (!$committed) { $wpdb->query('ROLLBACK'); }
            self::clear_pending_cache($form);
        }
    }

    /**
     * Stable for retries of one generation; distinct for independently prepared
     * generations. The timestamp is the operation's creation time in UTC.
     * Hashing the 128-bit random operation ID avoids exposing the live token.
     */
    private static function zip_filename(int $form, array $op, int $files): string {
        $created_utc = gmdate('Ymd\THis\Z', $op['expires'] - self::TTL);
        $suffix = substr(hash('sha256', $op['id']), 0, 24);
        return 'gfbrc-new-' . $form . '-' . $created_utc . '-' .
            count($op['ids']) . '-entries-' . $files . '-files-' . $suffix . '.zip';
    }

    public static function download(): void {
        $tmp = null;
        register_shutdown_function(static function () use (&$tmp): void {
            Flat_Zip_Download::release_owned_zip($tmp);
        });
        try {
            $form = self::check();
            $id = self::operation_id();
            $op = self::operation($form, $id);
            if ($op['zero'] || !$op['ids']) {
                throw new RuntimeException(__('This operation has no files; confirm the zero-file review explicitly', 'gf-bulk-rename-counter'));
            }
            if (!in_array($op['status'], ['prepared', 'ready'], true)) {
                throw new RuntimeException(__('Operation no longer available', 'gf-bulk-rename-counter'));
            }
            $plan = self::plan($form, $op['ids']);
            if (count($plan) !== $op['files'] ||
                !hash_equals($op['fingerprint'], self::fingerprint($plan))) {
                throw new RuntimeException(__('Files changed since NEW selection; prepare a fresh operation', 'gf-bulk-rename-counter'));
            }
            $tmp = Flat_Zip_Download::write_verified_zip($plan, $tmp);
            $bytes = filesize($tmp);
            $sha = hash_file('sha256', $tmp);
            if (!is_int($bytes) || $bytes <= 0 || $bytes > self::MAX_ZIP_BYTES ||
                !is_string($sha) || headers_sent()) {
                throw new RuntimeException(__('NEW ZIP size or response cannot be validated', 'gf-bulk-rename-counter'));
            }
            $handle = fopen($tmp, 'rb');
            if (!$handle) { throw new RuntimeException(__('NEW ZIP cannot be opened', 'gf-bulk-rename-counter')); }
            try {
                self::mark_ready($form, $id, $sha);
            } catch (Throwable $e) {
                fclose($handle);
                throw $e;
            }
            Flat_Zip_Download::prepare_output_buffers_for_new();
            if (headers_sent()) { fclose($handle); throw new RuntimeException(__('NEW ZIP headers unavailable', 'gf-bulk-rename-counter')); }
            nocache_headers();
            header('Cache-Control: private, no-store, max-age=0');
            header('Content-Type: application/zip');
            header('Content-Disposition: attachment; filename="' .
                self::zip_filename($form, $op, count($plan)) . '"');
            header('X-GFBRC-Selected-Entries: ' . count($op['ids']));
            header('X-GFBRC-ZIP-Files: ' . count($plan));
            header('X-GFBRC-ZIP-SHA256: ' . $sha);
            header('Content-Length: ' . $bytes);
            try {
                while (!feof($handle) && !connection_aborted()) {
                    $chunk = fread($handle, 65536);
                    if ($chunk === false) { throw new RuntimeException(__('NEW ZIP stream failed', 'gf-bulk-rename-counter')); }
                    echo $chunk;
                }
            } finally { fclose($handle); }
            Flat_Zip_Download::release_owned_zip($tmp);
            exit;
        } catch (Throwable $e) {
            Flat_Zip_Download::release_owned_zip($tmp);
            if (headers_sent()) {
                error_log('GFBRC NEW response interrupted: ' . $e->getMessage());
                exit;
            }
            self::fail($e);
        }
    }

    public static function ack(): void {
        try {
            $form = self::check();
            $id = self::operation_id();
            $op = self::operation($form, $id);
            if ($op['status'] === 'acknowledged') {
                wp_send_json_success(['result' => 'duplicate', 'covered' => count($op['ids'])]);
            }
            if ($op['status'] !== ($op['zero'] ? 'prepared' : 'ready')) {
                throw new RuntimeException(__('Download has not completed in the browser', 'gf-bulk-rename-counter'));
            }
            $confirmed = $_POST['confirmed'] ?? null;
            if ($confirmed !== 'yes') {
                throw new RuntimeException(__('Explicit operator confirmation required', 'gf-bulk-rename-counter'));
            }
            if (!$op['zero']) {
                $sha = $_POST['sha256'] ?? null;
                if (!is_string($sha) || !hash_equals($op['zip_sha'], $sha)) {
                    throw new RuntimeException(__('Downloaded ZIP identity differs from verified operation', 'gf-bulk-rename-counter'));
                }
            } elseif (($_POST['zero_reviewed'] ?? '') !== 'yes') {
                throw new RuntimeException(__('File-free Entries require a separate explicit review', 'gf-bulk-rename-counter'));
            }
            // Revalidate genuine source bytes and status before the short
            // DB transaction; database generation authority is enforced again
            // under FOR UPDATE when coverage is actually committed.
            foreach ($op['ids'] as $entry_id) {
                $entry = \GFAPI::get_entry($entry_id);
                if (!is_array($entry) || ($entry['status'] ?? '') !== 'active') {
                    throw new RuntimeException(__('Selected Entry status changed; retry NEW', 'gf-bulk-rename-counter'));
                }
            }
            $now_plan = self::plan($form, $op['ids']);
            if (count($now_plan) !== $op['files'] ||
                !hash_equals($op['fingerprint'], self::fingerprint($now_plan))) {
                throw new RuntimeException(__('Entry uploads changed before acknowledgment; retry NEW', 'gf-bulk-rename-counter'));
            }
            $result = self::commit_ack($form, $id, $op);
            wp_send_json_success(['result' => $result, 'covered' => count($op['ids'])]);
        } catch (Throwable $e) { self::fail($e); }
    }

    /**
     * The exact active generation AND durable coverage are validated/committed
     * within one InnoDB transaction, locked in coverage → pending order.
     */
    private static function commit_ack(int $form, string $id, array $validated): string {
        global $wpdb;
        self::begin_operation_transaction();
        $committed = false;
        try {
            $old = self::locked_coverage($form);
            $op = self::operation($form, $id, true);
            if ($op['status'] === 'acknowledged') {
                if ($wpdb->query('COMMIT') === false) {
                    throw new RuntimeException(__('Duplicate acknowledgment COMMIT failed', 'gf-bulk-rename-counter'));
                }
                $committed = true;
                return 'duplicate';
            }
            if ($op['status'] !== ($op['zero'] ? 'prepared' : 'ready') ||
                !hash_equals(wp_json_encode($validated), wp_json_encode($op))) {
                throw new RuntimeException(__('NEW operation changed before atomic confirmation', 'gf-bulk-rename-counter'));
            }
            if (!hash_equals($op['base'], hash('sha256', $old))) {
                throw new RuntimeException(__('NEW coverage changed in another tab; prepare again', 'gf-bulk-rename-counter'));
            }
            // Recheck genuine GF Entry status and upload bytes after the
            // database locks are held. GFAPI's UPDATE and absent-field INSERT
            // now wait on the same Entry Meta index ranges until COMMIT.
            self::lock_entry_metadata($op['ids']);
            // GFAPI::update_entry_property() updates the Entry identity row,
            // not Entry Meta. Lock those real rows before the final status
            // check; hold the locks through coverage/pending COMMIT or ROLLBACK.
            $entry_table = \GFFormsModel::get_entry_table_name();
            if (!is_string($entry_table) || !preg_match('/^[A-Za-z0-9_]+$/', $entry_table)) {
                throw new RuntimeException(__('GF Entry identity storage unavailable', 'gf-bulk-rename-counter'));
            }
            $entry_ids = $op['ids'];
            sort($entry_ids, SORT_NUMERIC);
            foreach ($entry_ids as $entry_id) {
                $locked_id = $wpdb->get_var($wpdb->prepare(
                    "SELECT id FROM {$entry_table} WHERE id = %d FOR UPDATE",
                    $entry_id
                ));
                if ((int)$locked_id !== $entry_id || $wpdb->last_error !== '') {
                    throw new RuntimeException(__('Unable to lock selected GF Entry status', 'gf-bulk-rename-counter'));
                }
            }
            foreach ($op['ids'] as $entry_id) {
                $entry = \GFAPI::get_entry($entry_id);
                if (!is_array($entry) || ($entry['status'] ?? '') !== 'active') {
                    throw new RuntimeException(__('Selected Entry status changed before atomic acknowledgment', 'gf-bulk-rename-counter'));
                }
            }
            $locked_plan = self::plan($form, $op['ids']);
            if (count($locked_plan) !== $op['files'] ||
                !hash_equals($op['fingerprint'], self::fingerprint($locked_plan))) {
                throw new RuntimeException(__('Entry uploads changed before atomic acknowledgment', 'gf-bulk-rename-counter'));
            }
            $state = self::state($old);
            $next = [
                'schema' => 1, 'rev' => $state['rev'] + 1,
                'known' => self::union($state['known'], $op['all']),
                'covered' => self::union($state['covered'], $op['ids']),
            ];
            $json = wp_json_encode($next);
            if (!is_string($json) || strlen($json) > self::MAX_STATE_BYTES) {
                throw new RuntimeException(__('Exact NEW coverage exceeded safe storage budget', 'gf-bulk-rename-counter'));
            }
            $affected = $wpdb->query($wpdb->prepare(
                "UPDATE {$wpdb->options} SET option_value = %s
                 WHERE option_name = %s AND BINARY option_value = BINARY %s",
                $json, self::key($form), $old
            ));
            if ($affected !== 1) {
                throw new RuntimeException(__('Concurrent NEW coverage confirmation rejected', 'gf-bulk-rename-counter'));
            }
            $op['status'] = 'acknowledged';
            self::update_pending($form, $op);
            if ($wpdb->query('COMMIT') === false) {
                throw new RuntimeException(__('Atomic NEW acknowledgment COMMIT failed', 'gf-bulk-rename-counter'));
            }
            $committed = true;
            return 'acknowledged';
        } finally {
            if (!$committed) { $wpdb->query('ROLLBACK'); }
            self::clear_cache($form);
            self::clear_pending_cache($form);
        }
    }

    public static function footer(): void {
        if (!Admin_Experience::is_entry_list() ||
            !\GFCommon::current_user_can_any('gravityforms_view_entries')) { return; }
        $form = isset($_GET['id']) && is_scalar($_GET['id']) ? absint($_GET['id']) : 0;
        if (!$form || !is_array(\GFAPI::get_form($form))) { return; }
        $config = wp_json_encode([
            'form' => $form, 'nonce' => wp_create_nonce('gfbrc_new_' . $form),
            'text' => [
                'title' => __('NEW — newly created Entries', 'gf-bulk-rename-counter'),
                'check' => __('Check NEW', 'gf-bulk-rename-counter'),
                'intro' => __('NEW tracks newly created Entries using its own receipt history, not your last download. Other download methods do not change NEW history, even when they contain the same files. The first batch may include existing Entries.', 'gf-bulk-rename-counter'),
                'creation_only' => __('Edits or uploads to previously observed Entries do not make those Entries new.', 'gf-bulk-rename-counter'),
                'initial_empty' => __('No eligible Entries in this initial batch. No ZIP exists. Explicit confirmation records the initial observed baseline.', 'gf-bulk-rename-counter'),
                'initial_empty_review' => __('I reviewed this empty initial batch and understand that confirmation records the initial baseline.', 'gf-bulk-rename-counter'),
                'limit' => __('NEW cannot be narrowed with filters. If more than 500 Entries are eligible, ALL or Recent N may obtain files but cannot advance or unblock NEW.', 'gf-bulk-rename-counter'),
                'zero_title' => __('Entries in this batch with no eligible file in the download plan (%d)', 'gf-bulk-rename-counter'),
                'zero_gap' => __('The prepared Entry identities could not be verified. Check NEW again before review.', 'gf-bulk-rename-counter'),
                'zero_hint' => __('This list describes the download plan, not independent proof of absent uploads. Open Entries to inspect them; if anything changes, check NEW again.', 'gf-bulk-rename-counter'),
                'entry_link' => __('Open Entry %d (new tab)', 'gf-bulk-rename-counter'),
                'zero_only_review' => __('I explicitly reviewed the listed Entries with no eligible file in the plan.', 'gf-bulk-rename-counter'),
                'mixed_review' => __('I saved and checked the ZIP and explicitly reviewed the listed Entries with no eligible file in the plan.', 'gf-bulk-rename-counter'),
                'diag_healthy' => __('No mismatch was observed in this bounded check; this is not proof of complete receipt.', 'gf-bulk-rename-counter'),
                'diag_excluded' => __('The observed exclusions agree with the current NEW contract; they are not reported as missing files.', 'gf-bulk-rename-counter'),
                'diag_confirmed' => __('A discrepancy was confirmed in this check. Review the affected Entries before confirming receipt.', 'gf-bulk-rename-counter'),
                'diag_uncertain' => __('Completeness could not be established. Any listed discrepancies are provisional, not confirmed.', 'gf-bulk-rename-counter'),
                'diag_risk' => __('Confirming receipt can exclude these Entries from later NEW downloads even if the discrepancy remains. Inspect and check again when appropriate; do not assume a matched ZIP resolves the discrepancy.', 'gf-bulk-rename-counter'),
                'diag_no_details' => __('No validated individual discrepancy details are available.', 'gf-bulk-rename-counter'),
                'diag_truncated' => __('Only the first %1$d of %2$d reported details are shown.', 'gf-bulk-rename-counter'),
                'diag_occurrence' => __('Occurrence position is counted from 1; identical repeated references may not identify a unique missing file.', 'gf-bulk-rename-counter'),
                'download' => __('Download verified ZIP', 'gf-bulk-rename-counter'),
                'ack' => __('Confirm receipt and advance NEW', 'gf-bulk-rename-counter'),
                'review' => __('I saved and checked the ZIP (or reviewed the zero-file Entries)', 'gf-bulk-rename-counter'),
                'guide' => __('NEW includes newly created active Entries not yet acknowledged. Checking does not advance coverage. After downloading, verify your local copy before confirming receipt; confirmation is a separate irreversible coverage action.', 'gf-bulk-rename-counter'),
                'invalid' => __('NEW request did not return a valid response', 'gf-bulk-rename-counter'),
                'rejected' => __('NEW request rejected', 'gf-bulk-rename-counter'),
                'failure' => __('NEW failed: %s — coverage is unchanged unless receipt confirmation already succeeded.', 'gf-bulk-rename-counter'),
                'checking' => __('Checking exact Entries and files…', 'gf-bulk-rename-counter'),
                'diag_summary' => __('Independent NEW check: %1$s — Form %2$d / eligible Entries %3$d / file occurrences %4$s / expected excluded Entries %5$d.', 'gf-bulk-rename-counter'),
                'diag_ids' => __('Highest Entry ID in this Form: %1$s; highest cumulatively ACK-covered Entry ID: %2$s (ID difference is not a NEW count).', 'gf-bulk-rename-counter'),
                'diag_unknown' => __('Independent identity/file check INCONCLUSIVE; no complete receipt claim can be made.', 'gf-bulk-rename-counter'),
                'diag_discrepancies' => __('Observed omissions: %d; details (up to 10): ', 'gf-bulk-rename-counter'),
                'diag_entry' => __('Entry %1$d: eligible Entry missing from NEW selection', 'gf-bulk-rename-counter'),
                'diag_file' => __('Entry %1$d, field %2$s, occurrence %3$d: eligible file occurrence missing from NEW plan', 'gf-bulk-rename-counter'),
                'diag_possible' => __('Possible omissions, not confirmed: %d; details (up to 10): ', 'gf-bulk-rename-counter'),
                'diag_possible_entry' => __('Entry %1$d: possibly missing from NEW selection', 'gf-bulk-rename-counter'),
                'diag_possible_file' => __('Entry %1$d, field %2$s, occurrence %3$d: possibly missing from NEW plan', 'gf-bulk-rename-counter'),
                'diag_notice' => __('Read-only, time-bounded diagnostic; not proof of saved ZIP or receipt. ACK remains a separate explicit decision.', 'gf-bulk-rename-counter'),
                'summary' => __('%1$d Entries / %2$d eligible files / %3$d Entries without an eligible file in the plan. ', 'gf-bulk-rename-counter'),
                'first' => __('Initial batch; no automatic coverage update. ', 'gf-bulk-rename-counter'),
                'nozip' => __('No ZIP exists for this batch; explicitly review the Entries without eligible files in the plan.', 'gf-bulk-rename-counter'),
                'empty' => __('0 newly created eligible Entries / 0 files. Nothing to acknowledge.', 'gf-bulk-rename-counter'),
                'receiving' => __('Receiving and verifying the ZIP in this browser…', 'gf-bulk-rename-counter'),
                'sha' => __('Downloaded ZIP SHA-256 mismatch', 'gf-bulk-rename-counter'),
                'zip_ok' => __('ZIP received and SHA-256 matched in this browser. Check your locally saved ZIP%1$s, then explicitly confirm receipt.', 'gf-bulk-rename-counter'),
                'zero_review' => __(' and review %d Entries without eligible files in the plan', 'gf-bulk-rename-counter'),
                'ack_needed' => __('Check your saved ZIP or explicitly review the zero-file Entries first.', 'gf-bulk-rename-counter'),
                'ack_recorded' => __('NEW: Receipt/review confirmation recorded in NEW coverage (Entry count: %d). Check NEW again for later Entries.', 'gf-bulk-rename-counter'),
                'ack_duplicate' => __('NEW: Receipt/review for this batch was already confirmed (Entry count: %d). NEW coverage was not advanced again.', 'gf-bulk-rename-counter'),
                'unexpected' => __('NEW request could not be completed or verified. Check NEW again before proceeding.', 'gf-bulk-rename-counter'),
                'ack_uncertain' => __('NEW acknowledgment status could not be determined. The server may have recorded it. Reload Entries and check NEW before confirming again; do not assume coverage is unchanged.', 'gf-bulk-rename-counter'),
            ],
        ]);
        echo '<script id="gfbrc-new-config" type="application/json">' .
            wp_json_encode(json_decode($config, true), JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT) . '</script>';
        ?>
<style id="gfbrc-new-visibility">
#gfbrc-new-panel [hidden] { display: none !important; }
/* Layout is shared with ALL and the Entries guide in gfbrc-guide-style. */
</style>
<script id="gfbrc-new-workflow">
(function () {
  'use strict';
  var source = document.getElementById('gfbrc-new-config');
  var workspace = document.getElementById('gfbrc-entries-workspace');
  if (!source || !workspace) return;
  var cfg = JSON.parse(source.textContent);
  // Use the actual native Entry List admin path. WP's admin_url can contain
  // mismatched site-directory rewriting in the pinned CI installation.
  cfg.url = new URL('admin-ajax.php', window.location.href).href;
  var panel = document.createElement('section');
  panel.id = 'gfbrc-new-panel';
  // The shared plugin-scoped stylesheet owns card dimensions and spacing.
  panel.setAttribute('aria-labelledby', 'gfbrc-new-title');
  panel.innerHTML = '<div class="gfbrc-panel-header"><h2 id="gfbrc-new-title"></h2>' +
    '<button type="button" class="button" id="gfbrc-new-prepare"></button></div>' +
    '<p class="gfbrc-panel-intro" id="gfbrc-new-intro"></p>' +
    '<p class="description" id="gfbrc-new-limit"></p>' +
    '<p class="description" id="gfbrc-new-guide"></p>' +
    '<p class="gfbrc-panel-result" id="gfbrc-new-result" role="status" aria-live="polite"></p>' +
    '<div class="description" id="gfbrc-new-diagnostic" role="status" aria-live="polite"></div>' +
    '<details id="gfbrc-zero-review" hidden><summary></summary><p class="description"></p><ul></ul></details>' +
    '<div class="gfbrc-panel-actions"><button type="button" class="button button-primary" id="gfbrc-new-download" hidden></button>' +
    '<label id="gfbrc-new-review-wrap" hidden><input type="checkbox" id="gfbrc-new-review"> ' +
    '<span id="gfbrc-new-review-text"></span></label>' +
    '<button type="button" class="button" id="gfbrc-new-ack" hidden></button></div>';
  panel.querySelector('#gfbrc-new-title').textContent = cfg.text.title;
  panel.querySelector('#gfbrc-new-prepare').textContent = cfg.text.check;
  panel.querySelector('#gfbrc-new-intro').textContent = cfg.text.intro+' '+cfg.text.creation_only;
  panel.querySelector('#gfbrc-new-limit').textContent = cfg.text.limit;
  // The complete Owner-approved irreversible receipt warning stays visible.
  panel.querySelector('#gfbrc-new-guide').textContent = cfg.text.guide;
  panel.querySelector('#gfbrc-new-download').textContent = cfg.text.download;
  panel.querySelector('#gfbrc-new-review-text').textContent = cfg.text.review;
  panel.querySelector('#gfbrc-new-ack').textContent = cfg.text.ack;
  function tr(key) {
    var args = Array.prototype.slice.call(arguments, 1), next = 0;
    return cfg.text[key].replace(/%(?:(\d+)\$)?[ds]/g, function (_, index) {
      return String(args[index ? Number(index) - 1 : next++]);
    });
  }
  // The real GF Entry List JavaScript positions the native table on top
  // of content that protrudes beyond its fixed-height bulk-action toolbar.
  // Keep NEW in normal document flow AFTER the complete toolbar so neither
  // native row links nor the toolbar overlap download/receipt controls.
  panel.hidden = true;
  workspace.appendChild(panel);
  var prepare = panel.querySelector('#gfbrc-new-prepare'),
      download = panel.querySelector('#gfbrc-new-download'),
      ack = panel.querySelector('#gfbrc-new-ack'),
      message = panel.querySelector('#gfbrc-new-result'),
      diagnostic = panel.querySelector('#gfbrc-new-diagnostic'),
      reviewWrap = panel.querySelector('#gfbrc-new-review-wrap'),
      review = panel.querySelector('#gfbrc-new-review'),
      zeroReview = panel.querySelector('#gfbrc-zero-review');
  var operation = null, checksum = '', zero = false, downloaded = false, busy = false;
  var reloadRequired = false;
  var zeroEntries = 0, entryCount = 0;
  function status(s) { message.textContent = s; }
  function entryLink(id) {
    // IDs come from the current authorized prepare response. Native GF owns
    // Entry Detail routing and authorization; this link grants no access.
    var link = document.createElement('a');
    var url = new URL('admin.php', window.location.href);
    url.search = new URLSearchParams({page:'gf_entries',view:'entry',id:String(cfg.form),lid:String(id)}).toString();
    link.href=url.href; link.target='_blank'; link.rel='noopener noreferrer';
    link.textContent=tr('entry_link', id);
    return link;
  }
  function paragraph(parent,text) {
    var p=document.createElement('p');p.textContent=text;parent.appendChild(p);return p;
  }
  function countValue(value) {return Number.isSafeInteger(value) && value>=0;}
  function positiveId(value) {return Number.isSafeInteger(value) && value>0;}
  function renderDiagnostic(data) {
    diagnostic.replaceChildren(); delete diagnostic.dataset.risk;
    var valid = data && ['NO_OBSERVED_MISMATCH','CONFIRMED_MISMATCH','EXPECTED_EXCLUSION','INCONCLUSIVE'].includes(data.classification) &&
      countValue(data.eligible_entries) && countValue(data.excluded_entries) &&
      (data.eligible_files===null || countValue(data.eligible_files));
    var classification = valid ? data.classification : 'INCONCLUSIVE';
    var uncertain = classification==='INCONCLUSIVE';
    var risk = uncertain || classification==='CONFIRMED_MISMATCH';
    diagnostic.dataset.risk=String(risk);
    var meaning=paragraph(diagnostic, cfg.text[{
      NO_OBSERVED_MISMATCH:'diag_healthy',EXPECTED_EXCLUSION:'diag_excluded',
      CONFIRMED_MISMATCH:'diag_confirmed',INCONCLUSIVE:'diag_uncertain'
    }[classification]]);
    meaning.id='gfbrc-new-diagnostic-meaning';
    if (risk) meaning.textContent+=' '+cfg.text.diag_risk;
    if (valid) {
      paragraph(diagnostic,tr('diag_summary',classification,cfg.form,data.eligible_entries,
        data.eligible_files===null?'?':data.eligible_files,data.excluded_entries));
      if ((data.current_highest===null||positiveId(data.current_highest)) &&
          (data.previous_covered_highest===null||positiveId(data.previous_covered_highest))) {
        var technical=document.createElement('details'), summary=document.createElement('summary');
        summary.textContent='Entry ID / ACK';
        technical.appendChild(summary);
        paragraph(technical,tr('diag_ids',data.current_highest===null?'—':data.current_highest,
          data.previous_covered_highest===null?'—':data.previous_covered_highest));
        diagnostic.appendChild(technical);
      }
    }
    if (uncertain) paragraph(diagnostic,cfg.text.diag_unknown);
    if (risk) {
      var details=valid&&Array.isArray(data.discrepancies)?data.discrepancies.slice(0,10):[];
      var count=valid?data.mismatch_count:null;
      var checked=details.length>0&&countValue(count)&&count>=details.length&&details.length===Math.min(count,10)&&
        details.every(function(d){
          if(!d||!positiveId(d.entry_id))return false;
          if(d.reason==='eligible_entry_missing_from_NEW_selection')return true;
          return d.reason==='eligible_file_occurrence_missing_from_NEW_plan' &&
            typeof d.field_id==='string' && /^[1-9][0-9]*$/.test(d.field_id) &&
            countValue(d.slot) && d.slot<Number.MAX_SAFE_INTEGER;
        });
      if(checked){
        paragraph(diagnostic,tr(uncertain?'diag_possible':'diag_discrepancies',count));
        var list=document.createElement('ul');
        details.forEach(function(d){
          var item=document.createElement('li');
          var file=d.reason==='eligible_file_occurrence_missing_from_NEW_plan';
          item.textContent=file?tr(uncertain?'diag_possible_file':'diag_file',d.entry_id,d.field_id,d.slot+1):
            tr(uncertain?'diag_possible_entry':'diag_entry',d.entry_id);
          item.append(document.createTextNode(' — '),entryLink(d.entry_id));
          list.appendChild(item);
        });
        diagnostic.appendChild(list);
        if(details.some(d=>d.reason==='eligible_file_occurrence_missing_from_NEW_plan'))paragraph(diagnostic,cfg.text.diag_occurrence);
        if(count>details.length)paragraph(diagnostic,tr('diag_truncated',details.length,count));
      }else paragraph(diagnostic,cfg.text.diag_no_details);
    }
    paragraph(diagnostic,cfg.text.diag_notice);
  }
  function clearZeroReview(){
    zeroReview.hidden=true;zeroReview.open=false;zeroReview.querySelector('ul').replaceChildren();
    panel.querySelector('#gfbrc-new-review-text').textContent=cfg.text.review;
  }
  function renderZeroReview(ids){
    clearZeroReview();
    if(!ids.length)return;
    zeroReview.querySelector('summary').textContent=tr('zero_title',ids.length);
    zeroReview.querySelector('p').textContent=cfg.text.zero_hint;
    ids.forEach(function(id){
      var li=document.createElement('li');li.appendChild(entryLink(id));zeroReview.querySelector('ul').appendChild(li);
    });
    zeroReview.hidden=false;
    panel.querySelector('#gfbrc-new-review-text').textContent=zero?cfg.text.zero_only_review:cfg.text.mixed_review;
  }
  function validPrepare(data){
    return data&&data.form_id===cfg.form&&countValue(data.entries)&&data.entries<=500&&countValue(data.files)&&
      countValue(data.zero_entries)&&data.zero_entries<=data.entries&&typeof data.zero==='boolean'&&
      data.zero===(data.files===0)&&typeof data.first==='boolean'&&
      data.files>=data.entries-data.zero_entries&&
      (data.zero?data.zero_entries===data.entries:data.zero_entries<data.entries)&&
      (data.op===null?(data.first===false&&data.entries===0&&data.files===0):
        typeof data.op==='string'&&/^[a-f0-9]{32}$/.test(data.op)&&(data.first||data.entries>0))&&
      Array.isArray(data.zero_entry_ids)&&data.zero_entry_ids.length===data.zero_entries&&
      data.zero_entry_ids.every(positiveId)&&new Set(data.zero_entry_ids).size===data.zero_entries;
  }
  // Only explicit application failures may supply operator-facing detail.
  function applicationError(text) {
    var error = new Error(text);
    error.gfbMessage = text;
    return error;
  }
  function retireActions() {
    operation = null; checksum = ''; zero = false; zeroEntries = 0; entryCount = 0; downloaded = false;
    download.hidden = true; ack.hidden = true; reviewWrap.hidden = true; review.checked = false;
  }
  function reset() {
    retireActions();
    diagnostic.replaceChildren();delete diagnostic.dataset.risk;
    clearZeroReview();
  }
  async function api(action, extra, binary) {
    var body = new URLSearchParams(Object.assign({
      action:'gfbrc_new_'+action, form_id:String(cfg.form), _wpnonce:cfg.nonce
    }, extra || {}));
    var response = await fetch(cfg.url, {method:'POST', credentials:'same-origin', body:body,
      headers:{'Cache-Control':'no-store'}});
    if (binary && response.ok && (response.headers.get('content-type') || '').includes('application/zip')) {
      return {response:response, bytes:await response.arrayBuffer()};
    }
    var payload;
    try { payload = await response.json(); }
    catch (_) { throw action === 'ack' ? Error(cfg.text.invalid) : applicationError(cfg.text.invalid); }
    if (!payload || typeof payload !== 'object') {
      throw action === 'ack' ? Error(cfg.text.invalid) : applicationError(cfg.text.invalid);
    }
    if (!response.ok || payload.success === false) {
      // An arbitrary HTTP error or malformed failure is not a confirmed ACK rejection.
      if (action === 'ack' && !(response.status === 422 && payload.success === false &&
          payload.data && typeof payload.data.message === 'string' && payload.data.message)) {
        throw Error(cfg.text.invalid);
      }
      var reason = payload.data && typeof payload.data.message === 'string'
        ? payload.data.message : cfg.text.rejected;
      throw applicationError(reason);
    }
    if (payload.success !== true || !payload.data || typeof payload.data !== 'object') {
      throw action === 'ack' ? Error(cfg.text.invalid) : applicationError(cfg.text.invalid);
    }
    return payload.data;
  }
  async function guarded(fn, ackRequest) {
    if (busy || reloadRequired) return;
    busy = true; prepare.disabled = true; download.disabled = true; ack.disabled = true;
    try { await fn(); } catch (e) {
      var rejected = e && typeof e.gfbMessage === 'string';
      if (ackRequest) {
        // Never offer a second confirmation for the previous operation after an
        // unsuccessful ACK. An unknown response may follow a durable commit.
        // Preserve the diagnostic and warning until a fresh validated state.
        retireActions();
        reloadRequired = !rejected;
      }
      status(rejected ? tr('failure', e.gfbMessage) :
        (ackRequest ? cfg.text.ack_uncertain : cfg.text.unexpected));
      if (ackRequest) { message.tabIndex = -1; message.focus(); }
    }
    finally {busy = false; prepare.disabled = reloadRequired; download.disabled = false; ack.disabled = false;}
  }
  prepare.addEventListener('click', function () {
    guarded(async function () {
      reset(); status(cfg.text.checking);
      var data = await api('prepare');
      if (!validPrepare(data)) { renderDiagnostic(null); throw applicationError(cfg.text.zero_gap); }
      renderDiagnostic(data.diagnostic);
      operation = data.op; zero = data.zero; zeroEntries = data.zero_entries; entryCount = data.entries;
      renderZeroReview(data.zero_entry_ids);
      status(tr('summary', data.entries, data.files, data.zero_entries)+
        (data.first?cfg.text.first:'')+(zero?cfg.text.nozip:''));
      if (!data.op) {
        status(cfg.text.empty);
      } else if (!zero) download.hidden = false;
      else {
        if (data.first && entryCount===0) {
          status(cfg.text.initial_empty);
          panel.querySelector('#gfbrc-new-review-text').textContent=cfg.text.initial_empty_review;
        }
        downloaded = true; reviewWrap.hidden = false; ack.hidden = false;
      }
    });
  });
  download.addEventListener('click', function () {
    guarded(async function () {
      if (!operation || zero) return;
      status(cfg.text.receiving);
      var delivered = await api('download', {operation:operation}, true);
      var expected = delivered.response.headers.get('X-GFBRC-ZIP-SHA256');
      var digest = await crypto.subtle.digest('SHA-256', delivered.bytes);
      var actual = Array.from(new Uint8Array(digest)).map(x=>x.toString(16).padStart(2,'0')).join('');
      if (!expected || expected !== actual) throw applicationError(cfg.text.sha);
      checksum = actual;
      var name = (delivered.response.headers.get('content-disposition') || '')
        .match(/filename="([^"]+\.zip)"/i);
      var blob = new Blob([delivered.bytes], {type:'application/zip'});
      var url = URL.createObjectURL(blob);
      var anchor = document.createElement('a'); anchor.href = url;
      anchor.download = name ? name[1] : 'gfbrc-new.zip';
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
      downloaded = true; reviewWrap.hidden = false; ack.hidden = false;
      status(tr('zip_ok', zeroEntries>0 ? tr('zero_review', zeroEntries) : ''));
    });
  });
  ack.addEventListener('click', function () {
    guarded(async function () {
      if (!operation || !downloaded || !review.checked) {
        status(cfg.text.ack_needed); return;
      }
      var result = await api('ack', {
        operation:operation, confirmed:'yes', zero_reviewed:zero?'yes':'no', sha256:checksum
      });
      // Server result identifiers are protocol values, never operator copy.
      if (!result || !Number.isSafeInteger(result.covered) || result.covered !== entryCount ||
          (result.result !== 'acknowledged' && result.result !== 'duplicate')) {
        throw Error(cfg.text.invalid);
      }
      status(tr(result.result === 'acknowledged' ? 'ack_recorded' : 'ack_duplicate',
        result.covered));
      reset();
    }, true);
  });
})();
</script>
        <?php
    }
}
