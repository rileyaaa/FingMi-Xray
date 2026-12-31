#!/usr/bin/env python3
"""Read only Java thread names/status in this task's exact debuggable APK.
JDWP commands are restricted to ID sizes, thread list/name/status and detach.
Never suspend, resume, invoke methods, read objects/locals, or alter classes.
Protocol: https://docs.oracle.com/en/java/javase/21/docs/specs/jdwp/jdwp-protocol.html
"""
import re,socket,struct
class JdwpError(RuntimeError):
 def __init__(self,code):self.code=code;super().__init__('JDWP_ERROR_'+str(code))

def inspect(connection):
 def receive(n):
  data=bytearray()
  while len(data)<n:
   b=connection.recv(n-len(data));assert b,'JDWP_CLOSED';data.extend(b)
  return bytes(data)
 connection.sendall(b'JDWP-Handshake');assert receive(14)==b'JDWP-Handshake','JDWP_HANDSHAKE'
 sequence=0;events=0
 def request(group,command,payload=b''):
  nonlocal sequence,events
  assert(group,command)in{(1,7),(1,4),(11,1),(11,4),(1,6)},'JDWP_NON_READ_COMMAND'
  sequence+=1;connection.sendall(struct.pack('>IIBBB',11+len(payload),sequence,0,group,command)+payload)
  for _ in range(9):
   h=receive(11);length,ident,flags=struct.unpack('>IIB',h[:9]);assert 11<=length<=1024*1024,'JDWP_PACKET_BOUNDS';data=receive(length-11)
   if flags==0:
    assert h[9:]==bytes((64,100))and data and data[0]==0,'JDWP_UNEXPECTED_OR_SUSPENDING_EVENT';events+=1;assert events<=8;continue
   assert flags==128 and ident==sequence,'JDWP_REPLY_ID';error=int.from_bytes(h[9:],'big')
   if error:raise JdwpError(error)
   return data
  raise AssertionError('JDWP_EVENT_LIMIT')
 try:
  sizes=request(1,7);assert len(sizes)==20;ids=struct.unpack('>5I',sizes);assert all(x in(1,2,4,8)for x in ids),'JDWP_ID_SIZE';size=ids[2]
  data=request(1,4);assert len(data)>=4;count=int.from_bytes(data[:4],'big');assert 0<count<=512 and len(data)==4+count*size,'JDWP_THREAD_LIST'
  matches=[];races=0
  for n in range(count):
   identity=data[4+n*size:4+(n+1)*size]
   try:
    text=request(11,1,identity);assert len(text)>=4;length=int.from_bytes(text[:4],'big');assert 0<=length<=512 and len(text)==4+length,'JDWP_THREAD_NAME';name=text[4:].decode('utf-8')
    if name=='fingmi-owned-core':
     value=request(11,4,identity);assert len(value)==8;status,suspended=struct.unpack('>2I',value);assert status<=4 and suspended in(0,1),'JDWP_THREAD_STATUS'
     matches.append({'object_id':identity.hex(),'name':name,'status':status,'suspended':suspended})
   except JdwpError as error:
    if error.code not in(10,20):raise
    races+=1
  return {'java_thread_count':count,'core_threads':matches,'raced_threads':races,'non_suspending_events':events,'scope':'Read-only JDWP thread names/status; native OS thread names are not Java HandlerThread counts.'}
 finally:
  assert request(1,6)==b'','JDWP_DETACH'

def snapshot(old,pid):
 assert pid.isdecimal(),'JDWP_OWN_PID'
 # The caller has already identified this exact isolated app child PID by
 # package pidof plus own PID/TID rows. Connect only that known PID: the vendor
 # global jdwp list did not finish in the previous observation and is not
 # needed to inspect this process. No other process is enumerated or opened.
 try:port=old['adb']('forward','--no-rebind','tcp:0','jdwp:'+pid,timeout=8)
 except Exception as error:raise AssertionError('JDWP_OWN_FORWARD_'+type(error).__name__.upper()) from None
 assert re.fullmatch('[0-9]{1,5}',port)and 1024<=int(port)<=65535,'JDWP_FORWARD_PORT'
 try:
  with socket.create_connection(('127.0.0.1',int(port)),timeout=5)as connection:
   connection.settimeout(5);return inspect(connection)
 finally:
  result=old['adb']('forward','--remove','tcp:'+port,check=False);assert result.returncode==0,'JDWP_FORWARD_CLEANUP'
