/* Separate NC02 driver: real GF Entries preview and real Chromium receipt. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {chromium} = require('playwright-core');
const {classify} = require('./recent-rejection.cjs');

let failureStage = 'START', observedHttpStatus = 0;
const observedPhase = ['bad','healthy','nc08'].includes(process.argv[2]) ? process.argv[2] : 'bad';
(async () => {
  const lab = process.env.BRC_LAB_DIR;
  const base = process.env.BRC_BASE_URL;
  assert.equal(base, 'http://127.0.0.1:8080');
  assert.equal(process.env.GITHUB_ACTIONS, 'true');
  assert.equal(process.env.GITHUB_REPOSITORY, 'rezahh107/GF-Bulk-Rename-Counter');
  assert.match(process.env.BRC_CANDIDATE_HEAD, /^[0-9a-f]{40}$/);
  assert.match(process.env.GITHUB_RUN_ID, /^[1-9][0-9]*$/);
  assert.match(process.env.GITHUB_RUN_ATTEMPT, /^[1-9][0-9]*$/);
  const expected = JSON.parse(fs.readFileSync(path.join(lab, 'nc02-input.json'), 'utf8'));
  const phase = process.argv[2];
  assert.ok(['bad', 'healthy', 'nc08'].includes(phase));
  const count = expected.full_count - (phase === 'bad' ? 1 : 0);
  assert.ok(count > 0);
  const cookies = fs.readFileSync(path.join(lab, 'auth.cookies'), 'utf8').split(/\r?\n/)
    .filter(line => line && !line.startsWith('#')).map(line => {
      const [domain, , cookiePath, , expires, name, value] = line.split(/\s+/);
      return {domain, path: cookiePath, expires: Number(expires), name, value, httpOnly: true};
    });
  failureStage = 'BROWSER_LAUNCH';
  const browser = await chromium.launch({executablePath: process.env.BRC_CHROME, headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage']});
  try {
    const ctx = await browser.newContext({acceptDownloads: true});
    await ctx.addCookies(cookies);
    const page = await ctx.newPage();
    failureStage = 'WORKER_REVALIDATION';
    const revalidate = await page.request.get(base+'/',{headers:{'X-BRC-Recent-Zero-Revalidate':'1'}});
    observedHttpStatus = revalidate.status();
    assert.equal(revalidate.status(),200,'HTTP worker revalidation request');
    assert.ok(['invalidated','not-cached-or-disabled'].includes(revalidate.headers()['x-gfbrc-zero-opcache']), 'Missing HTTP worker revalidation witness');
    failureStage = 'ENTRIES_UI'; observedHttpStatus = 0;
    await page.goto(base + '/wp-admin/admin.php?page=gf_entries&view=entries&id=' + expected.form,
      {waitUntil: 'domcontentloaded'});
    const select = page.locator('#gfbrc-recent-count');
    const download = page.locator('#gfbrc-recent-download');
    await select.waitFor();
    const cfg = await page.locator('#gfbrc-recent-config').evaluate(el => JSON.parse(el.textContent));
    assert.equal(Number(cfg.form), expected.form);
    if (phase === 'nc08') {
      const data = {action:'gfbrc_recent_prepare', form_id:String(expected.form),
        _wpnonce:cfg.nonce, recent_n:'501'};
      const ajax = base + '/wp-admin/admin-ajax.php';
      failureStage = 'NC08_BASELINE';
      const normal = await page.request.post(ajax,{form:data});
      observedHttpStatus = normal.status();
      const baseline = classify('out of range',normal.status(),await normal.text(),normal.headers()['content-type']);
      assert.equal(baseline.ok,true,'NC08 healthy expected rejection required');
      failureStage = 'NC08_FAULT'; observedHttpStatus = 0;
      const fault = await page.request.post(ajax,{form:data,headers:{'X-BRC-NC08':'synthetic-control'}});
      observedHttpStatus = fault.status();
      const result = classify('out of range',fault.status(),await fault.text(),fault.headers()['content-type']);
      assert.equal(fault.status(),500,'NC08 must reach actual injected HTTP 500');
      assert.equal(result.ok,false);
      assert.equal(result.kind,'UNEXPECTED_HTTP_500');
      fs.writeFileSync(path.join(lab,'reports/nc08-result.json'),JSON.stringify({
        control:'NC08',head:process.env.BRC_CANDIDATE_HEAD,run:process.env.GITHUB_RUN_ID,
        attempt:process.env.GITHUB_RUN_ATTEMPT,evidence_class:'ACTUAL_CI_BROWSER_HTTP',
        status:'PASS_EXPECTED_CLASSIFICATION',baseline_status:normal.status(),
        injected_status:fault.status(),kind:result.kind,expected_status:result.expectedStatus})+'\n',{flag:'wx'});
      return;
    }
    failureStage = 'PREVIEW_HTTP'; observedHttpStatus = 0;
    await select.selectOption('50');
    const response = page.waitForResponse(r => r.url() === base + '/wp-admin/admin-ajax.php' &&
      r.request().postData()?.includes('action=gfbrc_recent_prepare'));
    await page.locator('#gfbrc-recent-prepare').click();
    const preview = await response;
    observedHttpStatus = preview.status();
    assert.equal(preview.status(), 200, 'NC02 preview HTTP status');
    failureStage = 'PREVIEW_RESULT';
    const result = await preview.json();
    assert.equal(result.success, true, 'NC02 preview must succeed');
    assert.deepEqual([result.data.requested, result.data.entries, result.data.files], [50, 50, count]);
    failureStage = 'DOWNLOAD'; observedHttpStatus = 0;
    await download.waitFor();
    const [received] = await Promise.all([page.waitForEvent('download'), download.click()]);
    const filename = `gfbrc-recent-50-${expected.form}-50-entries-${count}-files.zip`;
    assert.equal(received.suggestedFilename(), filename);
    const archive = path.join(lab, 'recent-50.zip');
    assert.ok(!fs.existsSync(archive), 'Do not overwrite previous browser subject');
    await received.saveAs(archive);
    assert.equal(await received.failure(), null);
    failureStage = 'RECEIPT';
    const receipt = {evidence_class: 'AUTHENTIC_CHROMIUM', producer: 'playwright-download-event',
      case_id: '50', control: 'NC02', phase, head: process.env.BRC_CANDIDATE_HEAD,
      run_id: process.env.GITHUB_RUN_ID, attempt_id: process.env.GITHUB_RUN_ATTEMPT,
      download_file_name: filename, archive_name: path.basename(archive),
      archive_sha256: createHash('sha256').update(fs.readFileSync(archive)).digest('hex'),
      archive_bytes: fs.statSync(archive).size, preview_http_status: preview.status(),
      preview_entries: result.data.entries, preview_files: result.data.files,
      opcache_revalidation: revalidate.headers()['x-gfbrc-zero-opcache'],
      chromium_version: browser.version(), playwright_version: require('playwright-core/package.json').version};
    fs.writeFileSync(path.join(lab, 'reports', 'recent-download-50.json'), JSON.stringify(receipt) + '\n', {flag:'wx'});
  } finally { await browser.close(); }
})().catch(() => { console.error(`NC02_BROWSER_FAILURE ${observedPhase} ${failureStage} ${observedHttpStatus}`); process.exitCode = 1; });
