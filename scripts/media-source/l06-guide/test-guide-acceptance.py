from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
H=Path(__file__).resolve().parent
L=runpy.run_path(str(H/"guide-acceptance.py"))
S=runpy.run_path(str(H.parent/"v06-profile/session-release.py"))
EMPTY="""MEDIA SESSION SERVICE (dumpsys media_session)

0 sessions listeners.
Global priority session is null
User Records:
Record for full_user=0
  Volume key long-press listener: null
  Volume key long-press listener package:\x20
  Media key listener: null
  Media key listener package:\x20
  OnMediaKeyEventDispatchedListener: added 0 listener(s)
  OnMediaKeyEventSessionChangedListener: added 0 listener(s)
  Last MediaButtonReceiver: null
  Media button session is null
  Sessions Stack - have 0 sessions:
Audio playback (lastly played comes first)
"""

class Stop(ValueError):pass

class FakeHome:
    def __init__(self,focus="settings",shift=False):
        self.focus=focus;self.shift=shift;self.keys=[];self.pid=50;self.view="HomeActivity";self.data=EMPTY
        self.label="Synthetic TV";self.t=1000.0
    def current(self,tv,view):
        return "a1" if self.view==view else None
    def shell(self,*a,**kwargs):
        if a[0]=="pidof":return str(self.pid)
        if a==("dumpsys","media_session"):return self.data
        raise AssertionError(a)
    def clock(self):
        self.t+=.21;return self.t
    def wait(self,p,label,count):
        for _ in range(4):
            v=p()
            if v:return v
        raise Stop(label)
    def ui(self):return self
    def node(self,n,key):
        self.change=self.shift
        if self.shift:self.pid=51
        return {"text":self.label}
    def state(self,n,source):
        if source!=self.label:return None
        return SimpleNamespace(roles=("vod","live","search","settings"),focus=self.focus)
    def key(self,tv,value,message):
        menu=("vod","live","search","settings")
        self.keys.append(value)
        if value=="DPAD_CENTER":
            if self.focus!="live":raise AssertionError("target not owned")
            self.view="LiveActivity"
        elif value=="DPAD_DOWN" and self.focus=="title":self.focus="vod"
        elif value in ("DPAD_LEFT","DPAD_RIGHT"):
            self.focus=menu[menu.index(self.focus)+(1 if value=="DPAD_RIGHT" else -1)]
        else:raise AssertionError(value)
    def handles(self):
        tv={"shell":self.shell,"ui":self.ui,"wait":self.wait,"Stop":Stop}
        vod={"current_window":self.current,"resource":self.node,"home_state":self.state,"dpad_key":self.key}
        live={"live_owner":lambda _tv:(self.pid,"b2") if self.view=="LiveActivity" else None}
        return tv,vod,live

class Main(unittest.TestCase):
    def test_closed_peer_is_a_separate_note_never_a_completed_body(self):
        case=L["CASES"][1]
        self.assertEqual(L["late_phase"]("OLD_BODY_FINISHED_B_RETAINED"),L["STEPS"][case][0])
        with self.assertRaisesRegex(ValueError,"^GUIDE_LATE_BODY_NOT_DELIVERED$"):
            L["late_phase"]("OLD_CONNECTION_CLOSED_B_RETAINED")
        with self.assertRaisesRegex(ValueError,"^GUIDE_LATE_NOTE_SCOPE$"):
            L["late_phase"]("unknown")

    def test_per_case_does_not_borrow_next_or_uninstall_budget(self):
        a,b=L["CASES"];now=2000.0
        ca=L["case_floor"](a);cb=L["case_floor"](b)
        self.assertIsNone(L["per_case_cut"](now+ca+40,now,a,b))
        self.assertGreaterEqual(L["per_case_cut"](now+ca+cb+L["STOCK_CLEAN"],now,a,b),now+ca)
        self.assertLessEqual(L["per_case_cut"](now+ca+cb+L["STOCK_CLEAN"],now,a,b),now+ca)
        self.assertIsNone(L["per_case_cut"](float("inf"),now,a,b))

    def test_cold_card_is_real_dpad_and_never_tap(self):
        for f,path in (("settings",["DPAD_LEFT","DPAD_LEFT","DPAD_CENTER"]),
                       ("title",["DPAD_DOWN","DPAD_RIGHT","DPAD_CENTER"])):
            tv=FakeHome(f)
            self.assertTrue(L["physical_live_card"](*tv.handles(),50,"Synthetic TV",1200.,clock=tv.clock))
            self.assertEqual(tv.keys,path)

    def test_pid_swap_never_arms_key(self):
        x=FakeHome(shift=True)
        with self.assertRaisesRegex(Stop,"GUIDE_HOME_NO_LIVE_CARD"):
            L["physical_live_card"](*x.handles(),50,"Synthetic TV",1200.,clock=x.clock)
        self.assertEqual(x.keys,[])

    def test_true_owned_home_needs_two_complete_releases(self):
        f=FakeHome();tv,vod,_=f.handles()
        release=L["release_reader"](tv,vod,S,clock=f.clock)
        self.assertIs(S["complete_stack_absent"](EMPTY,0),True)
        self.assertFalse(release(50))
        self.assertTrue(release(50))

    def test_truncated_stack_and_wrong_pid_never_show_release(self):
        f=FakeHome();tv,vod,_=f.handles()
        release=L["release_reader"](tv,vod,S,clock=f.clock)
        f.data=EMPTY.replace("Audio playback (lastly played comes first)","")
        self.assertFalse(release(50));self.assertFalse(release(50))
        f.data=EMPTY;f.pid=51
        self.assertFalse(release(50));self.assertFalse(release(50))

if __name__=="__main__":unittest.main(verbosity=2)
