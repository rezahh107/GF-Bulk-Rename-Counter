"""Synchronize only admitted plugin scripts in the disposable HTTP worker."""
import http.client
import json
import re
import tempfile
from pathlib import Path


PHP_PROBE = r'''<?php
if (PHP_SAPI !== 'cli-server' || getenv('GITHUB_ACTIONS') !== 'true' ||
    getenv('GITHUB_REPOSITORY') !== 'rezahh107/GF-Bulk-Rename-Counter' ||
    getenv('GITHUB_WORKFLOW') !== 'Native WordPress ZIP qualification' ||
    getenv('BRC_LAB_DIR') !== '/tmp/brc-lab' || realpath(__DIR__) !== '/tmp/brc-wordpress' ||
    ($_SERVER['REMOTE_ADDR'] ?? '') !== '127.0.0.1' || ($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') {
    http_response_code(403); exit;
}
$id = PHP_VERSION.'|'.realpath(PHP_BINARY).'|'.hash_file('sha256', PHP_BINARY);
if ($id !== getenv('BRC_PHP_ID') || !function_exists('opcache_get_status') ||
    !function_exists('opcache_is_script_cached') || !function_exists('opcache_invalidate')) {
    http_response_code(500); exit;
}
$status = opcache_get_status(false);
$active = is_array($status) && ($status['opcache_enabled'] ?? false) === true;
if (!$active && ini_get('opcache.enable') !== '0') { http_response_code(500); exit; }
$files = __ADMITTED_PHP_FILES__;
$cached = 0;
$invalidated = 0;
foreach ($files as $relative) {
    $path = __DIR__.'/wp-content/plugins/'.$relative;
    if (!is_file($path) || realpath($path) !== $path) { http_response_code(500); exit; }
    if ($active && opcache_is_script_cached($path)) {
        ++$cached;
        if (!opcache_invalidate($path, true)) { http_response_code(500); exit; }
        ++$invalidated;
    }
}
header('Content-Type: application/json');
echo json_encode(['cache_active'=>$active,'files'=>count($files),'cached'=>$cached,'invalidated'=>$invalidated]);
'''


def synchronize_http_cache(wp_path, php_files):
    if wp_path != Path('/tmp/brc-wordpress') or not php_files or len(set(php_files)) != len(php_files):
        raise AssertionError('invalid lifecycle cache synchronization scope')
    if not all(re.fullmatch(r'gf-bulk-rename-counter/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.php', p) for p in php_files):
        raise AssertionError('invalid lifecycle cache synchronization member')
    if not {'gf-bulk-rename-counter/gf-bulk-rename-counter.php',
            'gf-bulk-rename-counter/includes/class-new_download.php'}.issubset(php_files):
        raise AssertionError('missing lifecycle cache synchronization subject')
    script = PHP_PROBE.replace('__ADMITTED_PHP_FILES__', json.dumps(sorted(php_files)))
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=wp_path,
                                     prefix='brc-lifecycle-cache-', suffix='.php') as probe:
        probe.write(script)
        probe.flush()
        connection = http.client.HTTPConnection('127.0.0.1', 8080, timeout=15)
        try:
            connection.request('GET', '/'+Path(probe.name).name, headers={'Connection':'close'})
            response = connection.getresponse()
            if response.status != 200:
                raise AssertionError('lifecycle HTTP cache synchronization rejected')
            body = response.read(4097)
            if len(body) > 4096:
                raise AssertionError('invalid lifecycle cache synchronization receipt')
            receipt = json.loads(body)
        finally:
            connection.close()
    if (not isinstance(receipt, dict) or set(receipt) != {'cache_active','files','cached','invalidated'} or
            type(receipt['cache_active']) is not bool or
            any(type(receipt[k]) is not int for k in ('files','cached','invalidated')) or
            receipt['files'] != len(php_files) or not 0 <= receipt['cached'] <= receipt['files'] or
            receipt['invalidated'] != receipt['cached'] or (not receipt['cache_active'] and receipt['cached'])):
        raise AssertionError('invalid lifecycle cache synchronization receipt')
    return receipt


def runtime_field(value, runtime, index, known_runtimes):
    """Never emit arbitrary response header values."""
    if value is None:
        return 'MISSING'
    if value == runtime[index]:
        return 'MATCH'
    labels = [label for label, identity in known_runtimes.items() if value == identity[index]]
    return labels[0] if len(labels) == 1 else ('KNOWN_MULTIPLE' if labels else 'OTHER')
