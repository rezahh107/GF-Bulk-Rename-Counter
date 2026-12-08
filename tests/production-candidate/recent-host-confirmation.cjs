/* Independent observation, not the rejection classifier. Disposable native CI only. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {createHash, randomBytes} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const sha = b => createHash('sha256').update(b).digest('hex');
const CASE = 'unauthenticated ZIP';
const ACTION = 'gfbrc_flat_zip_download';
const ROUTE = '/wp-admin/admin-post.php';
const REPO = 'rezahh107/GF-Bulk-Rename-Counter';
const HOST_BLOB = 'f880c41ac26a0cb35f28c9a1362eb5109886cf5a';
const PRODUCT_BLOB = '41e902da70aca48731fcf16b364385f5adcebc03';
// Bind the evidence to the actual authorized formal event, not historical PR 56.
function eventIdentity(env,event,head) {
  const kind=env.GITHUB_EVENT_NAME;
  assert.ok(env.GITHUB_ACTIONS==='true' && env.GITHUB_REPOSITORY===REPO &&
    env.GITHUB_WORKFLOW==='Native WordPress ZIP qualification' && env.GITHUB_JOB==='authentic-zip' &&
    env.BRC_CANDIDATE_HEAD===head && /^[a-f0-9]{40}$/.test(head), 'FORMAL_EVENT_CONTEXT_INVALID');
  if(kind==='pull_request') {
    assert.ok(Number.isSafeInteger(event.number) && event.number>0 &&
      event.pull_request?.head?.sha===head && event.pull_request?.head?.repo?.full_name===REPO &&
      event.pull_request?.base?.repo?.full_name===REPO && event.pull_request?.base?.ref==='main', 'FORMAL_PR_CONTEXT_INVALID');
    return {event:kind,pr:event.number};
  }
  assert.ok(kind==='workflow_dispatch' && env.GITHUB_SHA===head &&
    /^refs\/heads\/.+/.test(env.GITHUB_REF||'') && event.repository?.full_name===REPO, 'FORMAL_DISPATCH_CONTEXT_INVALID');
  return {event:kind,pr:null};
}
function identity(expectedLab='/tmp/brc-lab') {
  const git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim();
  const head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}');
  const event=JSON.parse(fs.readFileSync(process.env.GITHUB_EVENT_PATH,'utf8'));
  const eventBinding=eventIdentity(process.env,event,head);
  assert.ok(/^[a-f0-9]{40}$/.test(tree) &&
    /^[1-9][0-9]*$/.test(process.env.GITHUB_RUN_ID) && /^[1-9][0-9]*$/.test(process.env.GITHUB_RUN_ATTEMPT) &&
    ['/tmp/brc-lab','/tmp/brc-lab/nc02'].includes(expectedLab) && process.env.BRC_LAB_DIR===expectedLab &&
    process.env.BRC_WP_PATH==='/tmp/brc-wordpress' && process.env.BRC_BASE_URL==='http://127.0.0.1:8080', 'HOST_OBSERVATION_CONTEXT_INVALID');
  return {repo:REPO,...eventBinding,head,tree,run:process.env.GITHUB_RUN_ID,attempt:process.env.GITHUB_RUN_ATTEMPT};
}
function expectedStyle() {
  const source=fs.readFileSync(path.join(process.env.BRC_WP_PATH,'wp-includes/functions.php'));
  const blob=createHash('sha1').update(`blob ${source.length}\0`).update(source).digest('hex');
  assert.equal(blob,'ac5650ec5df3c9c17d674d18a1effdf4154ada88','WP_DIE_SOURCE_MISMATCH');
  const text=source.toString('utf8');
  const start=text.indexOf('function _default_wp_die_handler('), tag='<style type="text/css">';
  const style=text.indexOf(tag,start);
  assert.ok(start>=0 && style>start,'WP_DIE_TEMPLATE_MISSING');
  const end=text.indexOf('<?php',style+tag.length);
  assert.ok(end>style,'WP_DIE_TEMPLATE_MISSING');
  return text.slice(style+tag.length,end).trim();
}
function responseFacts(status, headers, bytes, expectedCss) {
  const type=(headers['content-type']||'').toLowerCase();
  const body=bytes.toString('utf8');
  const zip=bytes.includes(Buffer.from([0x50,0x4b,3,4])) || bytes.includes(Buffer.from([0x50,0x4b,5,6])) || /zip|octet-stream/.test(type) || Boolean(headers['content-disposition']);
  const html=/^text\/html(?:;|$)/.test(type);
  // WP 6.8.3 _default_wp_die_handler wraps the empty message in this body.
  // Require the pinned default empty page, including the static CSS, not
  // merely an error-looking body that could carry protected content elsewhere.
  const page=body.match(/^\s*<!DOCTYPE html>\s*<html (?:lang="en-US"(?: dir="ltr")?|dir="ltr" lang="en-US")>\s*<head>\s*<meta http-equiv="Content-Type" content="text\/html; charset=utf-8"\s*\/>\s*<meta name="viewport" content="width=device-width, initial-scale=1.0">\s*<meta name='robots' content='((?:noindex|follow|nofollow|max-image-preview:large)(?:, (?:noindex|follow|nofollow|max-image-preview:large))*)'\s*\/>\s*<title>WordPress &rsaquo; Error<\/title>\s*<style type="text\/css">([\s\S]*?)<\/style>\s*<\/head>\s*<body id="error-page">\s*<div class="wp-die-message"><\/div>\s*<\/body>\s*<\/html>\s*$/i);
  const empty=html && bytes.length>0 && bytes.length<=16384 && !zip && page!==null &&
    page[1].split(', ').includes('noindex') && typeof expectedCss==='string' && expectedCss.length>0 && page[2].trim()===expectedCss;
  return {actual_status:status,response_type:zip?'ARCHIVE_OR_ATTACHMENT':html?'HTML':'OTHER',
    response_reason:empty?'WP_DEFAULT_EMPTY_DIE': 'OTHER_RESPONSE',
    delivery:zip?'PROTECTED_CONTENT_DELIVERED':empty?'NO_PROTECTED_CONTENT':'UNKNOWN',
    response_bytes:bytes.length,response_sha256:sha(bytes)};
}
async function observe(context, form, phase, id, chromiumVersion) {
  const lab=process.env.BRC_LAB_DIR;
  assert.ok(['preflight','browser'].includes(phase) && form.action===ACTION);
  const request_id=randomBytes(16).toString('hex');
  const observer=path.join(lab,`host-observer-${phase}.json`);
  const r={...id,case_id:CASE,phase,producer:'installed-host-observer-and-playwright-http',request_id,
    action:ACTION,request_path:ROUTE,method:'POST',wordpress:null,php:null,anonymous:null,
    authenticated_handler:null,nopriv_handler:null,host_blob:null,die_handler_blob:null,product_blob:null,origin:'NOT_OBSERVED',default_handler:null,
    chromium_version:chromiumVersion,playwright_version:require('playwright-core/package.json').version,
    actual_status:null,response_type:'NOT_OBSERVED',response_reason:'NOT_OBSERVED',delivery:'UNKNOWN',response_bytes:0,response_sha256:null,
    observation_stage:'REQUEST_NOT_COMPLETED'};
  try {
    assert.ok(!fs.existsSync(observer) && (await context.cookies()).length===0,'HOST_OBSERVER_NOT_FRESH');
    const res=await context.request.post(process.env.BRC_BASE_URL+ROUTE,{form,headers:{'X-BRC-Host-Case':phase,'X-BRC-Host-Request':request_id},maxRedirects:0,timeout:30000});
    const bytes=await res.body();
    let css=null; try {css=expectedStyle();} catch (_) { /* A source mismatch cannot pass. */ }
    Object.assign(r,responseFacts(res.status(),res.headers(),bytes,css));
    r.observation_stage='RESPONSE_CAPTURED';
    if (res.url()!==process.env.BRC_BASE_URL+ROUTE) return r;
    const a=JSON.parse(fs.readFileSync(observer,'utf8'));
    if (a.case!==phase || a.request_id!==request_id || a.run!==id.run || a.attempt!==id.attempt || a.action!==ACTION || a.request_path!==ROUTE || a.method!=='POST') return r;
    for(const k of ['wordpress','php','host_blob','die_handler_blob','product_blob']) {
      if(typeof a[k]==='string' && (k.endsWith('_blob')?/^[a-f0-9]{40}$/:/^\d+(?:\.\d+){1,3}$/).test(a[k])) r[k]=a[k];
    }
    for(const k of ['anonymous','authenticated_handler','nopriv_handler','default_handler']) if(typeof a[k]==='boolean') r[k]=a[k];
    if(['NOT_OBSERVED','OTHER_WP_DIE','HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER'].includes(a.origin)) r.origin=a.origin;
    r.observation_stage='HOST_RESPONSE_OBSERVED';
  } catch (_) { /* Keep bounded failure facts, never publish raw exception/response. */ }
  return r;
}
const write = (p,r) => fs.writeFileSync(p,JSON.stringify(r)+'\n',{flag:'wx',mode:0o600});
async function main() {
  const id=identity(), lab=process.env.BRC_LAB_DIR;
  const {chromium}=require('playwright-core');
  const browser=await chromium.launch({executablePath:process.env.BRC_CHROME,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
  try {
    const ctx=await browser.newContext();
    const r=await observe(ctx,{action:ACTION},'preflight',id,browser.version());
    const p=path.join(lab,'reports/host-preflight.json'); write(p,r);
    // Only now compare the separately captured observation to the fixed contract.
    const {hostGate}=require('./recent-rejection.cjs');
    const result=hostGate(r,id,'preflight');
    write(path.join(lab,'reports/host-activation.json'),{...id,case_id:CASE,producer:'host-activation-gate',preflight_sha256:sha(fs.readFileSync(p)),...result});
    assert.ok(result.ok,'HOST_CONFIRMATION_FAILURE');
    console.log('PASS_HOST_PREFLIGHT_QUALIFIED');
    await ctx.close();
  } finally {await browser.close();}
}
module.exports={identity,eventIdentity,expectedStyle,observe,responseFacts,sha,write,CASE,ACTION,ROUTE,REPO,HOST_BLOB,PRODUCT_BLOB};
if(require.main===module) main().catch(()=>{console.error('HOST_CONFIRMATION_FAILURE (bounded evidence only)');process.exitCode=1;});
