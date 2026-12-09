"""Independent socket client and filesystem observer for the disposable lab."""
import glob
import hashlib
import http.client
import json
import os
import pathlib
import subprocess
import socket
import struct
import sys
import urllib.parse
import zipfile

lab = pathlib.Path(sys.argv[1])
cfg = json.loads((lab / 'interrupt-input.json').read_text())
marker = lab / 'interrupt-shutdown.json'
def need(condition, reason):
    if not condition:
        raise AssertionError(reason)
def temps():
    return set(glob.glob(str(pathlib.Path(cfg['temp']) / 'gfbrc-independent-flat*')))
def request_body():
    return urllib.parse.urlencode({'action':'gfbrc_flat_zip_download','form_id':cfg['form'],
        '_wpnonce':cfg['nonce'],'entry_ids[]':cfg['entry']}).encode()
def headers():
    return {'Cookie':cfg['cookie'],'Content-Type':'application/x-www-form-urlencoded',
            'Connection':'close'}
def barrier():
    # The existing provisioner runs one PHP CLI-server process; its response to
    # a subsequent request establishes that the preceding request has ended.
    conn = http.client.HTTPConnection('127.0.0.1',8080,timeout=30)
    conn.request('GET','/wp-admin/admin-ajax.php')
    response=conn.getresponse(); response.read(); conn.close()
