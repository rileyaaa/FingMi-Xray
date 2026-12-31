#!/usr/bin/env python3
"""Actual locked Xray CLI loopback interoperability; no guest or external target."""
import hashlib,http.client,http.server,json,os,runpy,socket,struct,subprocess as sp,threading,time
from pathlib import Path
D=runpy.run_path(str(Path(__file__).with_name('mumu-proxy-journey.py')))
exe=Path(os.environ['TV598_MUMU_FIXTURE']);root=exe.parent;report={'state':'STARTED','scope':'Windows native fixture only, not Android TV or MuMu acceptance','checks':[]}
def save():(root/'SELFTEST.json').write_text(json.dumps(report,indent=2)+'\n')
def alive(port,proc):
 for _ in range(40):
  assert proc.poll() is None,'FIXTURE_PROCESS_EXITED'
  try:
   with socket.create_connection(('127.0.0.1',port),.25):return
  except OSError:time.sleep(.25)
 raise AssertionError('FIXTURE_NOT_LISTENING')
def exact(s,n):
 result=b''
 while len(result)<n:
  part=s.recv(n-len(result))
  if not part:raise OSError('closed')
  result+=part
 return result
def request(port,target):
 with socket.create_connection(('127.0.0.1',port),3) as s:
  s.settimeout(4);s.sendall(b'\x05\x01\x00');assert exact(s,2)==b'\x05\x00'
  s.sendall(b'\x05\x01\x00\x01'+socket.inet_aton(target)+struct.pack('>H',80));h=exact(s,4)
  if h[:2]!=b'\x05\x00':raise OSError('refused')
  assert h[3] in (1,4);exact(s,(4 if h[3]==1 else 16)+2)
  s.sendall(b'GET /probe.mp4 HTTP/1.1\r\nHost: owned-fixture\r\nConnection: close\r\n\r\n')
  response=http.client.HTTPResponse(s);response.begin();return response.status,response.read(128)
procs=[];logs=[];save()
with http.server.ThreadingHTTPServer(('127.0.0.1',0),D['M']['Media']) as media:
 media.files={'/probe.mp4':b'TV598 authored fixture response'};media.hits=set();threading.Thread(target=media.serve_forever,daemon=True).start()
 try:
  node=D['free_port']();cfg=D['fixture_config'](node,media.server_port);(root/'server-test.json').write_text(json.dumps(cfg))
  for name,config,port in [('server',cfg,node),*[(name,{'log':{'loglevel':'warning'},'inbounds':[{'listen':'127.0.0.1','port':p,'protocol':'socks','settings':{'auth':'noauth','udp':False}}],'outbounds':[{'protocol':'vless','settings':{'vnext':[{'address':'127.0.0.1','port':node,'users':[{'id':uuid,'encryption':'none'}]}]},'streamSettings':{'network':'raw','security':'none'}}]},p) for name,uuid,p in [('valid',D['UUID'],D['free_port']()),('wrong-user','ffffffff-bbbb-cccc-dddd-eeeeeeeeeeee',D['free_port']())]]]:
   path=root/(name+'-selftest.json');path.write_text(json.dumps(config,indent=2)+'\n')
   p=sp.run([str(exe),'run','-test','-config',str(path)],stdout=sp.PIPE,stderr=sp.STDOUT,timeout=30);assert p.returncode==0,'FIXTURE_SCHEMA_'+name
   log=(root/(name+'-selftest.log')).open('wb');logs.append(log)
   p=sp.Popen([str(exe),'run','-config',str(path)],stdout=log,stderr=sp.STDOUT);procs.append(p);alive(port,p)
   if name=='server':continue
   for target,success in [(D['LABEL'],name=='valid'),('127.0.0.1',False)]:
    media.hits.clear()
    try:status,body=request(port,target);accepted=status==200 and body==media.files['/probe.mp4']
    except (OSError,AssertionError,http.client.HTTPException):accepted=False
    report['checks'].append({'client':name,'destination':'owned-public-label' if target==D['LABEL'] else 'reserved-blocked','expected_success':success,'actual_success':accepted,'http_body_witnessed':bool(media.hits)});save()
    assert accepted==success and bool(media.hits)==success,'FIXTURE_BOUNDARY_'+name
  assert len(report['checks'])==4;report['state']='PASS_FIXTURE_ONLY_NOT_ANDROID';save();print(report['state'])
 finally:
  for proc in reversed(procs):
   proc.terminate()
   try:proc.wait(timeout=10)
   except sp.TimeoutExpired:proc.kill();proc.wait(timeout=10)
  for log in logs:log.close()
  media.shutdown();report['owned_processes_stopped']=all(p.poll() is not None for p in procs);save()
