"""Exact TV Home/Search ordinary MENU dispatch plus proven lifetime hooks; synthetic normal remote events only."""
import hashlib,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
UI=Path("app/src/leanback/java/com/fongmi/android/tv/ui/activity")
KEY=Path("app/src/main/java/com/fongmi/android/tv/utils/KeyUtil.java")
PINS={"HomeActivity":"5c603682c95f97038901990ec5fd6fec5ba20b58","SearchActivity":"04828b123a54304d1416c1d340d1addfd1ebe146"}
LIFETIME_SHA={'HomeActivity': {'PAUSE': '370126b2cd901d07c87995e6af0fd1b6a10d9286ad5eb2dfe0cf3d4d388ad48c', 'DESTROY': '76d9fa4f0c523676dd8ab22a8777cf5fd14753d9c9d690d997546b65cae1b1fe', 'NEW': '83839887cc2621b94a40fc05176b954fb8f43442973cdd736ba05a135073e26a', 'BACK': '216c1615c3f1b7a24e5d6a6aa504ff5e0375879a48a698c1723762626367d343'}, 'SearchActivity': {'PAUSE': 'a9e854f9a02912ba045f9d38fe51aae224e9d7d8c9cd68f7e57d83e6bca541c1', 'DESTROY': 'c82d08c00ef82789d647d5e7c5f3e333bf697679f0bd7a7e3fafbbee377fd83d'}}
def digest(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b,usedforsecurity=False).hexdigest()
def method(s,anchor,optional=False):
  i=s.find(anchor)
  if i<0 and optional:return ""
  assert i>=0,anchor
  j=s.index("{",i);depth=1
  while depth:
    j+=1;depth+=(s[j]=="{")-(s[j]=="}")
  return s[i:j+1]
def run(baseline):
  code=(HERE/"browse-menu-owner/Harness.java.in").read_text()
  raw=(ROOT/KEY).read_bytes();assert digest(raw)=="19674aa57e6acc58d93f6486b7a4c69661b2a08b"
  keys="\n".join(method(raw.decode(),"public static boolean "+x+"(") for x in ("isActionDown","isActionUp","isDownKey","isMenuKey"))
  code=code.replace("@@KEYUTIL@@",keys)
  helper=""
  if not baseline:
    s=(ROOT/UI/"TvScreenMenuInput.java").read_text();a="final class TvScreenMenuInput"
    helper=s[s.index(a):].replace(a,"static final class TvScreenMenuInput",1)
  code=code.replace("@@OWNER@@",helper)
  for n,tag in (("HomeActivity","HOME"),("SearchActivity","SEARCH")):
    raw=((ROOT/"exact-baseline" if baseline else ROOT)/UI/(n+".java")).read_bytes()
    if baseline:assert digest(raw)==PINS[n]
    s=raw.decode()
    fields="" if baseline else "private final TvScreenMenuInput menuInput = new TvScreenMenuInput();"
    if not baseline:assert fields in s
    code=code.replace("@@"+tag+"_FIELDS@@",fields)
    code=code.replace("@@"+tag+"_DISPATCH@@",method(s,"public boolean dispatchKeyEvent("))
    code=code.replace("@@"+tag+"_FOCUS@@",method(s,"public void onWindowFocusChanged(",optional=baseline))
    hooks={"PAUSE":"protected void onPause()","DESTROY":"protected void onDestroy()"}
    if n=="HomeActivity":hooks.update(NEW="protected void onNewIntent(Intent intent)",BACK="protected void onBackInvoked()")
    else:code=code.replace("@@SEARCH_BACK@@",method(s,"protected void onBackInvoked()",optional=baseline))
    for token,anchor in hooks.items():
      after=method(s,anchor)
      if not baseline:
        hook="\n        menuInput.retire();"
        if n=="HomeActivity" and token=="DESTROY":
          clear="\n        pendingHistoryClears.clear();"
          assert after.count(clear)==1 and after.startswith(anchor+" {"+clear+hook)
          after=after.replace(clear,"",1)
        assert after.count(hook)==1 and after.startswith(anchor+" {"+hook)
        after=after.replace(hook,"",1)
        if n=="HomeActivity" and token=="NEW":
          forward_hook="\n        forwardedPlayback.retire();"
          assert after.count(forward_hook)==1 and after.startswith(anchor+" {"+forward_hook)
          after=after.replace(forward_hook,"",1)
      assert hashlib.sha256(after.encode()).hexdigest()==LIFETIME_SHA[n][token]
      code=code.replace("@@"+tag+"_"+token+"@@","" if baseline else "menuInput.retire();")
  assert "@@" not in code
  with TemporaryDirectory(prefix="tv593-browse-menu-owner-") as scratch:
    p=Path(scratch)/"BrowseMenuOwner.java";p.write_text(code)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",scratch,str(p)],check=True,timeout=30)
    assert int.from_bytes((Path(scratch)/"BrowseMenuOwner.class").read_bytes()[6:8],"big")==61
    r=subprocess.run(["java","-cp",scratch,"BrowseMenuOwner"],capture_output=True,text=True,timeout=10)
    print(r.stdout,end="")
    if r.stderr:print(r.stderr);return 5
    if baseline:return 0 if r.returncode==2 and r.stdout.strip()=="TV_BROWSE_MENU_OWNER 9/35 FAILURES home_orphan_release,home_canceled_start,home_mismatched_device,home_mismatched_press_time,home_held_and_duplicate_up,home_focus_changed,home_paused_then_returned,home_back_key_retires,home_ordinary_back_retires,home_inactive_window,home_destroyed_window,home_both_events_consumed,search_orphan_release,search_canceled_release,search_canceled_start,search_mismatched_device,search_mismatched_press_time,search_held_and_duplicate_up,search_focus_changed,search_paused_then_returned,search_back_key_retires,search_ordinary_back_retires,search_inactive_window,search_destroyed_window,search_both_events_consumed,home_new_intent_retires" else 3
    return 0 if r.returncode==0 and "TV_BROWSE_MENU_OWNER 35/35 FAILURES " in r.stdout else 4
if __name__=="__main__":
  assert len(sys.argv)==1 or sys.argv==[sys.argv[0],"baseline"]
  raise SystemExit(run(len(sys.argv)==2))
