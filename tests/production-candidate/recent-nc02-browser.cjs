/* Separate NC02 driver: real GF Entries preview and real Chromium receipt. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {chromium} = require('playwright-core');
const {nc08Observe, nc08Verdict} = require('./recent-rejection.cjs');
const {execFileSync} = require('node:child_process');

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
      // Read the earlier observation from the same exact native Run, not an old artifact.
      failureStage = 'NC08_BASELINE'; observedHttpStatus = 0;
      const git=(...args)=>execFileSync('git',args,{encoding:'utf8'}).trim();
      const id={repo:process.env.GITHUB_REPOSITORY,pr:56,head:git('rev-parse','HEAD'),tree:git('rev-parse','HEAD^{tree}'),run:process.env.GITHUB_RUN_ID,attempt:process.env.GITHUB_RUN_ATTEMPT};
      const event=JSON.parse(fs.readFileSync(process.env.GITHUB_EVENT_PATH,'utf8'));
      assert.ok(process.env.GITHUB_EVENT_NAME==='pull_request' && event.number===56 && event.pull_request.head.sha===id.head &&
        id.head===process.env.BRC_CANDIDATE_HEAD && lab==='/tmp/brc-lab/nc02' && process.env.BRC_WP_PATH==='/tmp/brc-wordpress','NC08_CONTEXT_MISMATCH');
      const form=expected.form;
      const earlierPath=path.join(path.dirname(lab),'reports/nc08-earlier.json');
      const earlier=JSON.parse(fs.readFileSync(earlierPath,'utf8'));
      const earlierForm=JSON.parse(fs.readFileSync(path.join(path.dirname(lab),'recent-fixture.json'),'utf8')).oracle.main_form_id;
      assert.equal(nc08Verdict(earlier,id,earlierForm,'earlier'),'EXPECTED_PRODUCT_REJECTION','NC08_EARLIER_CONTRACT_NOT_PROVEN');
      const baselinePath=path.join(lab,'reports/nc08-baseline.json');
      const {record:baseline}=await nc08Observe(page.request,data,'baseline',id,form,browser.version(),baselinePath,{record:earlier,form:earlierForm});
      observedHttpStatus=baseline.actual_status;
      assert.equal(baseline.status,'PASS','NC08_BASELINE_CONTRACT_NOT_PROVEN');
      failureStage = 'NC08_FAULT'; observedHttpStatus = 0;
      const faultPath=path.join(lab,'reports/nc08-fault.json');
      const {record:fault}=await nc08Observe(page.request,data,'fault',id,form,browser.version(),faultPath,{record:earlier,form:earlierForm});
      observedHttpStatus=fault.actual_status;
      assert.ok(fault.status==='PASS' && fault.effective_locale===baseline.effective_locale && fault.user_locale===baseline.user_locale &&
        fault.site_locale===baseline.site_locale && fault.runtime_locale===baseline.runtime_locale && fault.instrumentation_sha256===baseline.instrumentation_sha256 && fault.request_id!==baseline.request_id,
        'NC08_FAULT_CONTRACT_NOT_PROVEN');
      const digest = p => createHash('sha256').update(fs.readFileSync(p)).digest('hex');
      fs.writeFileSync(path.join(lab,'reports/nc08-result.json'),JSON.stringify({
        control:'NC08',...id,evidence_class:'ACTUAL_CI_BROWSER_HTTP',status:'PASS_EXPECTED_CLASSIFICATION',
        baseline_status:baseline.actual_status,injected_status:fault.actual_status,kind:fault.legacy_kind,expected_status:422,
        earlier_sha256:digest(earlierPath),baseline_sha256:digest(baselinePath),fault_sha256:digest(faultPath),
        baseline_locale:baseline.effective_locale,correction:baseline.effective_locale==='fa_IR'?'SOURCE_LOCALE_CONDITIONAL':'NONE'})+'\n',{flag:'wx'});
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
