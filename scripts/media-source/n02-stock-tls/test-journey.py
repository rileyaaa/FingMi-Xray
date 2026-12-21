"""Real TLS loopback + exact compact failure parser; only Android commands are doubles."""
from pathlib import Path
from types import SimpleNamespace
import runpy
import time
import unittest
D=Path(__file__).resolve().parent
N=runpy.run_path(str(D/"journey.py"))
F=runpy.run_path(str(D/"test-canary.py"),run_name="real_canary_fixtures")
PKG=N["PKG"]
def node(r,b,body="",text="",pkg=PKG):
    return f'<node bounds="{b}" package="{pkg}" resource-id="{PKG}:id/{r}" enabled="true" text="{text}">{body}</node>'
def view(*,label="Network Connection Failed",over=False,foreign=False,late_url=False):
    text=node("text","[100,100][590,135]",text=label if not late_url else "https://127.0.0.1/source")
    error=node("error","[70,70][620,180]",text,pkg=PKG if not foreign else "org.example.fixture")
    widget=node("widget","[24,24][824,474]",error)
    controls=node("control","[22,320][800,473]") if over else ""
    return '<hierarchy rotation="0">'+node("progressLayout","[0,0][1280,640]",
        node("video","[24,24][824,474]",widget+controls)+node("name","[860,45][1030,83]",text="Atlas593"))+"</hierarchy>"
class Clocked:
    def __init__(self,owner,url,a,fault):
        self.t=20.;self.src=url;self.tls=a;self.host=owner;self.fault=fault
        self.keys=[];self.mode="Home";self.reads=0
        self.h=N["Home"](14,"aa1");self.v=N["Player"](14,"bb1")
    def now(self):return self.t
    def sleep(self,t):self.t+=t
    def home(self):return self.h if self.mode=="Home" else None
    def video(self):return self.v if self.mode=="Video" else None
    def double_idle_home(self,h):return h==self.h and self.fault!="dirty_home"
    def normal_view_only_once(self,home):
        assert home==self.h and not self.keys
        self.keys.append("VIEW")
        self.mode="Video"
        if self.fault!="no_traffic":
            cert_ok=self.fault=="trusted_instead"
            try:self.host.read(self.src,cert_ok)
            except F["URLError"]:assert not cert_ok
            for _ in range(100):
                if self.tls.read().tls_ready or self.tls.read().cert_refused or self.tls.read().other:break
                time.sleep(.005)
        return True
    def private_xml(self,who,until):
        assert who==self.v and self.t<until
        self.reads+=1
        return view(over=self.fault=="overlay",foreign=self.fault=="foreign",
                    late_url=self.fault=="exposes_url" or (self.reads>2 and self.fault=="changes_before_back"))
    def proved_no_playing(self,_):return None if self.fault=="uncertain_playback" else self.fault!="played_anyway"
    def normal_back_once(self,who):
        assert self.keys==["VIEW"] and who==self.v
        self.keys.append("BACK");self.mode="Home";return True
    def wait_exact_home_release(self,h,deadline):return self.home()==h and self.fault!="still_bound" and self.t<deadline
class Cases(F["Proof"]):
    # Parent transport tests are also kept visible; each is real local TLS.
    def trial(self,fault,want=None):
        logs=[]
        with self.handle() as (site,a):
            g=Clocked(self,site,a,fault)
            if want:
                with self.assertRaisesRegex(ValueError,want):N["run"](g,a,logs.append,150.,identical_stock=True)
            else:self.assertTrue(N["run"](g,a,logs.append,150.,identical_stock=True))
        return g,logs
    def test_real_peer_alert_and_compact_same_package_error_then_release(self):
        g,out=self.trial("")
        self.assertEqual((g.keys,tuple(out)),(["VIEW","BACK"],N["STEPS"]))
    def test_no_tls_invalid_ui_and_real_success_never_make_negative_claim(self):
        for f,c in (("no_traffic","CERT_ALERT_NOT_WITNESSED"),("overlay","VISIBLE_ERROR_NOT_WITNESSED"),
                    ("foreign","VISIBLE_ERROR_NOT_WITNESSED"),("exposes_url","VISIBLE_ERROR_NOT_WITNESSED"),
                    ("trusted_instead","TLS_REFUSAL_NOT_OBSERVED"),("played_anyway","REJECTION_NOT_ISOLATED"),("uncertain_playback","REJECTION_NOT_ISOLATED")):
            with self.subTest(f=f):
                g,logs=self.trial(f,c)
                self.assertEqual((g.keys,logs),(["VIEW"],[]))
    def test_owner_privacy_drift_and_service_lingering_not_full(self):
        g,l=self.trial("changes_before_back","ERROR_OWNER_CHANGED_NO_BACK")
        self.assertEqual((g.keys,tuple(l)),(["VIEW"],N["STEPS"][:2]))
        g,l=self.trial("still_bound","NORMAL_BACK_OR_RELEASE_NOT_WITNESSED")
        self.assertEqual((g.keys,tuple(l)),(["VIEW","BACK"],N["STEPS"][:2]))
    def test_duplicate_overlay_and_escaped_source_are_still_refused(self):
        repeated=view(over=True).replace('</hierarchy>','</hierarchy>')
        layer=node("control","[22,320][800,473]")
        self.assertIsNone(N["error_view"](repeated.replace(layer,layer+layer)))
        plain=view().replace('text="Network Connection Failed"','text="Network Connection Failed" content-desc="https&#58;&#47;&#47;example.invalid/media"')
        self.assertIsNone(N["error_view"](plain))
    def test_dirty_initial_home_never_sends_view(self):
        g,l=self.trial("dirty_home","HOME_OWNER")
        self.assertEqual((g.keys,l),([],[]))
if __name__=="__main__":unittest.main(verbosity=2)
