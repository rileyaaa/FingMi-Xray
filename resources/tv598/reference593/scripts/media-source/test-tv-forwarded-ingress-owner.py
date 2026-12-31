"""Exact ordinary TV Home forwarding methods and existing public-launch helper;
synthetic Intents only, no actual URI, file, permission, external app or Android."""
import hashlib,re,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
H=Path("app/src/leanback/java/com/fongmi/android/tv/ui/activity/HomeActivity.java")
E=Path("app/src/main/java/com/fongmi/android/tv/playback/ExternalPlayback.java")
def dig(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b,usedforsecurity=False).hexdigest()
def method(s,a,optional=False):
  i=s.find(a)
  if i<0 and optional:return ""
  assert i>=0,a
  j=s.index("{",i);depth=1
  while depth:
    j+=1;depth+=(s[j]=="{")-(s[j]=="}")
  return s[i:j+1]
def run(baseline):
  b=((ROOT/"exact-baseline" if baseline else ROOT)/H).read_bytes()
  if baseline:assert dig(b)=="3cb7c82dfb0c0272420ecd469f0279db85b29b52"
  s=b.decode();e=(ROOT/E).read_bytes();assert dig(e)=="0103a6e055766bcd44ef672a20cbe205d90d9c29"
  e=e.decode()
  external="\n".join(re.search(k,e).group() for k in (r"public static final String FORWARD_RESULT = \"[^\"]+\";",r"public static final int REQUEST_CODE = [0-9]+;"))
  external+="\n"+method(e,"public static boolean ownsRequest(")+"\n"+method(e,"private static void launch(")
  fields="";helper=""
  if not baseline:
    a=r'    private static final String STATE_EXTERNAL_CHILD_PENDING = "[^"]+";\n    private static final String STATE_EXTERNAL_CHILD_OWNED = "[^"]+";\n    private final TvForwardedPlaybackOwner forwardedPlayback = new TvForwardedPlaybackOwner\(\);'
    fields=re.search(a,s).group()
    helper=(ROOT/H.parent/"TvForwardedPlaybackOwner.java").read_text();mark="final class TvForwardedPlaybackOwner";helper=helper[helper.index(mark):].replace(mark,"static final class TvForwardedPlaybackOwner",1)
  labels=("protected void onNewIntent(", "public void startActivityForResult(", "protected void onActivityResult(", "protected void onSaveInstanceState(", "private void checkAction(", "private void consumeAction()")
  methods="\n".join(method(s,x,optional=baseline and x==labels[1]) for x in labels)
  init=method(s,"protected void initView(Bundle savedInstanceState)")
  start=init.index("{")+1;end=init.index("        mResult =")
  restore=init[start:end]
  assert "pendingAction = getIntent();" in restore
  if not baseline:assert "forwardedPlayback.restore" in restore
  code=(HERE/"forwarded-ingress-owner/Harness.java.in").read_text().replace("@@EXTERNAL@@",external).replace("@@OWNER@@",helper).replace("@@FIELDS@@",fields).replace("@@METHODS@@",methods).replace("@@RESTORE@@",restore)
  assert "@@" not in code
  with TemporaryDirectory(prefix="tv593-forwarded-ingress-") as scratch:
    p=Path(scratch)/"ForwardedIngress.java";p.write_text(code)
    for rel,body in runpy.run_path(str(HERE/"home-semantic-focus/ui_doubles.py"))["FILES"].items():
        unit=Path(scratch)/rel
        unit.parent.mkdir(parents=True,exist_ok=True)
        unit.write_text(body)
    focus=ROOT/H.parent/"TvHomeFocus.java"
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",scratch,str(focus),*map(str,Path(scratch).rglob("*.java"))],check=True,timeout=30)
    assert int.from_bytes((Path(scratch)/"com/fongmi/android/tv/ui/activity/ForwardedIngress.class").read_bytes()[6:8],"big")==61
    r=subprocess.run(["java","-cp",scratch,"com.fongmi.android.tv.ui.activity.ForwardedIngress",*([] if baseline else ["focus"])],capture_output=True,text=True,timeout=10)
    print(r.stdout,end="")
    if r.stderr:print(r.stderr);return 5
    if baseline:return 0 if r.returncode==2 and r.stdout.strip()=='TV_FORWARDED_INGRESS 7/18 FAILURES old_result_without_forwarded_child,new_plain_intent_survives_old_return,new_search_survives_old_return,serialize_new_forwarded_child,latest_forwarded_supersedes_waiting,new_plain_supersedes_waiting_forward,same_forwarded_child_after_recreate,retired_child_after_recreate,queued_new_forward_after_recreate,retired_home_does_not_forward,unrelated_result_does_not_release_waiting' else 3
    return 0 if r.returncode==0 and "TV_FORWARDED_INGRESS 21/21 FAILURES " in r.stdout else 4
if __name__=="__main__":
  assert len(sys.argv)==1 or sys.argv==[sys.argv[0],"baseline"]
  raise SystemExit(run(len(sys.argv)==2))
