#!/usr/bin/env python3
from pathlib import Path
import runpy,struct
module=runpy.run_path(str(Path(__file__).with_name('mumu-jdwp-threads.py')))
def packet(i,data):return struct.pack('>IIBH',11+len(data),i,128,0)+data
def text(x):b=x.encode();return struct.pack('>I',len(b))+b
class Fake:
 def __init__(self,data):self.data=data;self.sent=[]
 def recv(self,n):n=min(n,3);value=self.data[:n];self.data=self.data[n:];return value
 def sendall(self,b):self.sent.append(b)
stream=b'JDWP-Handshake'+packet(1,struct.pack('>5I',8,8,8,8,8))+packet(2,struct.pack('>IQQ',2,17,23))+packet(3,text('main'))+packet(4,text('fingmi-owned-core'))+packet(5,struct.pack('>II',4,0))+packet(6,b'')
f=Fake(stream);result=module['inspect'](f);assert not f.data and result['java_thread_count']==2 and result['core_threads']==[{'object_id':'0000000000000017','name':'fingmi-owned-core','status':4,'suspended':0}]
assert f.sent[0]==b'JDWP-Handshake'and[(p[9],p[10])for p in f.sent[1:]]==[(1,7),(1,4),(11,1),(11,1),(11,4),(1,6)]
try:module['inspect'](Fake(b'not-a-handshake'))
except AssertionError:pass
else:raise AssertionError('BAD_HANDSHAKE_ACCEPTED')
# A native thread inheriting a similar OS name must not count as the Java thread.
other=b'JDWP-Handshake'+packet(1,struct.pack('>5I',8,8,8,8,8))+packet(2,struct.pack('>IQQ',2,17,23))+packet(3,text('main'))+packet(4,text('fingmi-owned-co'))+packet(5,b'')
f=Fake(other);assert module['inspect'](f)['core_threads']==[]and not f.data
assert[(p[9],p[10])for p in f.sent[1:]]==[(1,7),(1,4),(11,1),(11,1),(1,6)]
# The transport opens only the caller's already identified own child PID, not
# a global vendor list. A local forward must be removed even on connect failure.
from types import SimpleNamespace
calls=[]
def adb(*args,**kwargs):
 calls.append((args,kwargs))
 if args==('forward','--no-rebind','tcp:0','jdwp:1234'):
  assert kwargs=={'timeout':8};return '48621'
 assert args==('forward','--remove','tcp:48621')and kwargs=={'check':False}
 return SimpleNamespace(returncode=0)
class Connected(Fake):
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def settimeout(self,n):assert n==5
connection=Connected(stream)
def connect(address,timeout):
 assert address==('127.0.0.1',48621)and timeout==5;return connection
namespace=module['snapshot'].__globals__;original_socket=namespace['socket']
try:
 namespace['socket']=SimpleNamespace(create_connection=connect)
 result=module['snapshot']({'adb':adb},'1234')
 assert len(result['core_threads'])==1 and len(calls)==2 and not connection.data
 calls.clear()
 def unavailable(*args,**kwargs):raise OSError('synthetic unavailable')
 namespace['socket']=SimpleNamespace(create_connection=unavailable)
 try:module['snapshot']({'adb':adb},'1234')
 except OSError:pass
 else:raise AssertionError('TRANSPORT_FAILURE_NOT_RETAINED')
 assert len(calls)==2 and calls[-1][0]==('forward','--remove','tcp:48621')
 calls.clear()
 try:module['snapshot']({'adb':adb},'not-a-pid')
 except AssertionError:pass
 else:raise AssertionError('UNKNOWN_PID_ACCEPTED')
 assert calls==[]
finally:namespace['socket']=original_socket
print('MUMU_JDWP_READONLY_PROTOCOL partial reads, exact managed name/status, similar-native-name rejection, allowed-command list, exact-own-PID transport and failure cleanup; no Android pass')
