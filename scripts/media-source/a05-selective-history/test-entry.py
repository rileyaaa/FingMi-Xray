from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from urllib.request import urlopen
import runpy,time,unittest
P=runpy.run_path(str(Path(__file__).with_name("stock-entry.py")))
J=P["J"];G=J["G"];N=J["NAMES"];L=G["LABELS"]
class Transport:
 def __init__(self,mode):
  self.mode=mode;self.route="preexisting" if mode=="foreign-route" else ""
  self.pid="321";self.w="ac12";self.role=(L[0],"text");self.ops=[];self.apks=[]
 def shell(self,*p,timeout):
  assert p[0]=="getprop"
  return {"ro.build.version.sdk":"28" if self.mode=="api28" else "30","ro.kernel.qemu":"1",
    "ro.dalvik.vm.native.bridge":"libndk_translation.so","sys.boot_completed":"1"}[p[1]]
 def adb(self,*p,timeout):
  assert p==("reverse","--list");return self.route
 def same(self,s,h):
  assert h=="b"*64;self.apks.append(h)
  return self.mode!="wrong-apk" and not (self.mode=="lost-apk" and len(self.apks)>1)
 @contextmanager
 def reverse(self,argv,port):
  assert port>0 and self.route==""
  self.ops.append("reverse");self.route="owned"
  try:yield
  finally:
   self.ops.append("remove");
   if self.mode!="lost-reverse":self.route=""
 def stock(self,tv,origin,deadline,identity,verified,ledger):
  assert verified and self.route=="owned" and type(ledger) is J["Journal"]
  self.origin=origin;self.identity=identity
  return self
 def verified_owned(self):return self.mode!="foreign-window"
 def pull(self,url):
  with urlopen(url,timeout=2) as r:
   assert r.status==200 and len(r.read())==int(r.headers["Content-Length"])
  time.sleep(.015)
 def save_source(self,name,url):
  assert url.startswith(self.origin)
  self.ops.append(("source",name))
  k,=[key for key,v in N.items() if name==v]
  self.pull(url);self.pull(self.origin+J["SITES"][k])
  return name,time.monotonic()
 def history_pair(self,mode):
  la=L if mode=="before" else L[1:]
  focus=self.role if mode=="before" else (L[1],"text")
  if self.mode!="too-fast":time.sleep(.161)
  a=G["History"](self.w,self.pid,la,focus,(),time.monotonic());time.sleep(.162)
  return a,replace(a,at=time.monotonic())
 def key(self,frame,key):
  assert (frame.pid,frame.window)==(self.pid,self.w)
  self.ops.append(key)
  if key=="DPAD_RIGHT":self.role=(L[0],"delete")
 def leave_history(self,x,name):return name==N["A"]
 def cold_home(self,n):
  self.pid="622";self.w="ac32";self.pull(self.origin+J["SITES"]["A"])
  return self.pid,n,time.monotonic()
class Tests(unittest.TestCase):
 def check(self,mode):
  t=Transport(mode);out=[];tv={"shell":t.shell,"adb":t.adb}
  options={"same_install":t.same,"reverse":t.reverse,"loopback":lambda:mode!="non-isolated","stock":t.stock}
  call=lambda:P["run"](tv,out.append,"armeabi-v7a" if mode=="other-abi" else "arm64-v8a","b"*64,time.monotonic()+900.,**options)
  return call,t,out
 def test_exact_entry_and_caller_owns_final_fact(self):
  run,t,out=self.check("good");self.assertTrue(run());self.assertEqual(tuple(out),P["PHASES"][:-1])
  self.assertEqual(t.ops,["reverse",("source",N["C"]),("source",N["B"]),("source",N["A"]),"DPAD_RIGHT","DPAD_CENTER","remove"])
  self.assertEqual(len(t.apks),2);self.assertEqual(t.route,"")
 def test_preflight_stops_unverified_before_reverse_or_remote_action(self):
  for mode in ("api28","wrong-apk","foreign-route","non-isolated","other-abi"):
   with self.subTest(mode=mode):
    run,t,out=self.check(mode)
    with self.assertRaisesRegex(ValueError,"A05_STOCK_ENTRY_SCOPE"):run()
    self.assertFalse(t.ops);self.assertFalse(out)
 def test_no_peer_confirmation_before_real_snapshot_dwell(self):
  run,t,out=self.check("too-fast")
  with self.assertRaisesRegex(ValueError,"A05_HISTORY_DELETE_NOT_OWNED"):run()
  self.assertEqual(tuple(out),P["PHASES"][:1])
  self.assertNotIn("DPAD_CENTER",t.ops)
 def test_cleanup_mismatch_never_claims_final(c):
  for mode in ("lost-reverse","lost-apk"):
   with c.subTest(mode=mode):
    run,t,out=c.check(mode)
    with c.assertRaisesRegex(ValueError,"A05_STOCK_ENTRY_CLEANUP"):run()
    c.assertEqual(tuple(out),P["PHASES"][:-1]);c.assertIn("remove",t.ops)
if __name__=="__main__":unittest.main(verbosity=2)
