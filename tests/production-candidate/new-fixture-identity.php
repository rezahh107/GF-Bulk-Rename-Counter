<?php
/** Names and exclusive bindings for independent disposable NEW fixtures. */
function gfbrc_fixture_identity(string $lab, string $scope, bool $lifecycle): array {
    $fixed = [
        'browser' => ['new-independent-form.json', 'new-preexisting-inactive-id', 'new-latest-zero-id', 'GFBRC NEW isolated browser 154'],
        'upgrade' => ['new-lifecycle-form.json', 'new-lifecycle-inactive-id', 'new-lifecycle-zero-id', 'GFBRC lifecycle upgrade'],
        'ack-en_US' => ['new-ack-en_US-form.json', 'new-ack-en_US-inactive-id', 'new-ack-en_US-zero-id', 'GFBRC NEW ACK en_US'],
        'ack-fa_IR' => ['new-ack-fa_IR-form.json', 'new-ack-fa_IR-inactive-id', 'new-ack-fa_IR-zero-id', 'GFBRC NEW ACK fa_IR'],
        'error-en_US' => ['new-error-en_US-form.json', 'new-error-en_US-inactive-id', 'new-error-en_US-zero-id', 'GFBRC NEW error en_US'],
        'error-fa_IR' => ['new-error-fa_IR-form.json', 'new-error-fa_IR-inactive-id', 'new-error-fa_IR-zero-id', 'GFBRC NEW error fa_IR'],
    ];
    if (!isset($fixed[$scope]) || $lifecycle !== ($scope === 'upgrade')) {
        throw new RuntimeException('Invalid NEW fixture scope');
    }
    [$form,$old,$zero,$title] = $fixed[$scope];
    return [$lab.'/'.$form, $lab.'/'.$old, $lab.'/'.$zero, $title];
}
function gfbrc_fixture_bind(string $path, int $form): void {
    $data = json_encode(['form'=>$form], JSON_THROW_ON_ERROR);
    $handle = @fopen($path, 'x');
    if ($handle === false) { throw new RuntimeException('NEW fixture already bound'); }
    try {
        if (fwrite($handle, $data) !== strlen($data)) {
            throw new RuntimeException('Incomplete NEW fixture binding');
        }
    } finally { fclose($handle); }
}
