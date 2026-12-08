<?php
/** Isolated real filesystem regression for the production request-owned cleanup. */
declare(strict_types=1);
define('ABSPATH', '/');
require $argv[1] ?? dirname(__DIR__, 2) . '/includes/class-flat_zip_download.php';
use GFBulkRename\Flat_Zip_Download as Flat;

function need(bool $ok, string $reason): void {
    if (!$ok) { throw new RuntimeException($reason); }
}
function exists_now(string $path): bool {
    clearstatcache(true, $path);
    return file_exists($path);
}
function fixture(): string {
    $root = sys_get_temp_dir() . '/gfbrc-owned-' . bin2hex(random_bytes(12));
    need(mkdir($root, 0700), 'fixture directory');
    return $root;
}
function remove_fixture(string $root): void {
    chmod($root, 0700);
    foreach (['owned.zip', 'unrelated.txt'] as $name) {
        if (exists_now($root . '/' . $name)) { unlink($root . '/' . $name); }
    }
    rmdir($root);
}

$root = fixture();
$path = $root . '/owned.zip';
$other = $root . '/unrelated.txt';
try {
    need(file_put_contents($other, 'independent') === 11, 'unrelated fixture');
    need(file_put_contents($path, 'owned') === 5, 'owned fixture');
    $owned = $path;
    Flat::release_owned_zip($owned);
    need($owned === null && !exists_now($path), 'normal cleanup');
    Flat::release_owned_zip($owned);
    need($owned === null, 'idempotent cleanup');
    echo "PASS_OWNED_ZIP_NORMAL_AND_IDEMPOTENT\n";

    $owned = $path; // verified absent; parent can be enumerated.
    Flat::release_owned_zip($owned);
    need($owned === null && !exists_now($path), 'already absent cleanup');
    echo "PASS_OWNED_ZIP_ALREADY_ABSENT\n";

    foreach ([0500, 0000] as $mode) {
        need(file_put_contents($path, 'owned') === 5, 'owned retry fixture');
        $owned = $path;
        need(chmod($root, $mode), 'deny directory write/search');
        try {
            // Independent syscall witness: the environment must really deny unlink.
            need(!@unlink($path), 'test prerequisite: unprivileged filesystem denial required');
            Flat::release_owned_zip($owned);
            need($owned === $path, 'failed unlink lost request ownership');
        } finally { chmod($root, 0700); }
        need(exists_now($path), 'failed unlink did not preserve the owned file');
        Flat::release_owned_zip($owned);
        need($owned === null && !exists_now($path), 'retry did not remove owned file');
        need(file_get_contents($other) === 'independent', 'unrelated file changed');
        echo 'PASS_OWNED_ZIP_REAL_FAILURE_AND_RETRY_' . decoct($mode) . "\n";
    }
} finally { remove_fixture($root); }

// The request's existing shutdown closure has the same by-reference lifetime.
$root = fixture();
$path = $root . '/owned.zip';
$other = $root . '/unrelated.txt';
need(file_put_contents($path, 'owned') === 5 && file_put_contents($other, 'independent') === 11, 'shutdown fixture');
$owned = $path;
register_shutdown_function(static function () use (&$owned): void {
    Flat::release_owned_zip($owned);
});
register_shutdown_function(static function () use (&$owned, $path, $other, $root): void {
    try {
        need($owned === null && !exists_now($path), 'shutdown retry did not remove owned file');
        need(file_get_contents($other) === 'independent', 'shutdown changed unrelated file');
        echo "PASS_OWNED_ZIP_SHUTDOWN_RETRY\n";
    } finally { remove_fixture($root); }
});
need(chmod($root, 0500), 'shutdown denial fixture');
try {
    need(!@unlink($path), 'test prerequisite: unprivileged filesystem denial required');
    Flat::release_owned_zip($owned);
    need($owned === $path, 'shutdown ownership lost before retry');
} finally { chmod($root, 0700); }
need(exists_now($path), 'shutdown witness must begin with surviving owned file');
