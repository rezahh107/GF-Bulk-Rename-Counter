#!/usr/bin/env python3
"""Stage only inspected synthetic NC evidence, not arbitrary lab files/logs.
Unknown or unsafe raw evidence stays in the disposable lab; record safe hashes.
"""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

def load_peer(name):
    path=Path(__file__).with_name(name+'.py'); spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module

NC02=load_peer('recent-nc02')

LAB=Path('/tmp/brc-lab/nc02')
OUT=Path('/tmp/brc-lab/nc02-public')
SOURCE_ROOT=Path('/tmp/brc-wordpress/wp-content/uploads/gfbrc-recent-fixture')
REPOSITORY='rezahh107/GF-Bulk-Rename-Counter'
BASE='dd4e91abb3388a96fb5fc5d0bbe63d2d80cafc1f'
ANCESTOR='205a767f734e834bd30c5edc5f4eb1a92dd98654'
STEP_IDS=tuple('checkout target php_setup source_checks wordpress packages build activate batch_b batch_c_parser batch_c_path host_confirmation fixtures hook_probe native_single native_bulk host_only diagnostic_gate original_state independent_zip recent_n all_f01 all_f02 settings limits membership selection_hook qf_runtime qf_status recent_zero nc02 lifecycle'.split())
HEX=re.compile(r'[a-f0-9]{64}\Z')
HEX40=re.compile(r'[a-f0-9]{40}\Z')
NAME=re.compile(r'[a-zA-Z0-9_-]+\.txt\Z')
SYNTHETIC_SOURCE_NAMES=frozenset({'recent-'+str(i)+'.txt' for i in range(1,502)}|{'extra.txt'})
SYNTHETIC_MEMBER=re.compile(r'(?:recent-(?:[1-9]|[1-9][0-9]|[1-4][0-9]{2}|50[01])(?:-[1-9][0-9]*(?:-[1-9][0-9]*)?)?|extra|nc05-substitution)\.txt\Z')
SOURCE=re.compile(rb'Recent N synthetic source (recent-(?:[1-9]|[1-9][0-9]|[1-4][0-9]{2}|50[01])|extra)\n\Z')
REASON=re.compile(r'^[A-Z][A-Z0-9_]{2,100}')

def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok,reason):
    if not ok: raise RuntimeError(reason)
def digest(p):
    require(p.is_file() and not p.is_symlink() and p.resolve()==p,'UNSAFE_EVIDENCE_FILE')
    require(p.stat().st_size<=5_000_000,'EVIDENCE_SIZE_LIMIT')
    b=p.read_bytes(); return {'sha256':sha(b),'bytes':len(b)}
REASON_CODES=frozenset('INVALID_PLAN_FIELD_ID INVALID_ORACLE_FIELD_ID INVALID_TARGET_IDENTITY INVALID_PLAN_SIZE INVALID_PLAN_DIGEST INVALID_PLAN_ENTRY_ID INVALID_NC02_PHASE NC02_WITNESS_ALREADY_EXISTS NC02_WITNESS_NOT_PASS NC02_PHASE_EXCEPTION COMMAND_TIMEOUT INVALID_NC02_WITNESS HOST_RESPONSE_EVIDENCE_MISMATCH HOST_CONFIRMATION_FAILURE HOST_CONTRACT_CONTRADICTION CHECKOUT_TRACKED_DIRTY CI_CONTEXT_REQUIRED CI_PROVIDER_IDENTITY_MISMATCH COMMAND_FAILED COMPONENT_CASE_SET_MISMATCH COMPONENT_CONTROL_FAILED COMPONENT_DIRECT_COMPARATOR_MISMATCH COMPONENT_RESULT_MISMATCH COPY_MISMATCH DEPENDENCY_PACKAGE_DIGEST_MISMATCH DERIVED_CASE_STATUS_MISMATCH DERIVED_DUPLICATE_WITNESS_MISMATCH DERIVED_ENTRY_WINDOW_MISMATCH DERIVED_EVIDENCE_MISMATCH DERIVED_OCCURRENCE_WITNESS_MISMATCH DERIVED_OMISSION_MISMATCH DERIVED_REJECTION_REASON_MISMATCH DERIVED_SAME_SIZE_CORRUPTION_MISMATCH DERIVED_SUBJECT_IDENTITY_MISSING DERIVED_SUBSTITUTION_MISMATCH DERIVED_TARGET_MISMATCH DERIVED_UNEXECUTED_SUBJECT_MISMATCH DISPOSABLE_LAB_LAYOUT_REQUIRED DUPLICATE_STAGED_FILE EMPTY_MANDATORY_EVIDENCE EVIDENCE_ARCHIVE_MISMATCH EVIDENCE_BINDING_MISMATCH EVIDENCE_CASE_MISMATCH EVIDENCE_REPOSITORY_MISMATCH EVIDENCE_SIZE_LIMIT EVIDENCE_TAXONOMY_OVERLAP EVIDENCE_TREE_MISMATCH EXPLICIT_DISPOSABLE_LAB_GUARD_REQUIRED FIXTURE_CHECKSUM_MISMATCH FORM_MISMATCH HEAD_BINDING_MISMATCH INCOMPLETE_BROWSER_RECEIPT INCOMPLETE_DERIVED_RESULTS INCOMPLETE_MANDATORY_SCHEMA INCOMPLETE_NC02_RECEIPT INCOMPLETE_ORACLE_RESULT INSTALLED_PLUGIN_PACKAGE_MISMATCH INSTALLED_SOURCE_BLOB_MISMATCH INSTALLED_SOURCE_DIFFERS INSTALLED_SOURCE_PATH_MISMATCH INVALID_BOOLEAN INVALID_BROWSER_RECEIPT INVALID_BROWSER_VERSION INVALID_CACHE_SCHEMA INVALID_CANDIDATE_NAME INVALID_DB_VERSION INVALID_DERIVED_CASE INVALID_DIGEST INVALID_ENTRY_LIST INVALID_ENUM INVALID_EVIDENCE INVALID_EXPECTED_IDS INVALID_FIXTURE_COUNT INVALID_FIXTURE_IDS INVALID_FORM INVALID_GIT_ID INVALID_NAME INVALID_NATIVE_SCHEMA INVALID_NUMERIC_FIELD INVALID_OCCURRENCE_DIAGNOSTIC INVALID_OPCACHE_REVALIDATION INVALID_ORACLE_METADATA INVALID_ORACLE_MULTIPLICITY_LIMIT INVALID_ORACLE_RESULT INVALID_PLAN_COUNT INVALID_PLAN_IDS INVALID_PLAN_NAME INVALID_PLAN_OBSERVATIONS INVALID_PROVIDER_STEP_OUTCOME INVALID_RECEIPT_NAMES INVALID_RUN_ID INVALID_SOURCE_FILE INVALID_SOURCE_PATH INVALID_SOURCE_SCHEMA INVALID_SOURCE_URL INVALID_STATE_SOURCES INVALID_TARGET_HASH INVALID_TARGET_NAME INVALID_ZIP INVALID_ZIP_CRC LAB_HOME_MISMATCH LAB_TITLE_MISMATCH LEGACY_EVENT_HEAD_MISMATCH MARIADB_PIN_MISMATCH MISSING_ARCHIVE MISSING_BROWSER_RECEIPT MISSING_OR_AMBIGUOUS_CONTROL_MARKER MISSING_OR_AMBIGUOUS_FIXTURE_OUTPUT MISSING_PROVIDER_STEP_OUTCOMES MUTATION_SEAM_NOT_UNIQUE NATIVE_ASSERTION_FAILED NATIVE_DIAGNOSTIC_CLASS_MISMATCH NATIVE_HOST_COMPARISON_MISMATCH NATIVE_SCENARIO_MISMATCH NATIVE_SCRIPT_FIDELITY_FAILED NC02_BAD_ORACLE_MISMATCH NC02_BAD_PLAN_NOT_EXACT_TARGET_REMOVAL NC02_BAD_PLAN_OCCURRENCE_IDENTITY_MISMATCH NC02_BAD_RECEIPT_MISMATCH NC02_BROWSER_FAILURE NC02_DB_IDENTITY_MISSING NC02_ENTRY_WINDOW_MISMATCH NC02_FIXTURE_MISMATCH NC02_GF_SOURCE_OR_NEW_STATE_CHANGED NC02_HEALTHY_CONTROL_FAILED NC02_HEALTHY_WITNESS_MISMATCH NC02_INDEPENDENT_SUBJECT_INCOMPLETE NC02_INSTALLED_TREE_RESTORE_MISMATCH NC02_INVALID_ROOT NC02_INVALID_ZIP NC02_MISSING_PREVIEW_DOWNLOAD_RECHECK_PLAN NC02_PLAN_COUNT_MISMATCH NC02_PLAN_OCCURRENCE_IDENTITY_MISMATCH NC02_PLAN_RECONCILIATION_MISMATCH NC02_PLAN_WITNESS_MISMATCH NC02_POST_RESTORE_STATE_CHANGED NC02_PREVIEW_COUNT_MISMATCH NC02_REJECTION_WITNESS_MISMATCH NC02_RESTORATION_MISMATCH NC02_RESULT_NOT_PASS NC02_SOURCE_BLOB_MISMATCH NC02_SOURCE_SNAPSHOT_MISMATCH NC02_STATE_WITNESS_INCOMPLETE NC02_STATE_WITNESS_MISMATCH NC02_TARGET_FORM_MISMATCH NC02_TARGET_MISMATCH NC02_TARGET_NOT_UNIQUE NC02_UNMUTATED_PLAN_NOT_COMPLETE NC02_UNSAFE_MEMBER NC02_UNSAFE_SOURCE_FILE NC02_WRONG_ENTRY_WINDOW NC02_WRONG_ORACLE_REJECTION NC02_ZIP_DOES_NOT_MATCH_BAD_PLAN NC08_EVIDENCE_MISMATCH NC08_EXISTING_MU_PLUGIN NC08_RESTORE_STATE_CHANGED NC_EVIDENCE_PARTIAL NON_SYNTHETIC_SOURCE NON_SYNTHETIC_ZIP_MEMBER_BYTES NO_SUBJECT OCCURRENCE_MISMATCH PACKAGE_IDENTITY_MISMATCH PACKAGE_SOURCE_DIGEST_MISSING PHP_PIN_MISMATCH PLUGIN_NOT_ACTIVE PLUGIN_PIN_MISMATCH POSITIVE_EVIDENCE_MISMATCH POSITIVE_EXPECTED_EVIDENCE_MISMATCH PRIOR_SYNTHETIC_SOURCE_CHANGED PRODUCTION_BLOB_CHANGED QF_ENGINE_CONTROL_FAILED QF_ENGINE_REJECTION_MISMATCH QF_META_CONTROL_FAILED QF_META_SCHEMA_MISMATCH QF_RUNTIME_CASES_MISSING QF_RUNTIME_CASE_FAILED QF_RUNTIME_RESTORATION_FAILED QF_STATUS_CASES_MISSING QF_STATUS_CASE_FAILED QF_STATUS_CUTOFF_FAILED QF_STATUS_LOCK_FAILED QF_STATUS_RESTORATION_FAILED REAL_CI_CONTEXT_REQUIRED REJECTION_CASE_BINDING_MISMATCH REJECTION_REASON_MISMATCH REJECTION_STATUS_MISMATCH RESTORE_MISMATCH RUN_ATTEMPT_REQUIRED STAGE_ALREADY_EXISTS UNAPPROVED_CHILD_SCOPE UNEXPECTED_ENTRY_SCHEMA UNEXPECTED_FIXTURE_SCHEMA UNEXPECTED_HTTP_500 UNEXPECTED_OCCURRENCE_SCHEMA UNEXPECTED_ORACLE_SCHEMA UNEXPECTED_PLAN_ITEM_SCHEMA UNEXPECTED_PLAN_SCHEMA UNEXPECTED_RECEIPT_SCHEMA UNEXPECTED_TARGET_ZIP_MEMBER UNSAFE_EVIDENCE_FILE UNSAFE_INSTALLED_PATH UNSAFE_LAB_PATH UNSAFE_NATIVE_MEMBER UNSAFE_SYNTHETIC_MEMBER_NAME UNSAFE_TARGET_ZIP_MEMBER UNSAFE_ZIP_ENVELOPE UNSAFE_ZIP_MEMBER UNSAFE_ZIP_STRUCTURE WP_PIN_MISMATCH ZERO_CACHE_CONTROL_MISMATCH'.split())
def reason(v):
    m=REASON.match(v) if isinstance(v,str) else None
    return m.group() if m and m.group() in REASON_CODES else 'UNCLASSIFIED_FAILURE'