def interrupt_transfer(endpoint, body, ignore, before, sentinel):
    marker.unlink(missing_ok=True)
    sock=socket.socket()
    sock.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4096)
    sock.settimeout(60)
    sock.connect(('127.0.0.1',8080))
    wire=(f'POST {endpoint} HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n'
          f'Cookie: {cfg["cookie"]}\r\nX-GFBRC-Test-Ignore: {ignore}\r\nContent-Type: application/x-www-form-urlencoded\r\n'
          f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n').encode()+body
    sock.sendall(wire)
    data=b''
    while b'\r\n\r\n' not in data:
        chunk=sock.recv(4096); need(chunk,'closed before headers'); data+=chunk
    head, received=data.split(b'\r\n\r\n',1)
    lines=head.decode('iso-8859-1').split('\r\n')
    h={k.lower():v.strip() for k,v in (line.split(':',1) for line in lines[1:] if ':' in line)}
    need(' 200 ' in lines[0] and h.get('content-type')=='application/zip','interrupted request not ZIP')
    while len(received)<4:
        chunk=sock.recv(4096); need(chunk,'closed before bytes'); received+=chunk
    length=int(h['content-length'])
    need(received[:4]==b'PK\x03\x04' and length>16*1024*1024 and len(received)<length,'transfer not commenced')
    owned=temps()-before
    need(len(owned)==1,'cannot establish unique request temp ownership')
    path=pathlib.Path(next(iter(owned)))
    need(path.stat().st_size==length,'owned ZIP size mismatch')
    sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
    sock.close()
    barrier()
    need(marker.is_file(),'server shutdown witness missing')
    state=json.loads(marker.read_text())
    need(state['aborted']==1 and state['ignore_abort']==ignore,'server did not detect client abort in requested mode')
    left=temps()-before
    need(not left and temps()==before,'interruption leaked or removed another temp file')
    need(sentinel.read_bytes()==b'other owner','other request file modified')
    result={'case':'REAL_INTERRUPTION','ignore_abort':ignore,'observed':'CLEANED',
            'server_aborted':True,'transfer_started':True,'owned_zip_observed':True,
            'zip_size':length,'received_bytes':len(received),'cleanup':True,'other_owner_preserved':True}
    if endpoint=='/wp-admin/admin-ajax.php':
        result['zip_sha']=h.get('x-gfbrc-zip-sha256')
    return result

before=temps()
conn=http.client.HTTPConnection('127.0.0.1',8080,timeout=60)
conn.request('POST','/wp-admin/admin-post.php',request_body(),headers())
response=conn.getresponse()
need(response.status==200 and response.getheader('Content-Type')=='application/zip','healthy response')
payload=lab/'interrupt-healthy.zip'
with payload.open('wb') as out:
    while True:
        chunk=response.read(65536)
        if not chunk: break
        out.write(chunk)
conn.close()
with zipfile.ZipFile(payload) as z:
    need(z.namelist()==['d125.txt'],'independent name/occurrence')
    need(hashlib.sha256(z.read('d125.txt')).hexdigest()==cfg['sha'],'independent bytes')
payload.unlink()
barrier()
need(temps()==before,'healthy temp cleanup')
results=[{'case':'FULL_TRANSFER','observed':'ACCEPTED','bytes_match':True,'zip_members':1,'cleanup':True}]
# A distinct pre-existing temporary file must not be touched by either request.
sentinel=pathlib.Path(cfg['temp'])/'gfbrc-independent-flat-batch-b-other-owner'
with sentinel.open('xb') as f: f.write(b'other owner')
before=temps()
try:
    for ignore in (0,1):
        results.append(interrupt_transfer('/wp-admin/admin-post.php', request_body(), ignore, before, sentinel))
    # ISS-57-001: the same independent socket witness, actual NEW AJAX endpoint,
    # and direct database readback. A ready generation is not receipt or ACK.
    def new_body(action, **extra):
        return urllib.parse.urlencode({'action':'gfbrc_new_'+action,'form_id':cfg['form'],
            '_wpnonce':cfg['new_nonce'], **extra}).encode()

    def new_request(action, **extra):
        connection=http.client.HTTPConnection('127.0.0.1',8080,timeout=60)
        connection.request('POST','/wp-admin/admin-ajax.php',new_body(action,**extra),headers())
        return connection, connection.getresponse()

    def new_json(action, **extra):
        connection,response=new_request(action,**extra)
        try:
            need(response.status==200,'NEW JSON request rejected: '+action)
            data=json.loads(response.read())
            need(data.get('success') is True and isinstance(data.get('data'),dict),'NEW invalid JSON: '+action)
            return data['data']
        finally:
            connection.close()

    def new_state():
        script=pathlib.Path(__file__).with_name('new-interrupt-state.php')
        process=subprocess.run([os.environ['BRC_PHP_BIN'], os.environ['BRC_WP_CLI'],
            '--path='+os.environ['BRC_WP_PATH'],'--user=bootstrap_admin','--quiet','eval-file',str(script)],
            capture_output=True,text=True,timeout=30)
        need(process.returncode==0,'independent NEW DB witness failed')
        prefix='GFBRC_INTERRUPT_STATE '
        rows=[line[len(prefix):] for line in process.stdout.splitlines() if line.startswith(prefix)]
        need(len(rows)==1,'independent NEW DB witness missing')
        return json.loads(rows[0])

    start=new_state()
    need(start['coverage'] is None and start['pending'] is None,'NEW fixture not fresh')
    original_entry=start['entry_sha256']
    need(isinstance(original_entry,str) and len(original_entry)==64,'independent Entry identity missing')
    prepared=new_json('prepare')
    need(prepared.get('entries')==1 and prepared.get('files')==1 and
         prepared.get('zero_entries')==0 and prepared.get('first') is True and
         prepared.get('zero') is False,'NEW prepared counts incorrect')
    op=prepared.get('op')
    need(isinstance(op,str) and len(op)==32,'NEW prepared operation missing')
    initial=new_state()
    coverage={'schema':1,'rev':0,'known':[],'covered':[]}
    need(initial['coverage']==coverage,'prepare advanced NEW coverage')
    need(initial['entry_sha256']==original_entry,'prepare changed original Entry')
    pending=initial['pending']
    need(isinstance(pending,dict) and pending.get('status')=='prepared' and
         pending.get('ids')==[cfg['entry']] and pending.get('all')==[cfg['entry']] and
         pending.get('form')==cfg['form'] and pending.get('files')==1 and
         pending.get('zero') is False and pending.get('zero_entries')==0 and
         pending.get('id_hash')==hashlib.sha256(op.encode()).hexdigest() and
         pending.get('zip_sha')=='','NEW initial generation mismatch')
    binding={k:v for k,v in pending.items() if k not in ('status','zip_sha')}

    def assert_unacknowledged(state):
        need(state['coverage']==coverage,'NEW coverage advanced without ACK')
        need(state['entry_sha256']==original_entry,'NEW download changed original Entry')
        p=state['pending']
        need(isinstance(p,dict) and p.get('status')=='ready' and
             {k:v for k,v in p.items() if k not in ('status','zip_sha')}==binding and
             isinstance(p.get('zip_sha'),str) and len(p['zip_sha'])==64,
             'NEW generation changed or ready record missing')
        return p

    for ignore in (0,1):
        observation=interrupt_transfer('/wp-admin/admin-ajax.php',new_body('download',operation=op),
                                       ignore,before,sentinel)
        interrupted=assert_unacknowledged(new_state())
        need(interrupted['zip_sha']==observation.pop('zip_sha'),'interrupted ZIP response differs from ready binding')
        observation.update(case='NEW_REAL_INTERRUPTION',coverage_unchanged=True,
                           same_generation=True,ready_not_receipt=True,receipt_binding=True)
        results.append(observation)

    # Healthy complete retry of the same generation. Independently validate the
    # actual downloaded ZIP and source bytes, then explicitly confirm receipt.
    connection,response=new_request('download',operation=op)
    payload=lab/'new-interrupt-retry.zip'
    try:
        need(response.status==200 and response.getheader('Content-Type')=='application/zip','NEW retry not ZIP')
        digest=hashlib.sha256()
        length=int(response.getheader('Content-Length'))
        received=0
        with payload.open('xb') as f:
            while chunk:=response.read(65536):
                f.write(chunk); digest.update(chunk); received+=len(chunk)
        actual=digest.hexdigest()
        need(received==length and actual==response.getheader('X-GFBRC-ZIP-SHA256'),'NEW retry body identity')
        with zipfile.ZipFile(payload) as z:
            need(z.namelist()==['d125.txt'],'NEW retry exact member name/count')
            need(hashlib.sha256(z.read('d125.txt')).hexdigest()==cfg['sha'],'NEW retry source bytes')
    finally:
        connection.close()
        payload.unlink(missing_ok=True)
    barrier()
    need(temps()==before and sentinel.read_bytes()==b'other owner','NEW retry cleanup')
    ready=assert_unacknowledged(new_state())
    need(ready['zip_sha']==actual,'NEW ready hash differs from complete retry')
    ack=new_json('ack',operation=op,confirmed='yes',zero_reviewed='no',sha256=actual)
    need(ack.get('result')=='acknowledged' and ack.get('covered')==1,'NEW explicit ACK failed')
    after=new_state()
    exact=[[cfg['entry'],cfg['entry']]]
    need(after['coverage']=={'schema':1,'rev':1,'known':exact,'covered':exact},'NEW ACK membership/revision')
    need(after['entry_sha256']==original_entry,'NEW ACK changed original Entry')
    p=after['pending']
    need(p.get('status')=='acknowledged' and p.get('zip_sha')==actual and
         {k:v for k,v in p.items() if k not in ('status','zip_sha')}==binding,
         'NEW ACK generation/receipt binding changed')
    need(temps()==before and sentinel.read_bytes()==b'other owner','NEW ACK cleanup')
    results.append({'case':'NEW_COMPLETE_RETRY_AND_EXPLICIT_ACK','observed':'ACCEPTED',
        'bytes_match':True,'zip_members':1,'cleanup':True,'coverage_unchanged_before_ack':True,
        'exact_ack_membership':True,'receipt_binding':True,'other_owner_preserved':True})
finally:
    sentinel.unlink()
print(json.dumps(results))
