#!/usr/bin/env python3
"""Independent exact-name/source oracle for fresh authoritative ALL responses."""
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

# Reuse the independently tested member-to-(size,digest) comparator, not a
# product plan. Derive this bounded fixture's naming from known GF Entry IDs,
# the explicit RACE/BENCH counter values and documented Legacy suffix order.
spec = importlib.util.spec_from_file_location(
    'flat_zip_member_oracle', Path(__file__).parents[1]/'production-candidate'/'assert-zip.py')
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)
need = oracle.need
lab=Path(sys.argv[1])
result=json.loads((lab/'all-race-repair-results.json').read_text())
fixture=result['fixture']
manifest=json.loads((lab/'manifest.json').read_text())['scenarios']
need(fixture['a']==manifest['single']['uploads'][0], 'ZIP fixture predicate failed')
need(fixture['b']==manifest['shared']['uploads'][1], 'ZIP fixture predicate failed')


def source(record):
    # Independent fixture-created source bytes are still present.
    data=Path(record['path']).read_bytes()
    digest=hashlib.sha256(data).hexdigest()
    need(len(data)==record['size'] and digest==record['sha256'], 'ZIP fixture predicate failed')
    return len(data),digest


a=source(fixture['a'])
b=source(fixture['b'])
bench=source(fixture['benchmark'])
need(a[1]!=b[1], 'ZIP fixture predicate failed')
# After the deliberate GF mutation, Field 1 comes before Field 2 slots.
# These known occurrence sequences are not taken from plan_names/plan_sha256.
sequences={'reference':[b], 'reference_late':[b], 'deletion':[b],
           'repeated':[b,a,a,b], 'ordering':[a,b,a], 'alias':[a],
           'benchmark':[bench]}
required={'reference-prewrite-changed','reference_late-postwrite-changed',
          'deletion-postwrite-changed','repeated-postwrite-changed',
          'ordering-postwrite-changed','alias-postwrite-changed',
          'reference-postwrite-unchanged','benchmark-postwrite-unchanged'}
need(set(result['cases'])==required, 'ZIP fixture predicate failed')
for label,item in result['cases'].items():
    kind=label.split('-')[0]
    eid=fixture['cases'][kind]['entry']
    need(type(eid) is int and eid>0, 'ZIP fixture predicate failed')
    need(item['before']['entry']==item['after']['entry']==eid, 'ZIP fixture predicate failed')
    need(item['before']['form']==item['after']['form']==fixture['cases'][kind]['form'], 'ZIP fixture predicate failed')
    need(item['mutate']==label.endswith('-changed'), 'ZIP fixture predicate failed')
    if item['mutate']:
        need(item['status']==422, 'ZIP fixture predicate failed')
        need(item['fresh']['status']==200, 'ZIP fixture predicate failed')
        filename=item['fresh']['filename']
        need(filename=='race-'+kind+'-'+item['stage']+'-fresh.zip', 'ZIP fixture predicate failed')
    else:
        need(item['status']==200, 'ZIP fixture predicate failed')
        filename='race-positive-'+kind+'.zip'
    stem='dBENCH' if kind=='benchmark' else 'dRACE'
    expected={}
    for index,record in enumerate(sequences[kind]):
        name=stem
        if index:
            name+='-'+str(eid)
            if index>1:
                name+='-'+str(index-1)
        expected[name+'.jpg']=record
    names=oracle.check_archive(lab/filename,expected)
    print('PASS_VERIFIED_AUTHORITY_EXACT_NAME_SOURCE_ASSOCIATION',label,len(names))
print('PASS_ALL_RACE_REPAIR_FRESH_ZIP_HASH_AND_COLLISION_ORACLE')
