/* Real GF Entries UI, one-use Recent N previews and Chromium ZIP downloads. */
'use strict';
const {chooseIntent}=require('./intent-choice.cjs');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright-core');
const {classify, activationValid, classifyHost, nc08Observe} = require('./recent-rejection.cjs');
const host = require('./recent-host-confirmation.cjs');

(async () => {
  const lab = process.env.BRC_LAB_DIR;
  const base = process.env.BRC_BASE_URL;
  const ajax = base + '/wp-admin/admin-ajax.php';
  const adminPost = base + '/wp-admin/admin-post.php';
  // An independently observed same-run confirmation is mandatory before fixtures.
  const hostId = host.identity();
  const preflightBytes = fs.readFileSync(path.join(lab, 'reports/host-preflight.json'));
  const activationBytes = fs.readFileSync(path.join(lab, 'reports/host-activation.json'));
  const hostPreflight = JSON.parse(preflightBytes), hostActivation = JSON.parse(activationBytes);
  const preflightDigest = host.sha(preflightBytes);
  assert.ok(activationValid(hostPreflight, hostActivation, hostId, preflightDigest), 'HOST_CONFIRMATION_REQUIRED');
  function fixture(action, env = {}) {
    const out = execFileSync('php', [process.env.BRC_WP_CLI, '--path=' + process.env.BRC_WP_PATH,
      '--user=bootstrap_admin', 'eval-file', 'tests/production-candidate/recent-fixture.php'],
    {env: {...process.env, BRC_RECENT_ACTION: action, ...env}, encoding: 'utf8', timeout: 90000});
    const line = out.split(/\r?\n/).find(s => s.startsWith('GFBRC_RECENT_FIXTURE '));
    assert.ok(line, out);
    return JSON.parse(line.slice('GFBRC_RECENT_FIXTURE '.length));
  }
  const setup = fixture('setup');
  const cookies = fs.readFileSync(path.join(lab, 'auth.cookies'), 'utf8').split(/\r?\n/)
    .filter(line => line && !line.startsWith('#')).map(line => {
      const [domain, , cookiePath, , expires, name, value] = line.split(/\s+/);
      return {domain, path: cookiePath, expires: Number(expires), name, value, httpOnly: true};
    });
  const browser = await chromium.launch({executablePath: process.env.BRC_CHROME, headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage']});
  try {
    const ctx = await browser.newContext({acceptDownloads: true});
    await ctx.addCookies(cookies);
    const page = await ctx.newPage();
    const select = page.locator('#gfbrc-recent-count');
    const download = page.locator('#gfbrc-recent-download');
    let cfg;
    async function open(form, filter = '') {
      await page.goto(base + '/wp-admin/admin.php?page=gf_entries&view=entries&id=' + form + filter,
        {waitUntil: 'domcontentloaded'});
      await chooseIntent(page,'recent');
      await select.waitFor();
      cfg = await page.locator('#gfbrc-recent-config').evaluate(el => JSON.parse(el.textContent));
    }
    async function check(n, entries, files, zero) {
      await select.selectOption(String(n));
      const response = page.waitForResponse(r => r.url() === ajax &&
        r.request().postData()?.includes('action=gfbrc_recent_prepare'));
      await page.locator('#gfbrc-recent-prepare').click();
      const r = await response;
      const result = await r.json();
      assert.equal(r.status(), 200, JSON.stringify(result));
      assert.equal(result.success, true, JSON.stringify(result));
      const data = result.data;
      assert.deepEqual([data.requested, data.entries, data.files, data.zero_entries], [n, entries, files, zero]);
      await page.locator('#gfbrc-recent-result').filter({hasText:
        'Requested: ' + n + '. Active Entries: ' + entries + '. Eligible files: ' + files +
        '. Entries without files: ' + zero + '.'}).waitFor();
      if (files) await download.waitFor();
      else {
        assert.equal(data.token, undefined);
        assert.equal(await download.isVisible(), false);
      }
      return data;
    }
    function postData(preview) {
      return {action: 'gfbrc_flat_zip_download', form_id: String(cfg.form), _wpnonce: cfg.nonce,
        selection_mode: 'recent_n', recent_n: String(preview.requested),
        recent_token: preview.token, recent_seal: preview.seal};
    }
    async function receive(label, n, entries, files) {
      const [result] = await Promise.all([page.waitForEvent('download'), download.click()]);
      assert.equal(result.suggestedFilename(),
        'gfbrc-recent-' + n + '-' + cfg.form + '-' + entries + '-entries-' + files + '-files.zip');
      const archive = path.join(lab, 'recent-' + label + '.zip');
      await result.saveAs(archive);
      assert.equal(await result.failure(), null);
      // The receipt exists only after a genuine Playwright download and saveAs.
      const receipt = {
        evidence_class: 'AUTHENTIC_CHROMIUM', producer: 'playwright-download-event',
        case_id: label, head: process.env.BRC_CANDIDATE_HEAD,
        run_id: process.env.GITHUB_RUN_ID, attempt_id: process.env.GITHUB_RUN_ATTEMPT,
        download_file_name: result.suggestedFilename(), archive_name: path.basename(archive),
        archive_sha256: createHash('sha256').update(fs.readFileSync(archive)).digest('hex'),
        archive_bytes: fs.statSync(archive).size,
      };
      fs.writeFileSync(path.join(lab, 'reports', 'recent-download-' + label + '.json'),
        JSON.stringify(receipt) + '\n');
    }
    async function deny(response, label) {
      const bytes=await response.body(), url=new URL(response.url());
      const route=url.origin===base && ['/wp-admin/admin-post.php','/wp-admin/admin-ajax.php'].includes(url.pathname)?url.pathname:'OTHER';
      const result=classify(label,response.status(),bytes,response.headers(),host.expectedStyle());
      const expectedRoute=require('./recent-rejection.cjs').contracts[label][1]==='HTML'?'/wp-admin/admin-post.php':'/wp-admin/admin-ajax.php';
      if(route!==expectedRoute){result.ok=false;result.kind='UNEXPECTED_REJECTION';}
      const record={...hostId,case_id:label,producer:'recent-browser-http-observation',route,...result};
      fs.writeFileSync(path.join(lab,'reports','recent-rejection-'+label.replace(/[^a-zA-Z0-9_-]+/g,'_')+'.json'),JSON.stringify(record)+'\n');
      assert.equal(result.ok,true,JSON.stringify(record));
      console.log('PASS_RECENT_REJECTED',label,response.status(),result.kind);
    }
    const prepare = n => ({action: 'gfbrc_recent_prepare', form_id: String(cfg.form),
      _wpnonce: cfg.nonce, recent_n: String(n)});
    const sha = bytes => createHash('sha256').update(bytes).digest('hex');

    // Native filtered scope does not reduce a whole-form NEW workload.
    await open(setup.form, '&field_id=5&s=group-a&operator=is');
    await chooseIntent(page,'new');
    const overLimitWait=page.waitForResponse(r=>r.url()===ajax&&r.request().postData()?.includes('action=gfbrc_new_prepare'));
    await page.locator('#gfbrc-new-prepare').click();
    const overLimitResponse=await overLimitWait, overLimit=await overLimitResponse.json();
    assert.equal(overLimitResponse.status(),422);assert.equal(overLimit.success,false);
    assert.match(overLimit.data.message,/500/);assert.equal(overLimit.data.op,undefined);
    await page.locator('#gfbrc-new-result').filter({hasText:'500'}).waitFor();
    assert.equal(await page.locator('#gfbrc-new-download').isVisible(),false);
    assert.equal(await page.locator('#gfbrc-new-ack').isVisible(),false);
    const blockedState=fixture('main-new-state');assert.equal(blockedState.coverage.rev,0);
    assert.ok(!blockedState.pending?.id,'Over-limit NEW created operation');
    console.log('PASS_FILTERED_NEW_501_LIMIT_WITHOUT_COVERAGE_ADVANCE');

    // A genuine NEW download and ACK precede the small-form Recent N re-download.
    await open(setup.small);
    await chooseIntent(page,'new');
    const newResponse=page.waitForResponse(r=>r.url()===ajax&&r.request().postData()?.includes('action=gfbrc_new_prepare'));
    await page.locator('#gfbrc-new-prepare').click();
    const beforeAck=await (await newResponse).json();
    assert.equal(beforeAck.success,true,JSON.stringify(beforeAck));
    assert.deepEqual([beforeAck.data.entries,beforeAck.data.files,beforeAck.data.zero_entries],[6,1,5]);
    const expectedZeros=setup.oracle.small.filter(row=>row.occurrences.length===0).map(row=>row.id).sort((a,b)=>a-b);
    assert.deepEqual([...beforeAck.data.zero_entry_ids].sort((a,b)=>a-b),expectedZeros);
    await page.locator('#gfbrc-zero-review summary').click();
    assert.deepEqual((await page.locator('#gfbrc-zero-review a').evaluateAll(nodes=>nodes.map(a=>Number(new URL(a.href).searchParams.get('lid'))))).sort((a,b)=>a-b),expectedZeros);
    const pendingState=fixture('state');
    const receiveNew=page.waitForResponse(r=>r.url()===ajax&&r.request().postData()?.includes('action=gfbrc_new_download'));
    const [newDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#gfbrc-new-download').click()]);
    const newZip=await receiveNew;
    const savedNew=path.join(lab,'combined-new-receipt.zip');
    await newDownload.saveAs(savedNew);
    const digest=sha(fs.readFileSync(savedNew));
    assert.equal(newZip.headers()['x-gfbrc-zip-sha256'],digest);
    await page.locator('#gfbrc-new-result').filter({hasText:'SHA-256 matched'}).waitFor();
    const expectedSource=setup.oracle.small.flatMap(row=>row.occurrences);
    assert.equal(expectedSource.length,1);
    execFileSync('python3',['-c',
      'import zipfile,hashlib,sys; z=zipfile.ZipFile(sys.argv[1]); assert z.namelist()==[sys.argv[2]]; assert hashlib.sha256(z.read(sys.argv[2])).hexdigest()==sys.argv[3]',
      savedNew,expectedSource[0].candidate,expectedSource[0].sha256],{stdio:'inherit'});
    assert.equal(fixture('state').covered,pendingState.covered,'Browser ZIP changed coverage before ACK');
    // Switch intent with a verified, unconfirmed NEW operation in memory.
    const readyState=fixture('state');
    await chooseIntent(page,'recent');
    assert.ok((await page.locator('#gfbrc-other-results').innerText()).includes('SHA-256 matched'));
    assert.deepEqual(fixture('state'),readyState,'Choice changed NEW state');
    await chooseIntent(page,'new');
    assert.equal(await page.locator('#gfbrc-new-review').isChecked(),false);
    assert.equal(await page.locator('#gfbrc-new-ack').isVisible(),true);
    await page.locator('#gfbrc-new-review').check();
    const ackResponse=page.waitForResponse(r=>r.url()===ajax&&r.request().postData()?.includes('action=gfbrc_new_ack'));
    await page.locator('#gfbrc-new-ack').click();
    const ack=await (await ackResponse).json();
    assert.equal(ack.success,true,JSON.stringify(ack));assert.equal(ack.data.covered,6);
    await page.locator('#gfbrc-new-result').filter({hasText:'Receipt/review confirmation recorded'}).waitFor();
    const state=fixture('state');assert.ok(state.covered&&state.pending);
    await chooseIntent(page,'recent');
    const small = await check(50, 6, 1, 5);
    const smallPost = postData(small);
    await receive('after-ack', 50, 6, 1);
    await deny(await page.request.post(adminPost, {form: smallPost}), 'same-session replay', /already used/);
    assert.deepEqual(fixture('state'),state,'Recent download changed exact acknowledged NEW state');
    await chooseIntent(page,'new');
    const noneWait=page.waitForResponse(r=>r.url()===ajax&&r.request().postData()?.includes('action=gfbrc_new_prepare'));
    await page.locator('#gfbrc-new-prepare').click();
    const none=await (await noneWait).json();
    assert.equal(none.success,true);assert.equal(none.data.op,null);assert.equal(none.data.entries,0);
    await page.locator('#gfbrc-new-result').filter({hasText:'Nothing to acknowledge'}).waitFor();
    assert.deepEqual(fixture('state'),state,'NEW → Recent → NEW changed receipt history');
    console.log('PASS_COMBINED_NATIVE_NEW_RECENT_NEW_INTENT_AND_INDEPENDENT_ZIP_STATE');

    await open(setup.empty);
    await check(50, 1, 0, 1);

    await open(setup.form, '&field_id=5&s=group-not-found&operator=is');
    assert.equal(await page.locator('input[type="checkbox"][name="entry[]"]').count(), 0);
    await check(50, 50, 50, 2);

    const filter = '&field_id=5&s=group-a&operator=is';
    const rows = page.locator('input[type="checkbox"][name="entry[]"]');
    // The shared integration lab otherwise overrides the native page size to 160.
    const nativePaging = path.join(lab, 'ifz-native-page-size');
    fs.writeFileSync(nativePaging, '', {flag: 'wx'});
    try {
      await open(setup.form, filter);
      const pageOne = new Set(await rows.evaluateAll(els => els.map(el => el.value)));
      await open(setup.form, filter + '&paged=2');
      const pageTwo = await rows.evaluateAll(els => els.map(el => el.value));
      assert.ok(pageOne.size > 0 && pageTwo.length > 0 && pageTwo.length < 50,
        'Expected native filtered pagination');
      assert.ok(pageTwo.every(id => !pageOne.has(id)), 'Page two repeated page one');
      const groupA = new Set(setup.entries.slice(-250).map(entry => String(entry.id)));
      assert.ok(pageTwo.every(id => groupA.has(id)), 'Native filter did not select group-a');
      await rows.first().check();
    } finally { fs.unlinkSync(nativePaging); }
    assert.deepEqual(await select.locator('option').evaluateAll(els => els.map(el => el.value)),
      ['50', '100', '200', '500']);
    for (const n of [50, 100, 200, 500]) {
      await check(n, n, n, 2);
      await receive(String(n), n, n, n);
    }
    const current = await check(50, 50, 50, 2);
    const request = postData(current);
    for (const [label, patch] of [
      ['forged count', {recent_n: '050'}], ['different valid count', {recent_n: '100'}],
      ['forged token', {recent_token: current.token.replace('"n":50', '"n":500')}],
      ['bad nonce', {_wpnonce: 'invalid'}], ['checked-row conflict', {'entry_ids[]': '1'}],
      ['filter conflict', {selection_scope: '{}'}], ['ALL conflict', {all_token: '{}'}],
      ['reverse mode conflict', {selection_mode: 'explicit', 'entry_ids[]': '1'}],
    ]) {
      await deny(await page.request.post(adminPost, {form: {...request, ...patch}}), label);
    }
    // Observe the same request, without changing its Product contract or locale.
    const earlierNc08 = await nc08Observe(page.request,prepare(501),'earlier',hostId,Number(setup.form),browser.version(),path.join(lab,'reports/nc08-earlier.json'));
    // Retain ordinary response evidence independently of NC08 readiness.
    await deny(earlierNc08.response, 'out of range');
    assert.equal(earlierNc08.record.status,'PASS','NC08_EARLIER_CONTRACT_NOT_PROVEN');
    await deny(await page.request.get(adminPost + '?action=gfbrc_flat_zip_download'), 'GET download');
    const anon = await browser.newContext();
    try {
      // Re-observe the unchanged real Recent N anonymous request, with its
      // existing preview payload. The observer does not alter host routing.
      const observation = await host.observe(anon, request, 'browser', hostId, browser.version());
      const observationPath = path.join(lab, 'reports/host-browser.json');
      host.write(observationPath, observation);
      const decision = classifyHost(observation, hostPreflight, hostActivation, hostId, preflightDigest);
      host.write(path.join(lab, 'reports/recent-rejection-unauthenticated_ZIP.json'), {
        ...hostId, case_id: host.CASE, producer: 'host-browser-gate',
        preflight_sha256: preflightDigest, activation_sha256: host.sha(activationBytes),
        browser_sha256: host.sha(fs.readFileSync(observationPath)), ...decision
      });
      assert.ok(decision.ok, 'HOST_BROWSER_REJECTION_FAILED');
      console.log('PASS_RECENT_REJECTED', host.CASE, observation.actual_status, decision.kind);
      await deny(await anon.request.post(ajax, {form: prepare(50)}), 'unauthenticated preview');
    } finally { await anon.close(); }
    const actors = fixture('actors');
    for (const [name, actor] of Object.entries(actors)) {
      const actorCtx = await browser.newContext();
      try {
        await actorCtx.addCookies(actor.cookies.map(cookie => ({...cookie, url: base})));
        const own = await actorCtx.request.post(ajax, {form: {...prepare(50), _wpnonce: actor.nonce}});
        if (name === 'viewer') assert.equal(own.status(), 200, await own.text());
        else await deny(own, 'signed-in without Entry permission');
        await deny(await actorCtx.request.post(adminPost, {form: {...request, _wpnonce: actor.nonce}}),
          name + ' uses another session preview');
      } finally { await actorCtx.close(); }
    }
    await open(setup.small);
    await deny(await page.request.post(adminPost, {form: {...request, form_id: String(cfg.form),
      _wpnonce: cfg.nonce}}), 'other form with its own nonce', /changed/);

    await open(setup.form);
    const expires = await check(50, 50, 50, 2);
    fixture('expire', {BRC_RECENT_SEAL: expires.seal});
    await deny(await page.request.post(adminPost, {form: postData(expires)}), 'expired preview', /expired/);
    fixture('trash-top');
    await deny(await page.request.post(adminPost, {form: request}), 'changed status', /changed/);
    await check(500, 500, 498, 2);
    await receive('exact500', 500, 500, 498);
    fixture('restore-top');

    for (const fault of ['short-selection', 'meta-read', 'memory']) {
      await deny(await page.request.post(ajax, {form: prepare(50),
        headers: {'X-BRC-Recent-Fault': fault}}), fault);
    }
    const source = setup.race_source.path;
    const original = fs.readFileSync(source);
    try {
      const prewrite = postData(await check(50, 50, 50, 2));
      const mutated = Buffer.from(original);
      mutated[0] = 88;
      fs.writeFileSync(source, mutated);
      await deny(await page.request.post(adminPost, {form: prewrite}), 'same-size source changed before ZIP', /changed/);
      fs.writeFileSync(source, original);

      const postwrite = postData(await check(50, 50, 50, 2));
      await deny(await page.request.post(adminPost, {form: postwrite,
        headers: {'X-BRC-Recent-Fault': 'postwrite-source'}}), 'same-size source changed after ZIP', /changed/);
      assert.equal(fs.readFileSync(source)[0], 88, 'Postwrite mutation never ran');
    } finally { fs.writeFileSync(source, original); }

    const missing = setup.missing_source.path;
    fs.renameSync(missing, missing + '.hold');
    try {
      await deny(await page.request.post(ajax, {form: prepare(50)}), 'missing source', /missing or unreadable/);
    } finally { fs.renameSync(missing + '.hold', missing); }

    const beforeInsert = postData(await check(50, 50, 50, 2));
    const commit = fixture('late-commit');
    assert.deepEqual(commit.before, [commit.later, setup.entries[0].id]);
    assert.deepEqual(commit.after, [commit.later, commit.late]);
    await deny(await page.request.post(adminPost, {form: beforeInsert}), 'committed file-free members', /changed/);
    await check(50, 50, 48, 4);
    console.log('PASS_RECENT_DELAYED_COMMIT_AND_BACKDATED_ID_ORDER');
    assert.deepEqual(fixture('state'), state, 'Recent N changed NEW/ACK or naming settings');
    console.log('PASS_RECENT_EXACT_NEW_COVERAGE_PENDING_ACK_AND_SETTINGS_NON_MUTATION');
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exit(1); });
