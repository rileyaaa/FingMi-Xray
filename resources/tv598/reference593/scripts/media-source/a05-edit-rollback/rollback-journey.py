"""Proposed normal VOD edit/error/cold reboot journey. Not attached to CI."""
from contextlib import contextmanager
import http.server,json,re,runpy,threading,time
from pathlib import Path
from urllib.parse import urlsplit

D=Path(__file__).resolve().parent
PACKAGE="com.fongmi.android.tv"
SOURCE="Atlas QA History A"
REJECTED="Atlas A05 edited source rejected"
REJECT_PATH="/a05/rejected-edit.json"
LOAD_ERRORS=("Configuration get failed","配置取得失敗","配置取得失败")
PROOFS=("A05_EDIT_ORIGINAL_A_SAVED","A05_EDIT_CHANGED_SOURCE_ERROR_OWNED","A05_EDIT_COLD_START_A_RESTORED")
A="/a05/known-a.json"
ROOT=r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})"
PID=re.compile(r"[1-9][0-9]{0,8}")
TOKEN=re.compile(r"[a-f0-9]{1,16}")
def require(p,why):
 if not p:raise ValueError(why)
def owned_toast(raw,pid):
 # Read-only local diagnostic, does not claim on-screen rendering.
 if type(raw) is not str or not 0<len(raw)<=512_000 or type(pid) is not str or not PID.fullmatch(pid):
  return False
 lines=raw.splitlines()
 sections=[i for i,l in enumerate(lines) if l=="  Toast Queue:"]
 if len(sections)!=1 or sections[0]<1 or lines[sections[0]-1]!="Current Notification Manager state:":
  return False
 a=sections[0]+1;b=a
 while b<len(lines) and lines[b].strip():b+=1
 if b==len(lines):return False
 queue="\n".join(lines[a:b])
 heads="(?:"+"|".join(map(re.escape,LOAD_ERRORS))+")"
 expected=r"(?:\n|\\n)"+re.escape(REJECTED)
 row=(r"(?m)^ {4}TextToastRecord\{[0-9a-f]+ "+pid+":"+re.escape(PACKAGE)
      +r"/u0a[0-9]+ token=[^\r\n]{1,160}? text="+heads+expected+r" duration=1\}[ \t]*$")
 return len(re.findall(row,queue))==1
@contextmanager
def fixture(base):
 data=json.dumps({"msg":REJECTED},separators=(",",":")).encode("ascii")
 class Authored(base["Fixture"]):
  def do_GET(self):
   if self.path!=REJECT_PATH:return super().do_GET()
   start=time.monotonic()
   self.send_response(200)
   self.send_header("Content-Type","application/json")
   self.send_header("Cache-Control","no-store")
   self.send_header("Content-Length",str(len(data)))
   self.end_headers()
   try:self.wfile.write(data);self.wfile.flush()
   except OSError:return
   self.server.journal.record("REJECT_A05_EDIT",start,time.monotonic())
 with http.server.ThreadingHTTPServer(("127.0.0.1",0),Authored) as srv:
  srv.journal=base["Journal"]()
  t=threading.Thread(target=srv.serve_forever,kwargs={"poll_interval":.04},daemon=True);t.start()
  try:yield f"http://127.0.0.1:{srv.server_port}",srv.journal
  finally:
   srv.shutdown();t.join(1)
   require(not t.is_alive(),"A05_EDIT_LOOPBACK_CLEANUP")
def exact_rejection(ledger,after,before):
 with ledger.lock:
  candidates=[(start,end) for key,start,end in ledger.entries if key=="REJECT_A05_EDIT" and start<=before]
 return (len(candidates)==1 and after<=candidates[0][0]<=candidates[0][1]<=before)

def flow(d,origin,ledger,mark,*,deadline,clock=time.monotonic):
 m=re.fullmatch(ROOT,origin)
 require(m is not None and 1024<=int(m[1])<=65535 and type(deadline) is float and 340<=deadline-clock()<=1120
         and d.safe_owned(),"A05_EDIT_TEST_SCOPE")
 cut=deadline-45.
 ok=lambda seconds:require(clock()+seconds<=cut,"A05_EDIT_ACTIVE_BUDGET")
 ok(285)
 old=origin+A;bad=origin+REJECT_PATH; start=clock()
 seeded=d.save_a(old)
 require(type(seeded) is tuple and len(seeded)==3 and PID.fullmatch(seeded[0])
       and seeded[1]==SOURCE and start<=seeded[2]<=clock()
       and ledger.own(start,seeded[2],"A"),"A05_EDIT_ORIGINAL_NOT_PROVEN")
 mark(PROOFS[0])
 ok(210)
 view=d.enter_edit_owned(old,seeded[0])
 require(type(view) is tuple and len(view)==2 and view[0]==seeded[0]
         and TOKEN.fullmatch(view[1]),"A05_EDIT_NOT_CONFIRMED")
 d.type_as_user(view,old,bad)
 # Race/accidental earlier HTTP shall not stand in for this explicit save.
 before=clock()
 require(not ledger.seen(0.,"REJECT_A05_EDIT"),"A05_EDIT_PREMATURE_REJECTION")
 d.confirm_edit_once(view,bad)
 def rejected():
  q=d.rejection_after(view[0])
  now=clock()
  return q is not None and before<q<=now<cut and exact_rejection(ledger,before,q)
 require(d.wait(rejected,"A05_EDIT_OWNED_SOURCE_ERROR_NOT_WITNESSED",14),"A05_EDIT_OWNED_SOURCE_ERROR_NOT_WITNESSED")
 mark(PROOFS[1])
 ok(90)
 require(d.leave_settings_home(view[0]),"A05_EDIT_NORMAL_BACK_NOT_WITNESSED")
 before=clock();pid,title,when=d.cold_open_expected(view[0],old,SOURCE)
 require(PID.fullmatch(pid) and pid!=view[0] and title==SOURCE and before<when<=clock()<cut and
         ledger.own(before,when,"A",config_required=False) and not ledger.seen(before,"REJECT_A05_EDIT"),
         "A05_EDIT_COLD_DEFAULT_CHANGED")
 # Outer lane publishes PROOFS[2] only after same APK and own files/reverse
 # map/temporary signing-run cleanup. Never assert warm rollback.
 return (pid,title,when)
