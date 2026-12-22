"""Exact P05 completed-run methods, with deterministic Android stand-ins."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from hashlib import sha1
import ast, unittest

LOCAL=Path(__file__).parent
ROOT=LOCAL.parents[2]
def pin(file,sha):
    b=file.read_bytes()
    assert sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==sha
    return b.decode()
EXACT=pin(LOCAL/"stock-aspect-journey-driver.py","9f044a74fec894f9571f7d94b2bb7dcb4044c82f")
PREVIOUS=ROOT/"before.py"
if PREVIOUS.exists():
    pin(PREVIOUS,"f9c73af9f59e29ef5f895c0a857176e2683df8f1")
REAL=next(n for n in ast.parse(EXACT).body if isinstance(n,ast.ClassDef) and n.name=="Driver")
METHOD=next(n for n in REAL.body if isinstance(n,ast.FunctionDef) and n.name=="release")
TREE=ast.Module(body=[METHOD],type_ignores=[])
def need(ok,code):
    if not ok:raise ValueError(code)
def pull(d):
    out={"RETURN":run_path(str(d)),"need":need}
    exec(compile(TREE,"exact-stock-aspect-journey-driver.py","exec"),out)
    return out["release"]

class Replay:
    def __init__(self,tail="HomeActivity",mode="normal",extra=0.):
        self.t=100.
        self.surface="VideoActivity"
        self.tail=tail
        self.mode=mode
        self.extra=extra
        self.keys=[]
        self.releases=[]
        self.checked_windows=[]
        self.pid_for_shell="303"
        self.facts=[]
        self.tv={"shell":self.shell,"ui":self.read,"wait":self.wait}
        self.vod={"DetailOwner":lambda p,w:(p,w),"direct_detail":self.direct,
                  "current_window":self.window,"home_state":self.home,"category_card":self.category,
                  "dpad_key":self.confirm}
        self.observe={"strict_release":self.release_check}
        self.controls=self.release_reader=None
    def clock(self):return self.t
    def sleep(self,n):self.t+=n
    def actor(self,scope,t):
        self.t+=.1
        return SimpleNamespace(full=lambda:True,session=lambda:SimpleNamespace(state="PLAYING"),
                               window=lambda:True)
    def shell(self,*cmd,timeout=2):
        assert cmd==("pidof","com.fongmi.android.tv") and 0<timeout<=2
        self.t+=.05
        return self.pid_for_shell
    def window(self,tv,title):
        self.t+=.12
        order=self.checked_windows
        order.append((self.surface,title))
        if self.mode=="handoff-lost" and self.surface=="VodActivity" and title=="HomeActivity":
            self.surface="Orphan"
        if title=="HomeActivity" and title==self.surface:
            return "ffff3" if self.mode=="wrong-home" else "aa123"
        if title=="VodActivity" and title==self.surface:
            return "bb234"
        return None
    def direct(self,tv,token,ctrl):
        assert token==("303","cc345")
        def details():
            self.t+=.12
            return SimpleNamespace(order=("Episode 1","Episode 2")) if self.surface=="Detail" else None
        def back(k):
            assert k=="BACK"
            self.keys.append(self.surface)
            self.t+=.25
            if self.surface=="VideoActivity":
                self.surface="Detail"
            elif self.surface=="Detail":
                self.t+=self.extra
                self.surface=self.tail
                if self.mode=="wrong-pid":self.pid_for_shell="909"
            else:raise AssertionError("unexpected BACK")
        return details,back
    def wait(self,fn,why,seconds):
        end=self.t+seconds
        while self.t<end:
            x=fn()
            if x and self.t<end:return x
            self.t+=.25
        raise ValueError(why)
    def read(self):
        self.t+=.25
        return self.surface
    def category(self,ui):
        return ((1,),SimpleNamespace(focus="card")) if ui=="VodActivity" and self.mode!="no-card" else (None,None)
    def home(self,ui):
        return True if ui=="HomeActivity" else None
    def confirm(self,tv,key,why):
        assert self.surface=="VodActivity" and key=="BACK"
        self.keys.append(self.surface);self.surface="HomeActivity";self.t+=.25
    def release_check(self,tv,vod,reader,pid,end,*,clock,sleep):
        assert pid==303 and end-clock()<=8.00001
        self.releases.append((self.surface,self.t,end))
        self.t+=.2
        return self.mode!="still-playing"
    def run(self,p=LOCAL/"return-to-original-home.py",cut=None):
        ending=self.t+35 if cut is None else cut
        return pull(p)(self,SimpleNamespace(pid=303,wms="cc345",episode="Episode 2",home="aa123"),ending)

class Cases(unittest.TestCase):
    @unittest.skipUnless(PREVIOUS.exists(),"baseline only available in exact offline replay")
    def test_old_actual_fast_return_rejects_valid_handoff(self):
        for surface in ("HomeActivity","VodActivity"):
            with self.subTest(surface=surface):
                old=Replay(tail=surface)
                with self.assertRaisesRegex(ValueError,"^P05_RETURN_CATALOG_SCOPE$"):
                    old.run(PREVIOUS)
                self.assertEqual(old.keys,["VideoActivity","Detail"])
                self.assertGreater(135.-old.t,30.)
                self.assertEqual(old.releases,[])
                print("P05_OLD_FAST_HANDOFF_SAME_CODE",surface,"remaining",round(135.-old.t,3))
    def test_new_fast_home_no_extra_key(self):
        a=Replay()
        self.assertIs(a.run(),True)
        self.assertEqual(a.keys,["VideoActivity","Detail"])
        self.assertEqual([x[0] for x in a.releases],["HomeActivity"])
    def test_new_fast_catalog_owner_read_back_home(self):
        a=Replay(tail="VodActivity")
        self.assertIs(a.run(),True)
        self.assertEqual(a.keys,["VideoActivity","Detail","VodActivity"])
        self.assertEqual([x[0] for x in a.releases],["VodActivity","HomeActivity"])
    @unittest.skipUnless(PREVIOUS.exists(),"baseline only available in exact offline replay")
    def test_same_slow_but_valid_return_behaviour(self):
        for path in (PREVIOUS,LOCAL/"return-to-original-home.py"):
            a=Replay(tail="VodActivity",extra=8.)
            self.assertIs(a.run(path),True)
            self.assertEqual(a.keys,["VideoActivity","Detail","VodActivity"])
    def test_late_does_not_extend_or_send_catalog_key(self):
        a=Replay(tail="VodActivity",extra=28.)
        with self.assertRaisesRegex(ValueError,"^P05_RETURN_CATALOG_BUDGET$"):a.run()
        self.assertEqual(a.keys,["VideoActivity","Detail"])
        self.assertEqual(a.releases,[])
    def test_home_pid_and_window_negative_no_extra_keys(self):
        for mode,msg in (("wrong-home","P05_RETURN_FOREIGN_HOME"),("wrong-pid","P05_RETURN_REPLACED_PID"),
                       ("handoff-lost","P05_RETURN_CATALOG_OWNER_UNWITNESSED")):
            with self.subTest(mode=mode):
                a=Replay(tail="VodActivity" if mode=="handoff-lost" else "HomeActivity",mode=mode)
                with self.assertRaisesRegex(ValueError,"^"+msg+"$"):a.run()
                self.assertEqual(a.keys,["VideoActivity","Detail"])
                self.assertEqual(a.releases,[])
    def test_catalog_focus_and_playback_negative_no_extra_keys(self):
        for mode,msg in (("no-card","P05_RETURN_CATALOG_UNREADABLE"),
                        ("still-playing","P05_RETURN_OLD_CATALOG_NOT_SETTLED")):
            with self.subTest(mode=mode):
                a=Replay(tail="VodActivity",mode=mode)
                with self.assertRaisesRegex(ValueError,"^"+msg+"$"):a.run()
                self.assertEqual(a.keys,["VideoActivity","Detail"])
    def test_every_valid_local_timeout_keeps_the_30s_ceiling(self):
        f=run_path(str(LOCAL/"return-to-original-home.py"))["run"]
        a=Replay();a.surface="HomeActivity"
        seen=[]
        assert f(a.tv,a.vod,lambda pid,stop:seen.append(stop) is None,303,"aa123",135.,clock=a.clock)=="P05_RETURN_ORIGINAL_OWNED_HOME"
        self.assertEqual(seen,[130.])
        for deadline in (135.001,float("nan"),float("inf"),107.499):
            with self.subTest(deadline=deadline):
                a=Replay();seen.clear()
                with self.assertRaisesRegex(ValueError,"^P05_RETURN_CATALOG_BUDGET$"):
                    f(a.tv,a.vod,lambda pid,stop:seen.append(stop),303,"aa123",deadline,clock=a.clock)
                self.assertEqual(a.keys,[])
                self.assertEqual(seen,[])

if __name__=="__main__":unittest.main(verbosity=2)
