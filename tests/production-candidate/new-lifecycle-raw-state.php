<?php
/** Test-only raw-state gate, before the lifecycle DB witness projects JSON. */
const GFBRC_LIFECYCLE_MAX_RAW_BYTES = 1048576;

function gfbrc_lifecycle_require_raw(string $raw): void {
    if (strlen($raw) > GFBRC_LIFECYCLE_MAX_RAW_BYTES) {
        throw new RuntimeException('Lifecycle raw state exceeds consumer storage bound');
    }
}

/** No DB writes: compare the independent limit with the actual loaded decoder.
 * A valid raw record and its whitespace-padded boundary preserve semantics.
 * The consumer must accept the boundary and reject the same record at +1 byte.
 */
function gfbrc_lifecycle_raw_witness(string $coverage, string $pending): array {
    // Deliberately independent of production's constant and JSON projection.
    gfbrc_lifecycle_require_raw($coverage);
    gfbrc_lifecycle_require_raw($pending);
    $out = ['coverage_bytes'=>strlen($coverage), 'pending_bytes'=>strlen($pending),
        'limit_bytes'=>GFBRC_LIFECYCLE_MAX_RAW_BYTES, 'consumer'=>'NOT_APPLICABLE'];
    $class = '\GFBulkRename\New_Download';
    $version = defined('GFBULKRENAME_VERSION') ? GFBULKRENAME_VERSION : null;
    if (!class_exists($class, false)) {
        if (in_array($version, ['2.3.2','2.4.0'], true)) {
            throw new RuntimeException('Expected NEW state consumer unavailable');
        }
        // Deactivated / historical pre-NEW rollback: retain independent gate.
        return $out;
    }
    $consumer = new ReflectionClass($class);
    if ($consumer->getConstant('MAX_STATE_BYTES') !== GFBRC_LIFECYCLE_MAX_RAW_BYTES) {
        throw new RuntimeException('NEW consumer storage contract changed');
    }
    foreach (['state'=>$coverage, 'pending_decode'=>$pending] as $method=>$raw) {
        $decode = $consumer->getMethod($method);
        $original = $decode->invoke(null, $raw);
        if (strlen($raw) < GFBRC_LIFECYCLE_MAX_RAW_BYTES) {
            $below = str_pad($raw, GFBRC_LIFECYCLE_MAX_RAW_BYTES - 1, ' ');
            gfbrc_lifecycle_require_raw($below);
            if ($decode->invoke(null, $below) !== $original) {
                throw new RuntimeException('Consumer below-bound changed state semantics');
            }
        }
        $boundary = str_pad($raw, GFBRC_LIFECYCLE_MAX_RAW_BYTES, ' ');
        gfbrc_lifecycle_require_raw($boundary);
        if ($decode->invoke(null, $boundary) !== $original) {
            throw new RuntimeException('Consumer boundary changed state semantics');
        }
        $oversize = $boundary.' ';
        $gate_rejected = false;
        try { gfbrc_lifecycle_require_raw($oversize); }
        catch (RuntimeException $e) { $gate_rejected = true; }
        $consumer_rejected = false;
        try { $decode->invoke(null, $oversize); }
        catch (RuntimeException $e) { $consumer_rejected = true; }
        if (!$gate_rejected || !$consumer_rejected) {
            throw new RuntimeException('Oversized lifecycle state accepted');
        }
    }
    $out['consumer'] = 'PASS';
    $out['boundary_control'] = 'EXACT_ACCEPT_PLUS_ONE_REJECT';
    $out['version'] = $version;
    $out['source_sha256'] = hash_file('sha256', $consumer->getFileName());
    return $out;
}
