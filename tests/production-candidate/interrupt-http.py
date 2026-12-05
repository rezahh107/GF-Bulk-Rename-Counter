"""Independent socket client and filesystem observer for the disposable lab."""
import glob
import hashlib
import http.client
import json
import pathlib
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
        marker.unlink(missing_ok=True)
        sock=socket.socket()
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4096)
        sock.settimeout(60)
        sock.connect(('127.0.0.1',8080))
        body=request_body()
        wire=(f'POST /wp-admin/admin-post.php HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n'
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
        need(state['aborted']==1 and state['ignore_abort']==ignore,'server did not detect client abort in selected mode')
        left=temps()-before
        need(not left and temps()==before,'interruption leaked or removed another temp file')
        need(sentinel.read_bytes()==b'other owner','other request file modified')
        results.append({'case':'REAL_INTERRUPTION','ignore_abort':ignore,'observed':'CLEANED',
            'server_aborted':True,'transfer_started':True,'owned_zip_observed':True,
            'zip_size':length,'received_bytes':len(received),'cleanup':True,'other_owner_preserved':True})
finally:
    sentinel.unlink()
print(json.dumps(results))