def safe_fields(record,keys):
    result={}
    for k in keys:
        if k not in record: continue
        v=record[k]
        if k in ('head','tree'):
            require(isinstance(v,str) and HEX40.fullmatch(v),'INVALID_GIT_ID')
        elif k.endswith('sha256') or k.endswith('_sha'):
            require(isinstance(v,str) and HEX.fullmatch(v),'INVALID_DIGEST')
        elif k in ('run','attempt','run_id','attempt_id'):
            require(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v),'INVALID_RUN_ID')
        elif k in ('status','evidence_class','kind','control','optimization','producer','phase','case_id','label'):
            require(isinstance(v,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,90}',v),'INVALID_ENUM')
        elif k in ('archive_name','download_file_name','member_name','name'):
            require(isinstance(v,str) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,180}',v) and '..' not in v,'INVALID_NAME')
        elif k in ('source_restored','bad_phase_complete'):
            require(type(v) is bool,'INVALID_BOOLEAN')
        else:
            require(type(v) is int and 0<=v<=5_000_000,'INVALID_NUMERIC_FIELD')
        result[k]=v
    return result

def safe_zip(p):
    info=digest(p)
    raw=p.read_bytes()
    # Do not publish ZIPs with arbitrary comments, prefix or trailer bytes.
    require(raw.startswith(b'PK\x03\x04') and raw[-22:-18]==b'PK\x05\x06' and raw[-2:]==b'\0\0','UNSAFE_ZIP_ENVELOPE')
    with zipfile.ZipFile(p) as z:
        items=z.infolist()
        require(0<len(items)<=3000 and z.comment==b'' and items[0].header_offset==0,'UNSAFE_ZIP_STRUCTURE')
        require(z.testzip() is None,'INVALID_ZIP_CRC')
        for i in items:
            require(NAME.fullmatch(i.filename) and not i.is_dir() and not i.flag_bits&1 and not i.comment and not i.extra and i.file_size<=100,'UNSAFE_ZIP_MEMBER')
            require(SOURCE.fullmatch(z.read(i)),'NON_SYNTHETIC_ZIP_MEMBER_BYTES')
    return info

# Required evidence is a contract, not a count of successful copies.
NC_REQUIRED = {
    'nc02-result.json', 'nc02-bad-receipt.json', 'recent-download-50.json',
    'nc08-result.json', 'nc08-earlier.json', 'nc08-baseline.json', 'nc08-fault.json', 'derived-normal.json', 'derived-optimized.json',
    'nc02-bad.zip', 'recent-50.zip', 'plans.jsonl', 'recent-fixture.json',
    'recent-oracle-fixture.sha256', 'nc02-bad-oracle.json', 'recent-oracle-50.json', 'nc02-execution.json',
}
LABELS = ('50', '100', '200', '500', 'exact500', 'after-ack')

def bound(r, identity):
    if 'repo' in r:
        require(r['repo']==REPOSITORY, 'EVIDENCE_REPOSITORY_MISMATCH')
    require(r.get('head') == identity['head'] and
            r.get('run', r.get('run_id')) == identity['run'] and
            r.get('attempt', r.get('attempt_id')) == identity['attempt'], 'EVIDENCE_BINDING_MISMATCH')
    if 'tree' in r:
        require(r['tree'] == identity['tree'], 'EVIDENCE_TREE_MISMATCH')

def complete_registry(registry, required, optional=()):
    """Only an explicit optional diagnostic may be safely withheld."""
    required, optional = set(required), set(optional)
    require(not required & optional, 'EVIDENCE_TAXONOMY_OVERLAP')
    present = {r['file'] for r in registry['files']}
    require(len(present)==len(registry['files']),'DUPLICATE_STAGED_FILE')
    registry['missing'] = sorted(required - present)
    blockers = []
    for row in registry['not_published']:
        name = row['file']
        allowed = name in optional and row.get('state') in ('WITHHELD_SAFE','ABSENT_OPTIONAL')
        row['classification'] = 'OPTIONAL_DIAGNOSTIC' if allowed else 'MANDATORY'
        if not allowed: blockers.append(name)
    for row in registry['files']:
        row['classification'] = 'OPTIONAL_DIAGNOSTIC' if row['file'] in optional else 'MANDATORY'
    registry['mandatory_blockers'] = sorted(set(blockers) | set(registry['missing']))
    registry['status'] = 'COMPLETE' if not registry['mandatory_blockers'] else 'INCOMPLETE'
    return registry['status'] == 'COMPLETE'


def fields_required(record, keys):
    require(isinstance(record, dict) and set(keys) <= record.keys(), 'INCOMPLETE_MANDATORY_SCHEMA')
    return safe_fields(record, keys)


def mismatch_details(value):
    # The accepted Oracle emits Counter differences; retain the actual safe tuple
    # and multiplicity instead of arbitrary diagnostic text or a hash alone.
    require(isinstance(value,str) and len(value)<=150000, 'INVALID_OCCURRENCE_DIAGNOSTIC')
    m=re.fullmatch(r'OCCURRENCE_MISMATCH missing=(.*) extra=(.*)',value)
    require(m is not None,'INVALID_OCCURRENCE_DIAGNOSTIC')
    result={}
    for label,raw in zip(('missing','extra'),m.groups()):
        d=ast.literal_eval(raw)
        require(type(d) is dict and len(d)<=3000,'INVALID_OCCURRENCE_DIAGNOSTIC')
        rows=[]
        for k,count in d.items():
            require(type(k) is tuple and len(k)==3 and SYNTHETIC_MEMBER.fullmatch(k[0]) and type(count) is int and 0<count<=3000,'INVALID_OCCURRENCE_DIAGNOSTIC')
            rows.append({**fields_required({'name':k[0],'size':k[1],'sha256':k[2]},['name','size','sha256']), 'count':count})
        result[label]=rows
    return result


def staged_receipt(receipt, metadata, identity, label, phase=None):
    data=receipt_report(receipt,identity)
    require(data['case_id']==label,'EVIDENCE_CASE_MISMATCH')
    require(data['archive_sha256']==metadata['sha256'] and data['archive_bytes']==metadata['bytes'] and metadata['bytes']>0,'EVIDENCE_ARCHIVE_MISMATCH')
    if phase is not None:
        require(data.get('control')=='NC02' and data.get('phase')==phase and data.get('preview_http_status')==200 and data.get('preview_entries')==50 and data.get('preview_files',0)>0 and data.get('chromium_version') and data.get('playwright_version')=='1.55.0','INCOMPLETE_NC02_RECEIPT')
    return data


def nc02_witness(report, bad_receipt, good_receipt, bad_result, good_result,
                 bad_meta, good_meta, fixture_meta, plans, identity, receipt_hashes):
    bound(report,identity)
    keys=['control','head','tree','run','attempt','status','evidence_class','form','source_before_sha256','source_mutated_sha256','restored_sha256','expected_sha256','source_restored','full_count','bad_count','plan_observations','bad_phase_complete','target_package_sha256','installed_file_count']
    fields_required(report,keys)
    require(report['control']=='NC02' and report['status']=='PASS' and report['evidence_class']=='AUTHENTIC_INTEGRATED','NC02_RESULT_NOT_PASS')
    require(report.get('source_git_blob')=='aa4e70c6c3b652d0a95d5fb96ee99ef6fbe6e0d3' and report['source_before_sha256']==identity.get('production_recent_sha256'),'NC02_SOURCE_BLOB_MISMATCH')
    require(report['source_restored'] is True and report['bad_phase_complete'] is True and report['source_before_sha256']==report['restored_sha256']!=report['source_mutated_sha256'],'NC02_RESTORATION_MISMATCH')
    require(report['expected_sha256']==fixture_meta['sha256'],'NC02_FIXTURE_MISMATCH')
    require(re.fullmatch(r'11\.4\.8(?:[-+.a-zA-Z0-9]{0,80})',report.get('db_version','')) is not None,'NC02_DB_IDENTITY_MISSING')
    require(report['full_count']==report['bad_count']+1 and report['bad_count']>0 and report['plan_observations']==len(plans)>=3,'NC02_PLAN_WITNESS_MISMATCH')
    require(report.get('state_before')==report.get('state_after') and isinstance(report.get('state_before'),dict) and set(report['state_before'])=={'gf','new_state','sources'},'NC02_STATE_WITNESS_MISMATCH')
    state=report['state_before'];fields_required(state['gf'],['entry_count','entry_sha256','oracle_sha256']);fields_required(state['new_state'],['new_state_sha'])
    require(state['gf']['entry_count']>0 and set(state['sources'])=={'recent-'+str(i)+'.txt' for i in range(1,502)}|{'extra.txt'},'NC02_STATE_WITNESS_INCOMPLETE')
    target=fields_required(report['target'],['entry_id','field_id','slot','form_id','member_name','size','sha256'])
    require(target['form_id']==report['form'],'NC02_TARGET_FORM_MISMATCH')
    missing=fields_required(report['missing'],['name','size','sha256'])
    require(missing=={'name':target['member_name'],'size':target['size'],'sha256':target['sha256']},'NC02_TARGET_MISMATCH')
    # Independently compare each recorded Plan to the target and the browser subject.
    require(all(len(row['before'])==report['full_count'] and len(row['after'])==report['bad_count'] for row in plans),'NC02_PLAN_COUNT_MISMATCH')
    for phase in ('normal','optimized'):
        rejection=report[phase]
        require(rejection['exit']==1 and rejection['reason_code']=='OCCURRENCE_MISMATCH' and rejection['differences']=={'missing':[{**missing,'count':1}],'extra':[]},'NC02_REJECTION_WITNESS_MISMATCH')
    bad=staged_receipt(bad_receipt,bad_meta,identity,'50','bad')
    good=staged_receipt(good_receipt,good_meta,identity,'50','healthy')
    require(bad['preview_files']==report['bad_count'] and good['preview_files']==report['full_count'],'NC02_PREVIEW_COUNT_MISMATCH')
    require(report['bad_archive']==bad_meta and report['bad_receipt']['receipt_sha256']==receipt_hashes[0],'NC02_BAD_RECEIPT_MISMATCH')
    for result in (bad_result,good_result,report['healthy']): bound(result,identity)
    require(bad_result['label']=='50' and bad_result['status']=='FAIL' and bad_result['reason_code']=='OCCURRENCE_MISMATCH' and bad_result['differences']==report['normal']['differences'],'NC02_BAD_ORACLE_MISMATCH')
    for result in (good_result,report['healthy']):
        require(result['label']=='50' and result['status']=='PASS' and result['archive_sha256']==good_meta['sha256'] and result['receipt_sha256']==receipt_hashes[1] and result['observed_members']==result['expected_occurrences']==report['full_count'],'NC02_HEALTHY_WITNESS_MISMATCH')
    return {'control':'NC02','status':'PASS','head':identity['head'],'tree':identity['tree'],'run':identity['run'],'attempt':identity['attempt'],'bad_archive':bad_meta,'healthy_archive':good_meta,'bad_receipt_sha256':receipt_hashes[0],'healthy_receipt_sha256':receipt_hashes[1],'plan_observations':len(plans),'missing':missing,'source_restored':True}


def oracle_report(r, identity):
    bound(r, identity)
    require(r.get('schema')==1 and r.get('repo')==REPOSITORY and r.get('baseline')==BASE and r.get('case_id')=='recent-501-gf-original-before-mutation' and r.get('lab_id')=='native-wordpress-gf-browser-recent-501' and r.get('wordpress_version')=='6.8.3' and r.get('php_version')=='8.2.35' and r.get('bulk_version')=='4.2.0' and r.get('evidence_class')=='AUTHENTIC_CHROMIUM','INVALID_ORACLE_METADATA')
    d = safe_fields(r, ['head','run_id','attempt_id','label','status','evidence_class','archive_sha256','receipt_sha256','observed_members','expected_occurrences','expected_entries_with_files'])
    require(d.get('status') in ('PASS','FAIL') and d.get('label') in LABELS, 'INVALID_ORACLE_RESULT')
    d.update(repo=REPOSITORY, baseline=BASE, case_id=r['case_id'],lab_id=r['lab_id'],schema=1,wordpress_version=r['wordpress_version'],php_version=r['php_version'],bulk_version=r['bulk_version'])
    if 'observable_identity_limit' in r:
        require(type(r['observable_identity_limit']) is bool,'INVALID_ORACLE_MULTIPLICITY_LIMIT');d['observable_identity_limit']=r['observable_identity_limit']
    if 'expected_entry_ids' in r:
        ids = r['expected_entry_ids']
        require(isinstance(ids,list) and 0<len(ids)<=501 and all(type(i) is int and i>0 for i in ids), 'INVALID_EXPECTED_IDS')
        d['expected_entry_ids'] = ids
    if d['status'] == 'FAIL':
        d['reason_code'] = reason(r.get('reason'))
        if d['reason_code']=='OCCURRENCE_MISMATCH': d['differences']=mismatch_details(r['reason'])
    else:
        require(d.get('evidence_class')=='AUTHENTIC_CHROMIUM' and all(k in d for k in ('archive_sha256','receipt_sha256','observed_members','expected_occurrences','expected_entry_ids')), 'INCOMPLETE_ORACLE_RESULT')
    return d

def receipt_report(r, identity):
    bound(r, identity)
    d = safe_fields(r,['evidence_class','producer','case_id','control','phase','head','run_id','attempt_id','download_file_name','archive_name','archive_sha256','archive_bytes','preview_http_status','preview_entries','preview_files'])
    require(d.get('evidence_class')=='AUTHENTIC_CHROMIUM' and d.get('producer')=='playwright-download-event' and d.get('case_id') in LABELS and all(k in d for k in ('archive_name','download_file_name','archive_sha256','archive_bytes')), 'INCOMPLETE_BROWSER_RECEIPT')
    require(d['archive_name']=='recent-'+d['case_id']+'.zip' and re.fullmatch(r'gfbrc-recent-(50|100|200|500)-[1-9][0-9]*-[1-9][0-9]*-entries-[1-9][0-9]*-files\.zip',d['download_file_name']),'INVALID_RECEIPT_NAMES')
    if 'opcache_revalidation' in r:
        require(r['opcache_revalidation'] in ('invalidated','not-cached-or-disabled'),'INVALID_OPCACHE_REVALIDATION')
        d['opcache_revalidation']=r['opcache_revalidation']
    for k in ('chromium_version','playwright_version'):
        if k in r:
            require(isinstance(r[k],str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,4}',r[k]), 'INVALID_BROWSER_VERSION')
            d[k]=r[k]
    return d


# The old raw diagnostics are not interchangeable. Each required projection
# below identifies the existing producer and the concrete property it proves.
LEGACY_CASES = {
    "same-session replay": (422,"HTML","STALE"),
    "forged count": (422,"HTML","INVALID_RECENT"),
    "different valid count": (422,"HTML","STALE"),
    "forged token": (422,"HTML","STALE"),
    "bad nonce": (403,"HTML","INVALID_DOWNLOAD"),
    "checked-row conflict": (422,"HTML","INVALID_RECENT"),
    "filter conflict": (422,"HTML","INVALID_RECENT"),
    "ALL conflict": (422,"HTML","INVALID_RECENT"),
    "reverse mode conflict": (400,"HTML","AMBIGUOUS"),
    "out of range": (422,"JSON_ERROR","INVALID_RECENT"),
    "GET download": (405,"HTML","POST_REQUIRED"),
    "unauthenticated preview": (400,"AJAX_ZERO","AJAX_ZERO"),
    "signed-in without Entry permission": (422,"JSON_ERROR","INVALID_DOWNLOAD"),
    "viewer uses another session preview": (422,"HTML","STALE"),
    "denied uses another session preview": (403,"HTML","NOT_AUTHORIZED"),
    "other form with its own nonce": (422,"HTML","STALE"),
    "expired preview": (422,"HTML","STALE"),
    "changed status": (422,"HTML","STALE"),
    "short-selection": (422,"JSON_ERROR","INCOMPLETE_SELECTION"),
    "meta-read": (422,"JSON_ERROR","INCOMPLETE_SELECTION"),
    "memory": (422,"JSON_ERROR","RESOURCE_LIMIT"),
    "same-size source changed before ZIP": (422,"HTML","STALE"),
    "same-size source changed after ZIP": (422,"HTML","PREPARE_STALE"),
    "missing source": (422,"JSON_ERROR","MISSING_UPLOAD"),
    "committed file-free members": (422,"HTML","STALE"),
}
NATIVE_SCENARIOS = ('single','shared','multiple','collision_attempt','sanitized_equal','multi_entry_files','custom_folder_mixed','host_folder_collision','independent_form_a','independent_form_b','default_equal_entries','default_equal_within_entry','entry_folder_equal_entries','entry_folder_equal_within_entry','shared_sanitized_upload_collision','entry_folder_mixed_multi','host-only','host-only-default_equal_entries','host-only-entry_folder_equal_entries')
ORACLE_CASES = frozenset('POSITIVE_ALL POSITIVE_ALL_O NC01_missing_occurrence NC02_bad_plan_matches_bad_zip NC03_missing_eligible_entry NC04_same_source_multiplicity_loss NC05_correct_count_wrong_name NC06_same_size_corruption NC07_outside_root_source NC05_wrong_form_identity NC07_invalid_zip NC07_malformed_evidence NC07_evidence_digest_mismatch NC09_optimized_validator NC10_no_subject NC10_skipped_occurrence_checks NC04_same_name_positive NC04_same_name_loss'.split())
BINDING_CASES = frozenset('F01-P1_LOCAL_POSITIVE F01-P2_CI_LIKE_LOCAL_POSITIVE F01-N1_CI_LIKE_SYNTHETIC_CANNOT_AUTHENTICATE F01-N2_AUTHENTIC_MISSING_RUNNER F01-N3_AUTHENTIC_MISMATCHED_HEAD F01-N3b_AUTHENTIC_MISSING_RUN F02-P1_TRUSTED_ROOT_MATCH F02-P2_SAME_SOURCE_MULTIPLICITY F02-N1_OUTSIDE_TRUSTED_ROOT F02-N2_SELF_AUTHORIZING_ROOT F02-N3_UNRESOLVED_TRUSTED_ROOT F03-P1_RECEIPT_COMPONENT_POSITIVE F03-N1_MISSING_RECEIPT F03-N2_WRONG_CASE F03-N3_WRONG_DIGEST F03-N4_WRONG_SIZE F03-N5_STALE_RUN F03-N5b_STALE_HEAD F03-N6_SYNTHETIC_RECEIPT_NOT_PROMOTED'.split())

def case_results(rows, cases, id_key, status_key):
    require(type(rows) is list and len(rows)==len(cases) and {r[id_key] for r in rows}==cases,'COMPONENT_CASE_SET_MISMATCH')
    require(all(r[status_key]=='PASS' for r in rows),'COMPONENT_CONTROL_FAILED')
    out=[]
    for r in rows:
        item={'case':r[id_key],'status':r[status_key]}
        case=r[id_key]
        if cases == ORACLE_CASES:
            if case=='NC04_same_name_positive':
                observed=r.get('observed')
                require('exit' not in r and type(observed) is dict and all(type(observed.get(k)) is int and observed[k]==2 for k in ('observed_members','expected_entries_with_files','expected_occurrences')) and observed.get('observable_identity_limit') is True and isinstance(observed.get('archive_sha256'),str) and HEX.fullmatch(observed['archive_sha256']), 'COMPONENT_DIRECT_COMPARATOR_MISMATCH')
                item.update(observed={k:observed[k] for k in ('observed_members','expected_entries_with_files','expected_occurrences','observable_identity_limit','archive_sha256')})
            elif case=='NC04_same_name_loss':
                expected_extra={('same.txt',1,hashlib.sha256(b'z').hexdigest()):1}
                require('exit' not in r and r.get('observed')==f'OCCURRENCE_MISMATCH missing={{}} extra={expected_extra}', 'COMPONENT_DIRECT_COMPARATOR_MISMATCH')
                item.update(observed='OCCURRENCE_MISMATCH',extra_occurrences=1)
            else:
                expected='PASS' if case in ('POSITIVE_ALL','POSITIVE_ALL_O') else 'REJECT'
                require(r.get('expected')==expected and r.get('observed')==expected and type(r.get('exit')) is int and 0<=r['exit']<=255 and (r['exit']==0)==(expected=='PASS'),'COMPONENT_RESULT_MISMATCH')
                item.update(exit=r['exit'],expected=expected,observed=r['observed'])
        elif 'exit' in r:
            require(type(r['exit']) is int and 0<=r['exit']<=255 and r.get('expected') in ('PASS','REJECT') and r.get('observed')==r['expected'] and (r['exit']==0)==(r['expected']=='PASS'),'COMPONENT_RESULT_MISMATCH')
            item.update(exit=r['exit'],expected=r['expected'],observed=r['observed'])
        out.append(item)
    return out

def marker_report(raw, markers):
    lines=raw.splitlines(); result={}
    for marker in markers:
        count=lines.count(marker);require(count==1,'MISSING_OR_AMBIGUOUS_CONTROL_MARKER');result[marker]=True
    return result

def diagnostic_markers(locale, source):
    supplied=('confirmed','mixed','unknown','healthy')
    derived=('excluded','invalid','invalid_detail','truncated')
    return [f'PASS_DIAGNOSTIC_RENDER_{locale}_{key.upper()} {source} {source if key in supplied else "SYNTHETIC_DERIVED"}'
            for key in supplied+derived]

def old_event_head(r,key,event_head):
    require(r.get(key)==event_head and HEX40.fullmatch(event_head),'LEGACY_EVENT_HEAD_MISMATCH')

# The host observation and decision are retained separately, even on failure.
# Values are schema-specific; no response bodies, headers, cookie or nonce values.
HOST_CASE='unauthenticated ZIP'
HOST_ORIGIN='HOST_ROUTING_REJECTION_NO_NOPRIV_HANDLER'
HOST_PREDICATES={'wordpress':'6.8.3','php':'8.2.35','action':'gfbrc_flat_zip_download','request_path':'/wp-admin/admin-post.php','method':'POST','anonymous':True,'authenticated_handler':True,'nopriv_handler':False,'host_blob':'f880c41ac26a0cb35f28c9a1362eb5109886cf5a','die_handler_blob':'ac5650ec5df3c9c17d674d18a1effdf4154ada88','product_blob':'88d330e452e1306f8fadc7d0f7746fd04dab571a','origin':HOST_ORIGIN,'default_handler':True,'actual_status':400,'response_type':'HTML','response_reason':'WP_DEFAULT_EMPTY_DIE','delivery':'NO_PROTECTED_CONTENT','observation_stage':'HOST_RESPONSE_OBSERVED','playwright_version':'1.55.0'}
HR_MARKERS=['PASS_HR_N01_HTTP500_REJECTED','PASS_HR_N02_UNAUTHORIZED_DELIVERY_REJECTED','PASS_HR_N03_MISMATCHED_EVIDENCE_REJECTED','PASS_HR_N04_ARBITRARY_4XX_REJECTED','PASS_HR_N05_HOST_PRODUCT_DISTINCT','PASS_HR_COMPONENT_CONDITIONAL_ACTIVATION']
HOST_ID_KEYS={'repo','event','pr','head','tree','run','attempt','case_id'}
HOST_FILES=('host-preflight.json','host-activation.json','host-browser.json','recent-rejection-unauthenticated_ZIP.json')
def formal_binding(r,identity):
    event=identity.get('event');pr=identity.get('pr')
    valid=(event=='pull_request' and type(pr) is int and pr>0) or (event=='workflow_dispatch' and pr is None)
    return valid and 'pr' in r and type(r['pr']) is type(pr) and r['pr']==pr and r.get('event')==event and r.get('repo')==REPOSITORY and all(r.get(k)==identity[k] for k in ('head','tree','run','attempt'))

def host_identity(r,identity):
    bound(r,identity)
    require(formal_binding(r,identity) and r.get('case_id')==HOST_CASE,'HOST_RESPONSE_EVIDENCE_MISMATCH')
def host_observation(r,identity,phase):
    host_identity(r,identity)
    require(set(r)==HOST_ID_KEYS|set(HOST_PREDICATES)|{'phase','producer','request_id','chromium_version','response_bytes','response_sha256'},'HOST_RESPONSE_EVIDENCE_MISMATCH')
    require(r['phase']==phase and r['producer']=='installed-host-observer-and-playwright-http' and re.fullmatch(r'[a-f0-9]{32}',r['request_id'] or '') is not None,'HOST_RESPONSE_EVIDENCE_MISMATCH')
    require(r['action']=='gfbrc_flat_zip_download' and r['request_path']=='/wp-admin/admin-post.php' and r['method']=='POST','HOST_RESPONSE_EVIDENCE_MISMATCH')
    for k in ('wordpress','php','playwright_version','chromium_version'):
        require(r[k] is None or isinstance(r[k],str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}',r[k]) is not None,'HOST_RESPONSE_EVIDENCE_MISMATCH')
    for k in ('host_blob','die_handler_blob','product_blob','response_sha256'):
        require(r[k] is None or isinstance(r[k],str) and (HEX if k=='response_sha256' else HEX40).fullmatch(r[k]),'HOST_RESPONSE_EVIDENCE_MISMATCH')
    for k in ('anonymous','authenticated_handler','nopriv_handler','default_handler'):
        require(r[k] is None or type(r[k]) is bool,'HOST_RESPONSE_EVIDENCE_MISMATCH')
    require(r['actual_status'] is None or type(r['actual_status']) is int and 100<=r['actual_status']<=599,'HOST_RESPONSE_EVIDENCE_MISMATCH')
    require(type(r['response_bytes']) is int and 0<=r['response_bytes']<=2**31-1,'HOST_RESPONSE_EVIDENCE_MISMATCH')
    enums={'origin':('NOT_OBSERVED','OTHER_WP_DIE',HOST_ORIGIN),'response_type':('NOT_OBSERVED','HTML','OTHER','ARCHIVE_OR_ATTACHMENT'),'response_reason':('NOT_OBSERVED','WP_DEFAULT_EMPTY_DIE','OTHER_RESPONSE'),'delivery':('UNKNOWN','NO_PROTECTED_CONTENT','PROTECTED_CONTENT_DELIVERED'),'observation_stage':('REQUEST_NOT_COMPLETED','RESPONSE_CAPTURED','HOST_RESPONSE_OBSERVED')}
    require(all(r[k] in vals for k,vals in enums.items()),'HOST_RESPONSE_EVIDENCE_MISMATCH')
    return r

def host_decision(r,identity,browser=False):
    host_identity(r,identity)
    keys=HOST_ID_KEYS|{'producer','preflight_sha256','ok','kind','expected_status','expected_origin'}
    if browser:keys|={'browser_sha256','activation_sha256'}
    require(set(r)==keys and r['producer']==('host-browser-gate' if browser else 'host-activation-gate'),'HOST_RESPONSE_EVIDENCE_MISMATCH')
    require(r['expected_status']==400 and r['expected_origin']==HOST_ORIGIN and type(r['ok']) is bool and r['kind'] in (HOST_ORIGIN,'HOST_CONFIRMATION_REQUIRED','HOST_CONFIRMATION_FAILURE','HOST_CONTRACT_CONTRADICTION','RESPONSE_EVIDENCE_MISMATCH','SUCCESSFUL_UNAUTHORIZED_DELIVERY','UNEXPECTED_HTTP_500'),'HOST_RESPONSE_EVIDENCE_MISMATCH')
    require(all(isinstance(r[k],str) and HEX.fullmatch(r[k]) for k in keys if k.endswith('_sha256')),'HOST_RESPONSE_EVIDENCE_MISMATCH')
    return r

def host_matches(r):
    return all(r[k]==v and type(r[k]) is type(v) for k,v in HOST_PREDICATES.items()) and 0<r['response_bytes']<=16384 and r['response_sha256'] is not None and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+',r['chromium_version'] or '') is not None

# NC08 observations have a closed publication schema, on success *or* failure.
# Proof is separately checked against provider identity, both fixture subjects,
# the actual installed instrumentation and the source-backed response contract.
NC08_PHASES=('earlier','baseline','fault')
NC08_MSG={'EN':'Invalid Recent N request','FA':'درخواست دانلود ورودی‌های اخیر معتبر نیست.'}
NC08_KINDS=frozenset(('EXPECTED_PRODUCT_REJECTION','NC08_INTENTIONAL_HTTP_500','NC08_BASELINE_STATE_MISMATCH','NC08_PROTECTED_CONTENT_DELIVERED','NC08_BASELINE_STATUS_MISMATCH','NC08_BASELINE_RESPONSE_TYPE_MISMATCH','NC08_BASELINE_LOCALE_MISMATCH','NC08_UNEXPECTED_FAILURE','NC08_BASELINE_EXPECTED_MESSAGE_MISMATCH','NC08_BASELINE_OTHER_INVALID_RESPONSE'))
NC08_MARKERS=('PASS_NC08_P01','PASS_NC08_N01','PASS_NC08_N02','PASS_NC08_N03','PASS_NC08_N04','PASS_NC08_N05','PASS_NC08_N06','PASS_NC08_N07','PASS_NC08_N08','PASS_NC08_N09','PASS_NC08_N10','PASS_OR_P01','PASS_OR_N01','PASS_OR_N02','PASS_OR_N03','PASS_OR_N04','PASS_OR_P02','PASS_OR_N05','PASS_OR_N06','PASS_OR_N07','PASS_OR_N08')
NC08_IDS={'repo','event','pr','head','tree','run','attempt'}
NC08_OBSERVATION_KEYS=NC08_IDS|set('control case_id phase producer evidence_class request_id form action request_path request_count expected_status phase_expected_status expected_kind chromium_version playwright_version actual_status response_type message_class delivery response_bytes response_sha256 observer_bound state_ok request_ok actor_ok actor_authenticated actor_identity_ok actor_session_ok actor_form_capability actor_full_access nonce_ok handler_ok lab_state_ok product_blob instrumentation_sha256 effective_locale site_locale user_locale runtime_locale translation_class injected legacy_kind kind status'.split())

def nc08_observation(r,identity,phase):
    bound(r,identity)
    require(set(r)==NC08_OBSERVATION_KEYS and formal_binding(r,identity),'NC08_EVIDENCE_MISMATCH')
    require(r['control']=='NC08' and r['case_id']=='NC08_OUT_OF_RANGE' and r['producer']=='nc08-playwright-http-observer' and r['evidence_class']=='ACTUAL_CI_BROWSER_HTTP' and r['phase']==phase and phase in NC08_PHASES,'NC08_EVIDENCE_MISMATCH')
    require(isinstance(r['request_id'],str) and re.fullmatch(r'[a-f0-9]{32}',r['request_id']) and type(r['form']) is int and 0<r['form']<=5_000_000 and r['action']=='gfbrc_recent_prepare' and r['request_path']=='/wp-admin/admin-ajax.php' and type(r['request_count']) is int and r['request_count']==501 and type(r['expected_status']) is int and r['expected_status']==422 and type(r['phase_expected_status']) is int and r['phase_expected_status']==(500 if phase=='fault' else 422) and r['expected_kind']==('NC08_INTENTIONAL_HTTP_500' if phase=='fault' else 'EXPECTED_PRODUCT_REJECTION'),'NC08_EVIDENCE_MISMATCH')
    require(isinstance(r['chromium_version'],str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}',r['chromium_version']) and r['playwright_version']=='1.55.0','NC08_EVIDENCE_MISMATCH')
    require(type(r['actual_status']) is int and (r['actual_status']==0 or 100<=r['actual_status']<=599) and type(r['response_bytes']) is int and 0<=r['response_bytes']<=2**31-1,'NC08_EVIDENCE_MISMATCH')
    for k,pattern in [('response_sha256',HEX),('product_blob',HEX40),('instrumentation_sha256',HEX)]:
        require(r[k] is None or isinstance(r[k],str) and pattern.fullmatch(r[k]),'NC08_EVIDENCE_MISMATCH')
    require(all(type(r[k]) is bool for k in ('observer_bound','state_ok','injected','request_ok','actor_ok','nonce_ok','handler_ok','lab_state_ok')),'NC08_EVIDENCE_MISMATCH')
    require(all(r[k] is None or type(r[k]) is bool for k in ('actor_authenticated','actor_identity_ok','actor_session_ok','actor_form_capability','actor_full_access')),'NC08_EVIDENCE_MISMATCH')
    require(all(r[k] in ('en_US','fa_IR','OTHER') for k in ('effective_locale','site_locale','user_locale','runtime_locale')),'NC08_EVIDENCE_MISMATCH')
    require(r['translation_class'] in ('NONE','EN','FA','OTHER','LOCALE_CHANGED') and r['message_class'] in ('EN','FA','OTHER') and r['response_type'] in ('NOT_OBSERVED','JSON_ERROR','INVALID_JSON_ERROR','ARCHIVE_OR_ATTACHMENT','HTML','TEXT','OTHER') and r['delivery'] in ('UNKNOWN','NO_PROTECTED_CONTENT','PROTECTED_CONTENT_DELIVERED') and r['legacy_kind'] in ('NOT_OBSERVED','EXPECTED_PRODUCT_REJECTION','UNEXPECTED_REJECTION','UNEXPECTED_HTTP_500','INVALID_TEST_SETUP') and r['kind'] in NC08_KINDS and r['status'] in ('PASS','FAIL'),'NC08_EVIDENCE_MISMATCH')
    return r

def nc08_result(r,identity):
    bound(r,identity)
    keys=NC08_IDS|set('control evidence_class status baseline_status injected_status kind expected_status earlier_sha256 baseline_sha256 fault_sha256 baseline_locale correction'.split())
    require(set(r)==keys and formal_binding(r,identity),'NC08_EVIDENCE_MISMATCH')
    require(r['control']=='NC08' and r['evidence_class']=='ACTUAL_CI_BROWSER_HTTP' and r['status']=='PASS_EXPECTED_CLASSIFICATION' and r['kind']=='UNEXPECTED_HTTP_500' and r['baseline_status']==r['expected_status']==422 and r['injected_status']==500,'NC08_EVIDENCE_MISMATCH')
    require(all(isinstance(r[k],str) and HEX.fullmatch(r[k]) for k in ('earlier_sha256','baseline_sha256','fault_sha256')) and r['baseline_locale'] in ('en_US','fa_IR') and r['correction']==('SOURCE_LOCALE_CONDITIONAL' if r['baseline_locale']=='fa_IR' else 'NONE'),'NC08_EVIDENCE_MISMATCH')
    return r

def nc08_verify(observations,result,identity,earlier_form,nc02_form,instrumentation_sha,hashes):
    nc08_result(result,identity)
    require(set(observations)==set(NC08_PHASES) and set(hashes)==set(NC08_PHASES) and isinstance(instrumentation_sha,str) and HEX.fullmatch(instrumentation_sha),'NC08_EVIDENCE_MISMATCH')
    for phase in NC08_PHASES:
        r=nc08_observation(observations[phase],identity,phase)
        require(r['form']==(earlier_form if phase=='earlier' else nc02_form) and r['observer_bound'] and r['state_ok'] and all(r[k] for k in ('request_ok','actor_ok','nonce_ok','handler_ok','lab_state_ok')) and r['product_blob']==NC02.SOURCE_BLOB and r['instrumentation_sha256']==(None if phase=='earlier' else instrumentation_sha),'NC08_EVIDENCE_MISMATCH')
        require(all(r[k] is True for k in ('actor_authenticated','actor_identity_ok','actor_session_ok')) and any(r[k] is True for k in ('actor_form_capability','actor_full_access')),'NC08_EVIDENCE_MISMATCH')
        require(r['status']=='PASS' and r['actual_status']==(500 if phase=='fault' else 422) and r['kind']==('NC08_INTENTIONAL_HTTP_500' if phase=='fault' else 'EXPECTED_PRODUCT_REJECTION') and r['response_type']=='JSON_ERROR' and r['delivery']=='NO_PROTECTED_CONTENT','NC08_EVIDENCE_MISMATCH')
        require(r['effective_locale'] in ('en_US','fa_IR') and r['effective_locale']==r['user_locale'] and r['site_locale'] in ('en_US','fa_IR') and r['runtime_locale'] in ('en_US','fa_IR') and (phase!='earlier' or r['effective_locale']=='en_US'),'NC08_EVIDENCE_MISMATCH')
        want='EN' if phase=='fault' or r['effective_locale']=='en_US' else 'FA'
        require(r['message_class']==want and r['translation_class']==('NONE' if phase=='fault' else want) and r['injected'] is (phase=='fault') and r['legacy_kind']==('UNEXPECTED_HTTP_500' if phase=='fault' else 'EXPECTED_PRODUCT_REJECTION' if want=='EN' else 'UNEXPECTED_REJECTION'),'NC08_EVIDENCE_MISMATCH')
        # Only the exact two source-derived error envelopes can have a successful digest.
        known=[json.dumps({'success':False,'data':{'message':NC08_MSG[want]}},ensure_ascii=a,separators=(',',':')).encode() for a in (True,False)]
        require(any(r['response_sha256']==sha(b) and r['response_bytes']==len(b) for b in known) and result[phase+'_sha256']==hashes[phase],'NC08_EVIDENCE_MISMATCH')
    early,base,fault=(observations[p] for p in NC08_PHASES)
    require(len({r['request_id'] for r in observations.values()})==3 and len({r['chromium_version'] for r in observations.values()})==1 and all(base[k]==fault[k] for k in ('effective_locale','site_locale','user_locale','runtime_locale')) and result['baseline_locale']==base['effective_locale'],'NC08_EVIDENCE_MISMATCH')

def projection_specs(identity, event_head):
    """Explicit current preservation producers; never publish their free text."""
    specs={}
    def add(name,producer,fn):specs[name]=(producer,fn)
    def js(raw):return json.loads(raw)
    def script(raw):
        r=js(raw);old_event_head(r,'head',event_head); a=r['summary']
        d=fields_required(a,['script_count','html_as_script','http_failed_scripts','pageerror_count','exceptions_with_urls'])
        require(d['script_count']>0 and not any(d[k] for k in ('html_as_script','http_failed_scripts','pageerror_count')) and a['new_controls_present'] is True and r['failures']==[],'NATIVE_SCRIPT_FIDELITY_FAILED')
        return {**d,'new_controls_present':True,'event_head':event_head}
    add('reports/native-script-fidelity.json','script-fidelity.cjs',script)
    def status(raw):
        r=js(raw);old_event_head(r,'run_head',event_head)
        require(r['production_source_restored'] is True and r['package_unchanged'] is True and r['diagnostics']==[],'QF_STATUS_RESTORATION_FAILED')
        cases=r['modes']['candidate'];require(set(cases)=={'before','during','after'},'QF_STATUS_CASES_MISSING');rows={}
        expected={'before':'PRE_FINAL_VALIDATION_REJECTED','during':'PRODUCTION_LOCK_BLOCKED_WRITER_UNTIL_AFTER_ACK_COMMIT','after':'POST_COMMIT_STATUS_MUTATION_CREATION_ONLY'}
        for k,v in cases.items():
            final=v['final'];require(v['outcome']==expected[k] and v['ack']['success'] is (k!='before') and final['db_status']==final['gfapi_status']=='spam' and final['rev']==(0 if k=='before' else 1) and final['new_ids']==[],'QF_STATUS_CASE_FAILED')
            if k=='during':require(v['writer_blocked_before_release'] is True and v['paused']['db_status']=='active','QF_STATUS_LOCK_FAILED')
            if k=='after':require(v['at_commit']['db_status']=='active','QF_STATUS_CUTOFF_FAILED')
            rows[k]={'outcome':expected[k],'ack_success':v['ack']['success'],'final_status':'spam','rev':final['rev'],'new_count':len(final['new_ids'])}
            if k=='during': rows[k]['writer_blocked_before_release']=True
        return {'event_head':event_head,'production_source_restored':True,'package_unchanged':True,'cases':rows}
    add('reports/qf-status-ack-cutoff.json','qf-status-race.py',status)
    def meta(raw):
        r=js(raw);old_event_head(r,'head',event_head);require(r['schema']['engine']=='InnoDB' and set(r['cases'])=={'existing','absent'},'QF_META_SCHEMA_MISMATCH');rows={}
        for k,v in r['cases'].items():
            op='UPDATE' if k=='existing' else 'INSERT';require(v['blocked_before_release'] is True and v['before']['value']==v['during']['value'] and v['after']['value']==v['writer']['after'] and any(op in q.upper() for q in v['writer']['queries']),'QF_META_CONTROL_FAILED')
            rows[k]={'blocked_before_release':True,'before_equal_during':True,'after_equal_writer':True,'operation':op}
        return {'event_head':event_head,'engine':'InnoDB','cases':rows}
    add('reports/qf-meta-lock-results.json','qf-meta-lock.py',meta)
    def runtime(raw):
        r=js(raw);old_event_head(r,'head',event_head);require(r['installed_source_restored'] is True and r['archive_source_unmodified'] is True and r['errors']==[],'QF_RUNTIME_RESTORATION_FAILED')
        cases=r['qf02'];require(set(cases)=={a+'_'+b for a in ('file','zero') for b in ('pre','during','post')},'QF_RUNTIME_CASES_MISSING');rows={}
        expected={'pre':'PRE_ACK_MUTATION_REJECTED','during':'REPAIRED_DURING_ACK_MUTATION_REJECTED_NO_COVERAGE','post':'POST_COMMIT_MUTATION_DOES_NOT_REQUEUE_CREATION_ONLY_ENTRY'}
        for k,v in cases.items():
            phase=k.split('_')[-1];f=v['final'];post=phase=='post';require(v['outcome']==expected[phase] and f['ack']['success'] is post and f['rev']==int(post) and f['covered']==([[f['entry'],f['entry']]] if post else []) and f['next_new']==([] if post else [f['entry']]),'QF_RUNTIME_CASE_FAILED')
            rows[k]={'outcome':expected[phase],'rev':f['rev'],'ack_success':post,'covered_count':len(f['covered']),'new_count':len(f['next_new'])}
        q=r['qf01'];require(q['restored_engines'] is True and q['innodb']['observation']=='INNODB_SNAPSHOT_RETAINS_PRE_MUTATION_ACTIVE_ID' and q['myisam']['entry_engine']=='MyISAM' and q['myisam']['options_engine']=='InnoDB','QF_ENGINE_CONTROL_FAILED')
        for k in ('guard','idle','concurrent'):
            require(any(x in q['myisam'][k]['rejection'] for x in ('transactional Gravity Forms','ذخیره‌سازی تراکنشی')),'QF_ENGINE_REJECTION_MISMATCH')
        return {'event_head':event_head,'source_restored':True,'archive_source_unmodified':True,'restored_engines':True,'innodb_snapshot_retained':True,'myisam_rejections':['guard','idle','concurrent'],'cases':rows}
    add('reports/qf-runtime-results.json','qf-runtime.py',runtime)
    def packages(raw):
        lines=raw.splitlines()
        gf='GF fixture: GPP fd661f562e52b68542ea12126842709ea8916114 / 3.1.1.1 / 542f56ae0747f3661d1474996527298027db3fb8ed3e6469a6391aaabf61069b'
        host_blob='77df109a1ad6d74c019f37bd419d178cae64d9e5'
        required=[f"Source: {identity['head']}",gf,
                  'Bulk Download distribution: https://downloads.wordpress.org/plugin/bulk-download-for-gravity-forms.4.2.0.zip',
                  'Installed BulkDownload.php upstream Git blob: '+host_blob]
        require(all(lines.count(x)==1 for x in required),'PACKAGE_IDENTITY_MISMATCH')
        def one(prefix):
            found=[line[len(prefix):] for line in lines if line.startswith(prefix)]
            require(len(found)==1,'PACKAGE_IDENTITY_MISMATCH')
            return found[0]
        archive_sha=one('Bulk Download ZIP sha256: ')
        size=one('Bulk Download ZIP bytes: ')
        host_sha=one('Installed BulkDownload.php sha256: ')
        require(HEX.fullmatch(archive_sha) and re.fullmatch(r'[1-9][0-9]{0,7}',size)
                and int(size)<=8*1024*1024 and HEX.fullmatch(host_sha),'PACKAGE_IDENTITY_MISMATCH')
        receipt=json.loads(one('Bulk Download content admission: '))
        contract_raw=(Path(__file__).resolve().parents[2]/'scripts/release/bdfgf-4.2.0.json').read_bytes()
        contract=json.loads(contract_raw)
        prefix='bulk-download-for-gravity-forms/'
        expected={prefix+name:hashes for name,hashes in contract['files'].items()}
        require(isinstance(receipt,dict) and set(receipt)=={'status','archive_sha256','archive_bytes','contract_sha256','repack_sha256','files'}
                and receipt['status']=='BDFGF_CONTENT_ADMITTED' and receipt['archive_sha256']==archive_sha
                and type(receipt['archive_bytes']) is int and receipt['archive_bytes']==int(size)
                and receipt['contract_sha256']==sha(contract_raw)
                and isinstance(receipt['repack_sha256'],str) and HEX.fullmatch(receipt['repack_sha256'])
                and receipt['repack_sha256']!=archive_sha,'PACKAGE_IDENTITY_MISMATCH')
        actual=receipt['files']
        require(isinstance(actual,dict) and set(actual)==set(expected) and len(expected)==37
                and all(isinstance(actual[name],str) and actual[name] in expected[name] for name in expected)
                and host_sha==actual[prefix+'lib/Actions/BulkDownload.php'],'PACKAGE_IDENTITY_MISMATCH')
        return {'head':identity['head'],'gravity_forms_version':'3.1.1.1','gravity_forms_sha256':gf.split()[-1],
                'bulk_version':'4.2.0','bulk_sha256':archive_sha,'bulk_bytes':int(size),
                'bulk_source_git_blob':host_blob,'bulk_source_sha256':host_sha,
                'bulk_contract_sha256':receipt['contract_sha256'],'bulk_repack_sha256':receipt['repack_sha256'],
                'bulk_member_hashes':actual}
    add('reports/package-identities.txt','native-zip-integration.yml package acquisition',packages)
    add('reports/recent-browser.txt','recent-browser.cjs',lambda raw:marker_report(raw,['PASS_RECENT_DELAYED_COMMIT_AND_BACKDATED_ID_ORDER','PASS_RECENT_EXACT_NEW_COVERAGE_PENDING_ACK_AND_SETTINGS_NON_MUTATION','PASS_FILTERED_NEW_501_LIMIT_WITHOUT_COVERAGE_ADVANCE','PASS_COMBINED_NATIVE_NEW_RECENT_NEW_INTENT_AND_INDEPENDENT_ZIP_STATE']))
    def zeros(raw):
        markers=['PASS_RECENT_ZERO_CASE '+phase+' '+case+' '+counts for phase in ('baseline','diagnostic') for case,counts in [('A','[50,0,0,0]'),('B','[50,0,0,0]'),('D','[50,1,0,1]')]]
        return marker_report(raw,markers+['PASS_RECENT_ZERO_AUTHENTIC_BASELINE_DIAGNOSTIC_AND_RESTORATION','PASS_EMPTY_FORM_NEW_INITIAL_REVIEW_AND_ALL_AVAILABLE'])
    add('reports/recent-zero-browser.txt','recent-zero-browser.cjs',zeros)
    add('private-step-logs/independent_zip.log','new-form-upload-browser.cjs diagnostic response replay',
        lambda raw:marker_report(raw,diagnostic_markers('en_US','GF_EVALUATOR_REPLAY')))
    add('private-step-logs/settings.log','new-ack-localization.cjs synthetic response replays',
        lambda raw:marker_report(raw,[marker for locale in ('en_US','fa_IR')
            for marker in diagnostic_markers(locale,'SYNTHETIC_REPLAY')+
            [f'PASS_PREPARE_STATE_REPLAY_{locale}_{key}' for key in ('INITIAL_WITHOUT_OP','LATER_EMPTY_WITH_OP')]]))
    def cache(raw):
        rows=[json.loads(s) for s in raw.splitlines()];require(len(rows)==3 and sorted(r['ids'] for r in rows)==[0,0,1] and len({r['form'] for r in rows})==3,'ZERO_CACHE_CONTROL_MISMATCH')
        out=[]
        for r in rows:
            require(type(r['defined']) is bool and r['type'] in ('array','undefined','null','bool','int','string','float') and (r['items'] is None or type(r['items']) is int and 0<=r['items']<=100000),'INVALID_CACHE_SCHEMA')
            out.append({**fields_required(r,['form','ids']),'defined':r['defined'],'type':r['type'],'items':r['items']})
        return out
    add('recent-zero-cache.jsonl','recent-zero-instrument.py',cache)
    add('local-oracle-tests/local-results.json','recent-oracle-local-tests.py',lambda raw:case_results(js(raw),ORACLE_CASES,'id','check'))
    add('binding-tests/a02-binding-results.json','recent-oracle-binding-local-tests.py',lambda raw:case_results(js(raw),BINDING_CASES,'case','result'))
    add('reports/recent-rejection-local-tests.txt','recent-rejection-local-tests.cjs',lambda raw:marker_report(raw,['PASS_LOCAL_REJECTION_CLASSIFICATION 126 source-backed-contract-test-evaluations']+HR_MARKERS+list(NC08_MARKERS)+['PASS_FORMAL_EVENT_BINDING_COMPONENT','PASS_ORDINARY_SEMANTIC_COMPONENT']))
    add('reports/recent-producer-isolated-test.txt','recent-evidence-isolated-test.php',lambda raw:marker_report(raw,['PASS_ISOLATED_PHP_ORACLE_PRODUCER same_url_slots=2 form_identity=verified deleted=1 empty=1 serialization=verified']))
    for label,(status_code,shape,message_class) in LEGACY_CASES.items():
        def reject(raw,label=label,status_code=status_code,shape=shape,message_class=message_class):
            r=js(raw)
            require(formal_binding(r,identity) and r.get('case_id')==label,'REJECTION_CASE_BINDING_MISMATCH')
            keys=NC08_IDS|{'case_id','producer','route','actual_status','response_type','message_class','delivery','response_bytes','response_sha256','ok','kind'}
            require(set(r)==keys and r['producer']=='recent-browser-http-observation','REJECTION_REASON_MISMATCH')
            require(r['ok'] is True and r['kind']=='EXPECTED_PRODUCT_REJECTION' and type(r['actual_status']) is int and r['actual_status']==status_code,'REJECTION_STATUS_MISMATCH')
            route='/wp-admin/admin-post.php' if shape=='HTML' else '/wp-admin/admin-ajax.php'
            require(r['route']==route and r['response_type']==shape and r['message_class']==message_class and r['delivery']=='NO_PROTECTED_CONTENT' and type(r['response_bytes']) is int and 0<r['response_bytes']<=16384 and isinstance(r['response_sha256'],str) and HEX.fullmatch(r['response_sha256']),'REJECTION_REASON_MISMATCH')
            return r
        add('reports/recent-rejection-'+re.sub(r'[^a-zA-Z0-9_-]+','_',label)+'.json','recent-browser.cjs',reject)
    for label in NATIVE_SCENARIOS:
        def native(raw,label=label):
            r=js(raw);expected_label='host_folder_collision' if label=='host-only' else label.removeprefix('host-only-');require(r['scenario']==expected_label,'NATIVE_SCENARIO_MISMATCH')
            d=fields_required(r,['count','required_source_count','archive_sha256']);require(type(r['diagnostic_only']) is bool and type(r['negative_wrong_checksum_rejected']) is bool,'INVALID_NATIVE_SCHEMA')
            diagnostic=expected_label in ('host_folder_collision','default_equal_within_entry','entry_folder_equal_within_entry','shared_sanitized_upload_collision')
            require(r['diagnostic_only'] is diagnostic,'NATIVE_DIAGNOSTIC_CLASS_MISMATCH')
            require((r['state']=='NATIVE_ZIP_INTEGRITY_VIOLATION_OBSERVED' and r['diagnostic_only'] and d['count']==1 and d['required_source_count']==2) or (r['state']=='PASS_NATIVE_ZIP' and not r['diagnostic_only'] and r['negative_wrong_checksum_rejected'] and d['count']==d['required_source_count']>0),'NATIVE_ASSERTION_FAILED')
            # Preserve exact synthetic names and digests from the source-backed fixture.
            members=r['members'];require(type(members) is dict and len(members)==d['count'] and all(re.fullmatch(r'(?:(?:[1-9][0-9]*|shared(?:-[1-9][0-9]*)?)/)?(?:d125(?:-[1-9][0-9]*(?:-[1-9][0-9]*)?)?|dAB(?:-[1-9][0-9]*)?|same|ab|folder-original|unchanged-two)\.jpg',name) and HEX.fullmatch(h) for name,h in members.items()),'UNSAFE_NATIVE_MEMBER')
            return {**d,'scenario':label,'state':r['state'],'diagnostic_only':r['diagnostic_only'],'negative_wrong_checksum_rejected':r['negative_wrong_checksum_rejected'],'members':members}
        add('reports/'+label+'.json','tests/integration/assert-zip.php',native)
    return specs

def provider_identity():
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')==REPOSITORY,'CI_CONTEXT_REQUIRED')
    identity={'head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(), 'tree':subprocess.check_output(['git','rev-parse','HEAD^{tree}'],text=True).strip(), 'run':os.environ['GITHUB_RUN_ID'], 'attempt':os.environ['GITHUB_RUN_ATTEMPT']}
    safe_fields(identity,['head','tree','run','attempt'])
    event=os.environ.get('GITHUB_EVENT_NAME'); event_head=os.environ.get('GITHUB_SHA','')
    require(event in ('pull_request','workflow_dispatch') and HEX40.fullmatch(event_head) and os.environ.get('GITHUB_WORKFLOW')=='Native WordPress ZIP qualification' and os.environ.get('GITHUB_JOB')=='authentic-zip' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('RUNNER_ARCH')=='X64','CI_PROVIDER_IDENTITY_MISMATCH')
    recent_path='includes/class-recent_download.php'
    require(subprocess.check_output(['git','rev-parse','HEAD:'+recent_path],text=True).strip()=='aa4e70c6c3b652d0a95d5fb96ee99ef6fbe6e0d3','NC02_SOURCE_BLOB_MISMATCH')
    identity['production_recent_sha256']=sha(subprocess.check_output(['git','show','HEAD:'+recent_path]))
    identity.update(repository=REPOSITORY,base=BASE,accepted_a02=ANCESTOR,event=event,event_head=event_head,workflow='Native WordPress ZIP qualification',job='authentic-zip',runner_os='Linux',runner_arch='X64')
    event_record=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    if event=='pull_request':
        pr=event_record['number']; pull=event_record['pull_request']
        require(type(pr) is int and pr>0 and pull['head']['sha']==identity['head'] and pull['head']['repo']['full_name']==REPOSITORY and pull['base']['repo']['full_name']==REPOSITORY and pull['base']['ref']=='main','CI_PROVIDER_IDENTITY_MISMATCH')
        identity['pr']=pr
    else:
        require(event_head==identity['head'] and os.environ.get('GITHUB_REF','').startswith('refs/heads/') and event_record['repository']['full_name']==REPOSITORY,'CI_PROVIDER_IDENTITY_MISMATCH')
        identity['pr']=None
    return identity


def browser_failure_locations(raw):
    """Optional diagnostic: fixed test identifiers and stack coordinates only."""
    paths = (
        'tests/production-candidate/browser.cjs',
        'tests/production-candidate/intent-choice.cjs',
        'tests/production-candidate/new-browser.cjs',
        'tests/production-candidate/diagnostic-render-controls.cjs',
        'tests/qualification/new-form-upload-browser.cjs',
    )
    # Accept only ordinary Node stack frames for these checked-in tests.
    # Never copy messages, paths, URLs, captured DOM, response bodies or values.
    pattern = re.compile(r'^\s+at (?:[^\r\n()]{1,160} \()?'
                         r'(?:/[^ \r\n():]{1,512}/)?(' +
                         '|'.join(re.escape(name) for name in paths) +
                         r'):([1-9][0-9]{0,5}):([1-9][0-9]{0,4})\)?$')
    locations = []
    for line in raw.splitlines():
        match = pattern.fullmatch(line)
        if match:
            row = {'test': match[1], 'line': int(match[2]), 'column': int(match[3])}
            if row not in locations:
                locations.append(row)
                if len(locations) == 12:
                    break
    return locations

def execution_report(identity, outcomes):
    require(type(outcomes) is dict and set(outcomes)==set(STEP_IDS),'MISSING_PROVIDER_STEP_OUTCOMES')
    require(all(v in ('success','failure','skipped','cancelled','') for v in outcomes.values()),'INVALID_PROVIDER_STEP_OUTCOME')
    return {'producer':'GitHub Actions steps outcome context','identity':identity,'outcomes':outcomes,'failed_or_unexecuted':[k for k in STEP_IDS if outcomes[k]!='success']}


def derived_witness(result,expected,ids):
    required={(r['member_name'],r['size'],r['sha256']):r for r in expected}
    target=(expected[-1]['member_name'],expected[-1]['size'],expected[-1]['sha256'])
    for row in result['results']:
        case=row['case'];control=row['control']
        if control in ('NC01','NC03','NC04','NC05','NC06'):
            diff=row['differences']; missing=diff['missing'];extra=diff['extra']
            require(len(missing)==1 and missing[0]['count']==1,'DERIVED_OCCURRENCE_WITNESS_MISMATCH')
            a=(missing[0]['name'],missing[0]['size'],missing[0]['sha256']);require(a in required,'DERIVED_OCCURRENCE_WITNESS_MISMATCH')
            if control in ('NC01','NC05','NC06'):require(a==target,'DERIVED_TARGET_MISMATCH')
            if control in ('NC01','NC03','NC04'):require(extra==[],'DERIVED_OMISSION_MISMATCH')
            if control=='NC03':require(row['detail']['expected_ids']==ids and required[a]['entry_id']==row['detail']['missing_entry'] and sum(r['entry_id']==required[a]['entry_id'] for r in expected)==1,'DERIVED_ENTRY_WINDOW_MISMATCH')
            if control=='NC04':require(row['detail']=={'missing_occurrence':a[0],'source_sha256':a[2]} and sum(r['source_path']==required[a]['source_path'] for r in expected)>1,'DERIVED_DUPLICATE_WITNESS_MISMATCH')
            if control in ('NC05','NC06'):
                require(len(extra)==1 and extra[0]['count']==1 and extra[0]['size']==a[1],'DERIVED_SUBSTITUTION_MISMATCH')
                if control=='NC05':require(extra[0]['name']=='nc05-substitution.txt' and extra[0]['sha256']==a[2],'DERIVED_SUBSTITUTION_MISMATCH')
                else:
                    source=Path(required[a]['source_path']).read_bytes(); altered=bytes([source[0]^1])+source[1:]
                    require(extra[0]['name']==a[0] and extra[0]['sha256']==sha(altered)!=a[2],'DERIVED_SAME_SIZE_CORRUPTION_MISMATCH')
            require(row.get('subject_bytes',0)>0 and HEX.fullmatch(row.get('subject_sha256','')),'DERIVED_SUBJECT_IDENTITY_MISSING')
        elif control=='NC10':require('subject_sha256' not in row and 'subject_bytes' not in row,'DERIVED_UNEXECUTED_SUBJECT_MISMATCH')
        else:require(row.get('subject_bytes',0)>0 and HEX.fullmatch(row.get('subject_sha256','')),'DERIVED_SUBJECT_IDENTITY_MISSING')



def main():
    identity=provider_identity()
    return stage_evidence(identity,json.loads(os.environ.get('BRC_STEP_OUTCOMES','{}')))


def stage_evidence(identity,outcomes):
    # Test the same staging consumer on a disposable component fixture without
    # assigning synthetic metadata the status of provider execution evidence.
    require(not OUT.exists(),'STAGE_ALREADY_EXISTS'); OUT.mkdir(mode=0o700)
    registry={'evidence_class':'BOUND_SAFE_PROJECTION','identity':identity,'files':[], 'not_published':[]}

    def project(path,name,fn,exact=False):
        if not path.exists(): return
        meta=None
        try:
            meta=digest(path)
            raw=json.loads(path.read_text())
            bound(raw,identity)
            data=fn(raw)
            q=OUT/name
            if exact:
                require(data==raw,'UNEXPECTED_RECEIPT_SCHEMA')
                shutil.copyfile(path,q); require(digest(q)==meta,'COPY_MISMATCH')
            else: q.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
            registry['files'].append({'file':name,'original':meta,'projected':digest(q)})
        except Exception as exc:
            registry['not_published'].append({'file':name,'original':meta,'reason':reason(str(exc))})
    def nc02(r):
        d=safe_fields(r,['control','head','tree','run','attempt','status','evidence_class','form','source_before_sha256','source_mutated_sha256','restored_sha256','expected_sha256','source_restored','full_count','bad_count','plan_observations','bad_phase_complete','target_package_sha256','installed_file_count','nc08_instrumentation_sha256'])
        if 'source_git_blob' in r:
            require(r['source_git_blob']=='aa4e70c6c3b652d0a95d5fb96ee99ef6fbe6e0d3','NC02_SOURCE_BLOB_MISMATCH'); d['source_git_blob']=r['source_git_blob']
        if 'db_version' in r:
            require(isinstance(r['db_version'],str) and re.fullmatch(r'11\.4\.8(?:[-+.a-zA-Z0-9]{0,80})',r['db_version']),'INVALID_DB_VERSION')
            d['db_version']=r['db_version']
        if 'target' in r:
            d['target']=safe_fields(r['target'],['entry_id','field_id','slot','form_id','member_name','size','sha256']);require(SYNTHETIC_MEMBER.fullmatch(d['target']['member_name']),'INVALID_PLAN_NAME')
        for phase in ['normal','optimized']:
            if phase in r:
                d[phase]={'exit':r[phase]['exit'],'reason_code':reason(r[phase]['reason'])}
                if d[phase]['reason_code']=='OCCURRENCE_MISMATCH': d[phase]['differences']=mismatch_details(r[phase]['reason'])
        if 'missing' in r:
            n,size,h=r['missing'];require(SYNTHETIC_MEMBER.fullmatch(n),'INVALID_PLAN_NAME'); d['missing']=safe_fields({'name':n,'size':size,'sha256':h},['name','size','sha256'])
        if 'failure_stage' in r:d['failure_code']=reason(r['failure_stage'])
        for k in ['state_before','state_after']:
            if k in r:
                v=r[k]; src=v['sources']; require(isinstance(src,dict) and set(src)==SYNTHETIC_SOURCE_NAMES and all(HEX.fullmatch(h) for h in src.values()),'INVALID_STATE_SOURCES')
                d[k]={'gf':safe_fields(v['gf'],['entry_count','entry_sha256','oracle_sha256']), 'new_state':safe_fields(v,['new_state_sha']), 'sources':src}
        if 'bad_archive' in r:d['bad_archive']=safe_fields(r['bad_archive'],['sha256','bytes'])
        if 'bad_receipt' in r:d['bad_receipt']=safe_fields(r['bad_receipt'],['receipt_sha256'])
        if 'healthy' in r:d['healthy']=safe_fields(r['healthy'],['status','head','run_id','attempt_id','label','archive_sha256','receipt_sha256','observed_members','expected_occurrences'])
        return d
    project(LAB/'reports/nc02-result.json','nc02-result.json',nc02)
    # A retained failure witness is required evidence, never success authority.
    def phase_witness(r):
        keys=['control','producer','head','tree','run','attempt','status','phase']
        d=fields_required(r,keys)
        require(set(r)==set(keys)|{'failures'} and d['control']=='NC02' and d['producer']=='nc02-phase-witness' and d['phase'] in NC02.PHASE_CLASSES and d['status'] in ('STARTED','FAIL','PASS'),'INVALID_NC02_WITNESS')
        require(type(r['failures']) is list and len(r['failures'])<=3,'INVALID_NC02_WITNESS')
        d['failures']=[]
        for row in r['failures']:
            require(type(row) is dict and set(row) in ({'phase','classification','code','executable','exit_code'},{'phase','classification','code','executable','exit_code','browser'}),'INVALID_NC02_WITNESS')
            require(row['phase'] in NC02.PHASE_CLASSES and row['classification']==NC02.PHASE_CLASSES[row['phase']] and row['code'] in REASON_CODES and row['executable'] in ('NODE_BROWSER','PHP','GIT','PYTHON','OTHER','PYTHON_VALIDATION') and (row['exit_code'] is None or type(row['exit_code']) is int and -255<=row['exit_code']<=255),'INVALID_NC02_WITNESS')
            if 'browser' in row:
                b=row['browser']; require(row['executable']=='NODE_BROWSER' and type(b) is dict and set(b)=={'phase','stage','http_status'} and b['phase'] in NC02.BROWSER_PHASES and b['stage'] in NC02.BROWSER_STAGES and type(b['http_status']) is int and (b['http_status']==0 or 100<=b['http_status']<=599),'INVALID_NC02_WITNESS')
            d['failures'].append(row)
        require((d['status']=='FAIL')==bool(d['failures']) and (d['status']!='PASS' or d['phase']=='FINAL_PRESERVATION'),'INVALID_NC02_WITNESS')
        return d
    project(LAB.parent/'reports/nc02-execution.json','nc02-execution.json',phase_witness,exact=True)
    for name in ['nc02-bad-receipt','recent-download-50']:
        project(LAB/'reports'/f'{name}.json',f'{name}.json',lambda r:receipt_report(r,identity),exact=True)
    for name in ['nc02-bad-oracle','recent-oracle-50']:
        project(LAB/'reports'/f'{name}.json',f'{name}.json',lambda r:oracle_report(r,identity))
    for phase in NC08_PHASES:
        name='nc08-'+phase+'.json'
        project((LAB.parent if phase=='earlier' else LAB)/'reports'/name,name,lambda r,phase=phase:nc08_observation(r,identity,phase),exact=True)
    project(LAB/'reports/nc08-result.json','nc08-result.json',lambda r:nc08_result(r,identity),exact=True)
    for mode in ['normal','optimized']:
        def derived(r):
            d=safe_fields(r,['evidence_class','head','tree','run','attempt','optimization','source_archive_sha256','source_receipt_sha256','expected_fixture_sha256'])
            d['results']=[]
            for row in r['results']:
                v=safe_fields(row,['control','status','subject_sha256','subject_bytes']) if row['subject_sha256'] is not None else safe_fields(row,['control','status'])
                require(row.get('case') in ('omitted-occurrence','omitted-entry','lost-repeated-source','correct-count-wrong-name','same-size-byte-change','invalid-zip','evidence-digest-mismatch','insufficient-evidence','missing-subject','no-labels'),'INVALID_DERIVED_CASE')
                v['case']=row['case'];v['reason_code']=reason(row['reason'])
                control_map={'omitted-occurrence':'NC01','omitted-entry':'NC03','lost-repeated-source':'NC04','correct-count-wrong-name':'NC05','same-size-byte-change':'NC06','invalid-zip':'NC07','evidence-digest-mismatch':'NC07','insufficient-evidence':'NC07','missing-subject':'NC10','no-labels':'NC10'}
                require(v['control']==control_map[v['case']] and v['status']=='PASS_EXPECTED_REJECTION','DERIVED_CASE_STATUS_MISMATCH')
                want='OCCURRENCE_MISMATCH' if v['control'] in ('NC01','NC03','NC04','NC05','NC06') else {'invalid-zip':'INVALID_ZIP','evidence-digest-mismatch':'INVALID_EVIDENCE','insufficient-evidence':'INVALID_EVIDENCE','missing-subject':'MISSING_ARCHIVE','no-labels':'INVALID_EVIDENCE'}[v['case']]
                require(v['reason_code']==want,'DERIVED_REJECTION_REASON_MISMATCH')
                if want=='OCCURRENCE_MISMATCH': v['differences']=mismatch_details(row['reason'])
                if v['case']=='omitted-entry':
                    detail=row['detail']; expected=detail['expected_ids']; wrong=detail['wrong_window_ids']; missing=detail['missing_entry']
                    require(type(expected) is list and type(wrong) is list and len(expected)==50 and all(type(i) is int and i>0 for i in expected) and type(missing) is int and missing in expected and wrong==[i for i in expected if i!=missing] and len(wrong)==49,'DERIVED_ENTRY_WINDOW_MISMATCH')
                    v['detail']={'expected_ids':expected,'wrong_window_ids':wrong,'missing_entry':missing}
                if v['case']=='lost-repeated-source':
                    detail=row['detail'];require(SYNTHETIC_MEMBER.fullmatch(detail['missing_occurrence']) and HEX.fullmatch(detail['source_sha256']),'DERIVED_DUPLICATE_WITNESS_MISMATCH');v['detail']={'missing_occurrence':detail['missing_occurrence'],'source_sha256':detail['source_sha256']}
                d['results'].append(v)
            require(len(d['results'])==10 and len({row['case'] for row in d['results']})==10,'INCOMPLETE_DERIVED_RESULTS')
            return d
        project(LAB/f'derived-{mode}/results.json',f'derived-{mode}.json',derived)
    # Raw browser subjects are eligible only after verifying synthetic member bytes and names.
    def browser_zip(p):
        meta=safe_zip(p)
        with zipfile.ZipFile(p) as z:
            require(all(SYNTHETIC_MEMBER.fullmatch(i.filename) and i.filename!='nc05-substitution.txt' for i in z.infolist()),'UNSAFE_SYNTHETIC_MEMBER_NAME')
        return meta
    for name in ['nc02-bad.zip','recent-50.zip']:
        p=LAB/name
        if not p.exists():continue
        try:
            meta=browser_zip(p); q=OUT/name; shutil.copyfile(p,q)
            require(digest(q)==meta,'COPY_MISMATCH');registry['files'].append({'file':name,'original':meta,'projected':meta})
        except Exception as exc: registry['not_published'].append({'file':name,'reason':reason(str(exc))})
    # Plan projection retains exact entry IDs and complete before/after member identities.
    plan_path=LAB/'plans.jsonl'
    if plan_path.exists():
        meta=None
        try:
            meta=digest(plan_path)
            rows=[]
            for line in plan_path.read_text().splitlines():
                r=json.loads(line)
                require(set(r)=={'ids','before','after'},'UNEXPECTED_PLAN_SCHEMA')
                require(isinstance(r['ids'],list) and len(r['ids'])==50 and all(type(i) is int and i>0 for i in r['ids']),'INVALID_PLAN_IDS')
                for key in ['before','after']:
                    require(isinstance(r[key],list) and 0<len(r[key])<=3000,'INVALID_PLAN_COUNT')
                    for item in r[key]:
                        require(set(item)=={'entry_id','field_id','name','size','sha256'},'UNEXPECTED_PLAN_ITEM_SCHEMA')
                        # Validate the actual producer representation before any equivalence.
                        NC02.occurrence_key(item, True)
                        safe_fields(item,['entry_id','name','size','sha256'])
                        require(SYNTHETIC_MEMBER.fullmatch(item['name']),'INVALID_PLAN_NAME')
                rows.append(r)
            require(3<=len(rows)<=20,'INVALID_PLAN_OBSERVATIONS')
            q=OUT/'plans.jsonl';shutil.copyfile(plan_path,q);registry['files'].append({'file':q.name,'original':meta,'projected':digest(q)})
        except Exception as exc:registry['not_published'].append({'file':'plans.jsonl','original':meta,'reason':reason(str(exc))})
    def stage_fixture(lab,out,prefix):
        fixture=lab/'recent-fixture.json'
        if fixture.exists():
            meta=None
            try:
                meta=digest(fixture)
                d=json.loads(fixture.read_text());o=d['oracle'];root=str(SOURCE_ROOT)
                require(set(d)=={'form','small','empty','zero','trashed','trashed_entry','entries','small_source','race_source','missing_source','oracle'},'UNEXPECTED_FIXTURE_SCHEMA')
                require(all(type(d[k]) is int and d[k]>0 for k in ['form','small','empty','zero','trashed','trashed_entry']),'INVALID_FIXTURE_IDS')
                require(len(d['entries'])==501 and all(set(x)=={'id'} and type(x['id']) is int and x['id']>0 for x in d['entries']),'INVALID_ENTRY_LIST')
                def source(path,url,size,h):
                    require(isinstance(path,str) and path.startswith(root+'/') and Path(path).name in SYNTHETIC_SOURCE_NAMES and str(Path(path).parent)==root,'INVALID_SOURCE_PATH')
                    require(url=='http://127.0.0.1:8080/wp-content/uploads/gfbrc-recent-fixture/'+Path(path).name,'INVALID_SOURCE_URL')
                    p=Path(path); require(p.resolve()==p and p.is_file() and not p.is_symlink(),'INVALID_SOURCE_FILE')
                    b=p.read_bytes(); require(SOURCE.fullmatch(b) and len(b)==size and sha(b)==h,'NON_SYNTHETIC_SOURCE')
                for k in ['small_source','race_source','missing_source']:
                    v=d[k];require(set(v)=={'path','url','sha','bytes'},'INVALID_SOURCE_SCHEMA');source(v['path'],v['url'],v['bytes'],v['sha'])
                require(set(o)=={'schema','evidence_class','repo','baseline','main_form_id','small_form_id','source_root','head','case_id','run_id','attempt_id','lab_id','wordpress_version','php_version','bulk_version','dependency_identity_report','main','small'},'UNEXPECTED_ORACLE_SCHEMA')
                require(o['schema']==2 and o['evidence_class']=='AUTHENTIC_GF' and o['repo']=='rezahh107/GF-Bulk-Rename-Counter' and o['baseline']=='dd4e91abb3388a96fb5fc5d0bbe63d2d80cafc1f' and o['source_root']==root and o['case_id']=='recent-501-gf-original-before-mutation' and o['lab_id']=='native-wordpress-gf-browser-recent-501' and o['wordpress_version']=='6.8.3' and o['php_version']=='8.2.35' and o['bulk_version']=='4.2.0' and o['dependency_identity_report']=='reports/package-identities.txt','INVALID_ORACLE_METADATA')
                safe_fields(o,['head','run_id','attempt_id','main_form_id','small_form_id']);bound(o,identity)
                require(o['main_form_id']==d['form'] and o['small_form_id']==d['small'],'FORM_MISMATCH')
                for key,count in [('main',501),('small',6)]:
                    require(len(o[key])==count,'INVALID_FIXTURE_COUNT')
                    for row in o[key]:
                        require(set(row)=={'form_id','id','occurrences'},'UNEXPECTED_ENTRY_SCHEMA');safe_fields(row,['form_id','id'])
                        for v in row['occurrences']:
                            require(set(v)=={'form_id','entry_id','field_id','slot','url','source_path','size','sha256','candidate'},'UNEXPECTED_OCCURRENCE_SCHEMA')
                            safe_fields(v,['form_id','entry_id','field_id','slot','size','sha256']);require(v['candidate'] in SYNTHETIC_SOURCE_NAMES,'INVALID_CANDIDATE_NAME')
                            source(v['source_path'],v['url'],v['size'],v['sha256'])
                checksum=lab/'recent-oracle-fixture.sha256';require(checksum.read_text().strip()==meta['sha256'],'FIXTURE_CHECKSUM_MISMATCH')
                for p in [fixture,checksum]:
                    q=out/p.name;shutil.copyfile(p,q);registry['files'].append({'file':prefix+q.name,'original':digest(p),'projected':digest(q)})
            except Exception as exc:registry['not_published'].append({'file':prefix+'recent-fixture.json','original':meta,'reason':reason(str(exc))})
    stage_fixture(LAB,OUT,'')
    mainlab=LAB.parent
    mainout=OUT/'main'; mainout.mkdir()
    stage_fixture(mainlab,mainout,'main/')
    required=set(NC_REQUIRED)|{'main/recent-fixture.json','main/recent-oracle-fixture.sha256'}
    for label in LABELS:
        for stem,fn in [('recent-download-',receipt_report),('recent-oracle-',oracle_report)]:
            name=stem+label+'.json'; required.add('main/'+name)
            project(mainlab/'reports'/name,'main/'+name,lambda r,fn=fn:fn(r,identity),exact=fn is receipt_report)
        name='recent-'+label+'.zip'; required.add('main/'+name); p=mainlab/name
        if p.exists():
            try:
                meta=browser_zip(p); q=mainout/name; shutil.copyfile(p,q)
                require(digest(q)==meta,'COPY_MISMATCH'); registry['files'].append({'file':'main/'+name,'original':meta,'projected':meta})
            except Exception as exc:registry['not_published'].append({'file':'main/'+name,'reason':reason(str(exc))})
    # Preserve the exact synthetic source bytes used by both fixtures, no arbitrary uploads.
    root=SOURCE_ROOT; sources=OUT/'sources';sources.mkdir()
    for stem in ['recent-'+str(i) for i in range(1,502)]+['extra']:
        name=stem+'.txt'; p=root/name; required.add('sources/'+name)
        if p.exists():
            try:
                meta=digest(p);require(p.read_bytes()==('Recent N synthetic source '+stem+'\n').encode(),'NON_SYNTHETIC_SOURCE')
                q=sources/name;shutil.copyfile(p,q);require(digest(q)==meta,'COPY_MISMATCH')
                registry['files'].append({'file':'sources/'+name,'original':meta,'projected':meta})
            except Exception as exc:registry['not_published'].append({'file':'sources/'+name,'reason':reason(str(exc))})
    # The published witness is produced from the actual staged files, not a parallel unchecked copy.
    def read(name): return json.loads((OUT/name).read_text())
    def verify_subjects():
        for label in LABELS:
            receipt_name='main/recent-download-'+label+'.json'; result=read('main/recent-oracle-'+label+'.json')
            meta=digest(OUT/('main/recent-'+label+'.zip'))
            staged_receipt(read(receipt_name),meta,identity,label)
            require(result['label']==label and result['status']=='PASS' and result['archive_sha256']==meta['sha256'] and result['receipt_sha256']==digest(OUT/receipt_name)['sha256'] and result['observed_members']==result['expected_occurrences']>0,'POSITIVE_EVIDENCE_MISMATCH')
        report=read('nc02-result.json')
        require(read('nc02-execution.json')['status']=='PASS','NC02_WITNESS_NOT_PASS')
        plans=[json.loads(x) for x in (OUT/'plans.jsonl').read_text().splitlines()]
        witness=nc02_witness(report,read('nc02-bad-receipt.json'),read('recent-download-50.json'),read('nc02-bad-oracle.json'),read('recent-oracle-50.json'),digest(OUT/'nc02-bad.zip'),digest(OUT/'recent-50.zip'),digest(OUT/'recent-fixture.json'),plans,identity,(digest(OUT/'nc02-bad-receipt.json')['sha256'],digest(OUT/'recent-download-50.json')['sha256']))
        # Reuse the accepted independent expected occurrence computation and
        # existing NC02 reconciler on the staged raw subjects.
        oracle=load_peer('recent-assert'); nc=NC02
        for label in LABELS:
            expected_ids,expected_members=oracle.expected_occurrences(read('main/recent-fixture.json')['oracle'],label)
            result=read('main/recent-oracle-'+label+'.json'); observed=oracle.verify_archive(OUT/('main/recent-'+label+'.zip'),expected_members)
            require(result['expected_entry_ids']==expected_ids and result['expected_occurrences']==observed['expected_occurrences'] and result['observed_members']==observed['observed_members'],'POSITIVE_EXPECTED_EVIDENCE_MISMATCH')
        o=read('recent-fixture.json')['oracle']; ids,expected=oracle.expected_occurrences(o,'50')
        comparison=nc.reconcile(plans,ids,expected,report['target'],OUT/'nc02-bad.zip')
        require(comparison['full_count']==report['full_count'] and comparison['bad_count']==report['bad_count'] and comparison['missing']==[report['missing']['name'],report['missing']['size'],report['missing']['sha256']],'NC02_PLAN_RECONCILIATION_MISMATCH')
        require(read('recent-oracle-50.json')['expected_entry_ids']==ids and read('nc02-bad-oracle.json')['expected_entry_ids']==ids,'NC02_ENTRY_WINDOW_MISMATCH')
        oracle.verify_archive(OUT/'recent-50.zip',expected)
        require(report['state_before']['sources']=={p.name:digest(p)['sha256'] for p in (OUT/'sources').glob('*.txt')},'NC02_SOURCE_SNAPSHOT_MISMATCH')
        for mode in ('normal','optimized'):
            d=read('derived-'+mode+'.json')
            require(d['optimization']==mode and d['source_archive_sha256']==digest(OUT/'recent-50.zip')['sha256'] and d['source_receipt_sha256']==digest(OUT/'recent-download-50.json')['sha256'] and d['expected_fixture_sha256']==digest(OUT/'recent-fixture.json')['sha256'] and all(r['status']=='PASS_EXPECTED_REJECTION' for r in d['results']),'DERIVED_EVIDENCE_MISMATCH')
            derived_witness(d,expected,ids)
        nc08=read('nc08-result.json')
        nc08_verify({phase:read('nc08-'+phase+'.json') for phase in NC08_PHASES},nc08,identity,read('main/recent-fixture.json')['oracle']['main_form_id'],o['main_form_id'],report['nc08_instrumentation_sha256'],{phase:digest(OUT/('nc08-'+phase+'.json'))['sha256'] for phase in NC08_PHASES})
        q=OUT/'nc02-attribution.json';q.write_text(json.dumps(witness,sort_keys=True,indent=2)+'\n');registry['files'].append({'file':q.name,'original':None,'projected':digest(q)})
    required.add('nc02-attribution.json')
    try: verify_subjects()
    except Exception as exc:registry['not_published'].append({'file':'nc02-attribution.json','reason':reason(str(exc))})
    # Publish bounded observations on either outcome; never equate capture with PASS.
    for name,fn in zip(HOST_FILES,(lambda r:host_observation(r,identity,'preflight'),lambda r:host_decision(r,identity),lambda r:host_observation(r,identity,'browser'),lambda r:host_decision(r,identity,True))):
        required.add(name); project(mainlab/'reports'/name,name,fn,exact=True)
    required.add('host-contract-result.json')
    try:
        pre,activation,obs,decision=(read(name) for name in HOST_FILES)
        require(activation['preflight_sha256']==decision['preflight_sha256']==digest(OUT/HOST_FILES[0])['sha256'] and decision['activation_sha256']==digest(OUT/HOST_FILES[1])['sha256'] and decision['browser_sha256']==digest(OUT/HOST_FILES[2])['sha256'],'HOST_RESPONSE_EVIDENCE_MISMATCH')
        require(pre['request_id']!=obs['request_id'] and pre['chromium_version']==obs['chromium_version'] and host_matches(pre) and host_matches(obs) and all(d['ok'] is True and d['kind']==HOST_ORIGIN for d in (activation,decision)), 'HOST_CONFIRMATION_FAILURE')
        q=OUT/'host-contract-result.json';q.write_text(json.dumps({'identity':identity,'case':HOST_CASE,'status':'PASS','kind':HOST_ORIGIN,'expected_status':400,'preflight':digest(OUT/HOST_FILES[0]),'activation':digest(OUT/HOST_FILES[1]),'browser':digest(OUT/HOST_FILES[2]),'decision':digest(OUT/HOST_FILES[3])},sort_keys=True,indent=2)+'\n');registry['files'].append({'file':q.name,'original':None,'projected':digest(q)})
    except Exception as exc:registry['not_published'].append({'file':'host-contract-result.json','reason':reason(str(exc))})
    # Existing producer outputs participate in preservation, not a blanket optional list.
    # Each projected result is mandatory; its raw duplicate may be withheld safely.
    optional=set(); preservation=OUT/'preservation'; preservation.mkdir()
    event_head=identity.get('event_head','')
    specs=projection_specs(identity,event_head)
    for index,(name,(producer,fn)) in enumerate(specs.items()):
        key='preservation/'+name.replace('/','__')+'.json'; required.add(key)
        raw_key='legacy/'+name; optional.add(raw_key); p=mainlab/name; meta=None
        try:
            meta=digest(p); require(meta['bytes']>0,'EMPTY_MANDATORY_EVIDENCE')
            result=fn(p.read_text())
            q=OUT/key; q.write_text(json.dumps({'producer':producer,'identity':identity,'source_sha256':meta['sha256'],'result':result},indent=2,sort_keys=True)+'\n')
            registry['files'].append({'file':key,'original':meta,'projected':digest(q)})
        except Exception as exc:registry['not_published'].append({'file':key,'reason':reason(str(exc))})
        registry['not_published'].append({'file':raw_key,'original':meta,'state':'WITHHELD_SAFE' if meta is not None else 'ABSENT_OPTIONAL','reason':'RAW_DUPLICATE_NOT_PUBLISHED','replacement':key})
    # These three raw transcripts duplicate independently required structured results.
    duplicates={'reports/recent-zip.txt':'main per-label Oracle results/archives/receipts', 'reports/recent-oracle-local-tests.txt':'preservation/local-oracle-tests__local-results.json.json', 'reports/recent-oracle-binding-local-tests.txt':'preservation/binding-tests__a02-binding-results.json.json'}
    for name,replacement in duplicates.items():
        key='legacy/'+name; optional.add(key); p=mainlab/name; meta=None
        if p.exists():
            try: meta=digest(p)
            except Exception: pass
        registry['not_published'].append({'file':key,'original':meta,'state':'WITHHELD_SAFE' if meta is not None else 'ABSENT_OPTIONAL','reason':'DUPLICATE_TRANSCRIPT','replacement':replacement})
    required.add('preservation/native-host-comparison.json')
    try:
        comparisons={}
        for a,b in [('host-only','host_folder_collision'),('host-only-default_equal_entries','default_equal_entries'),('host-only-entry_folder_equal_entries','entry_folder_equal_entries')]:
            left=read('preservation/reports__'+a+'.json.json')['result'];right=read('preservation/reports__'+b+'.json.json')['result']
            require(left['members']==right['members'] and left['count']==right['count'] and left['state']==right['state'],'NATIVE_HOST_COMPARISON_MISMATCH')
            comparisons[a]={'matched':True,'members':left['members'],'state':left['state']}
        q=OUT/'preservation/native-host-comparison.json';q.write_text(json.dumps(comparisons,sort_keys=True,indent=2)+'\n');registry['files'].append({'file':'preservation/native-host-comparison.json','original':None,'projected':digest(q)})
    except Exception as exc:registry['not_published'].append({'file':'preservation/native-host-comparison.json','reason':reason(str(exc))})
    required.add('execution.json')
    try:
        execution=execution_report(identity,outcomes)
        execution['failure_locations']={}
        for step in execution['failed_or_unexecuted']:
            p=mainlab/'private-step-logs'/(step+'.failure')
            if p.exists():
                try:
                    digest(p); match=re.fullmatch(r'([1-9][0-9]{0,5}) ([1-9][0-9]{0,2})\n',p.read_text())
                    if match and int(match[2])<=255:execution['failure_locations'][step]={'line':int(match[1]),'exit':int(match[2])}
                except Exception: pass
        if outcomes.get('independent_zip') == 'failure':
            p=mainlab/'private-step-logs'/'independent_zip.log'
            try:
                digest(p)
                execution['browser_failure_locations']=browser_failure_locations(p.read_text(errors='replace'))
            except Exception:
                # Diagnostic absence does not alter the failing provider outcome.
                execution['browser_failure_locations']=[]
        q=OUT/'execution.json';q.write_text(json.dumps(execution,sort_keys=True,indent=2)+'\n')
        registry['files'].append({'file':q.name,'original':None,'projected':digest(q)})
        if execution['failed_or_unexecuted']:
            registry['not_published'].append({'file':q.name,'reason':'PROVIDER_STEPS_FAILED_OR_UNEXECUTED'})
    except Exception as exc:registry['not_published'].append({'file':'execution.json','reason':reason(str(exc))})
    # Retain provider step outcomes for all checks, and the named safe results
    # above for substantive legacy evidence. Never expose the raw private logs.
    for step in STEP_IDS:
        name='private-step-logs/'+step+'.log'
        if name in specs: continue # Already projected and registered as withheld above.
        p=mainlab/name; key='legacy/'+name;optional.add(key); meta=None
        if p.exists():
            try:meta=digest(p)
            except Exception:pass
        registry['not_published'].append({'file':key,'original':meta,'state':'WITHHELD_SAFE' if meta is not None else 'ABSENT_OPTIONAL','reason':'RAW_STEP_TRANSCRIPT_NOT_PUBLISHED','replacement':'execution.json and applicable structured preservation result'})
    complete_registry(registry,required,optional)
    if registry['status'] != 'COMPLETE': registry['failure_class']='EVIDENCE_STAGING_FAILURE'
    (OUT/'registry.json').write_text(json.dumps(registry,indent=2,sort_keys=True)+'\n')
    # Refuse a full success claim if necessary NC02 raw/provenance evidence was not staged.
    if registry['status'] != 'COMPLETE':
        raise RuntimeError('NC_EVIDENCE_PARTIAL: mandatory evidence missing, inconsistent or unsafe')
    print('NC_EVIDENCE_STAGED')
    return registry

if __name__=='__main__':
    try: main()
    except Exception as exc:
        # No uncontrolled traceback or raw lab data enters the public Actions log.
        print('NC_EVIDENCE_PARTIAL',reason(str(exc)))
        raise SystemExit(1)
