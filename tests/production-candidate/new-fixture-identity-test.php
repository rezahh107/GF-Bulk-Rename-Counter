<?php
/** Filesystem-only discriminator, not a Gravity Forms runtime witness. */
require __DIR__.'/new-fixture-identity.php';
$dir = sys_get_temp_dir().'/gfbrc-fixture-'.bin2hex(random_bytes(8));
if (!mkdir($dir, 0700)) { throw new RuntimeException('Test directory failed'); }
function fixture_need($ok, string $why): void {
    if (!$ok) { throw new RuntimeException($why); }
}
function fixture_reject(callable $call): void {
    try { $call(); }
    catch (RuntimeException $e) { return; }
    throw new RuntimeException('Invalid fixture binding accepted');
}
try {
    $scopes = ['browser','ack-en_US','error-en_US','ack-fa_IR','error-fa_IR','upgrade'];
    $seen=[]; $bindings=[];
    foreach ($scopes as $i=>$scope) {
        [$form,$old,$zero,$title] = gfbrc_fixture_identity($dir,$scope,$scope==='upgrade');
        foreach ([$form,$old,$zero,$title] as $key) {
            fixture_need(!isset($seen[$key]),'Shared fixture identity');
            $seen[$key]=true;
        }
        gfbrc_fixture_bind($form,101+$i);
        file_put_contents($old,(string)(201+$i));
        file_put_contents($zero,(string)(301+$i));
        $bindings[$scope]=[$form,$old,$zero,101+$i,201+$i,301+$i];
        fixture_reject(static fn()=>gfbrc_fixture_bind($form,999));
    }
    foreach ($bindings as [$form,$old,$zero,$form_id,$old_id,$zero_id]) {
        fixture_need(json_decode(file_get_contents($form),true,512,JSON_THROW_ON_ERROR)===['form'=>$form_id],'Wrong form after sibling setup');
        fixture_need(file_get_contents($old)===(string)$old_id && file_get_contents($zero)===(string)$zero_id,'Sibling Entry reference changed');
    }
    fixture_reject(static fn()=>gfbrc_fixture_identity($dir,'../browser',false));
    fixture_reject(static fn()=>gfbrc_fixture_identity($dir,'browser',true));
    fixture_reject(static fn()=>gfbrc_fixture_identity($dir,'upgrade',false));
    echo "PASS_NEW_FIXTURE_ISOLATION 6 scopes 18 distinct paths 6 duplicate rejections 3 invalid scope rejections\n";
} finally {
    foreach (glob($dir.'/*') as $file) { unlink($file); }
    rmdir($dir);
}
