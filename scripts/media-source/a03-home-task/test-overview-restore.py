import runpy
from pathlib import Path
import unittest
HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/"overview_restore.py"))
F=runpy.run_path(str(HERE/"test-task-gate.py"))
L="com.android.launcher3"
O=("overview-01",L,".uioverrides.QuickstepLauncher")
A=F["A"]
def recents(*,focus=True,extra="",wrong_label=False):
    return f'''<hierarchy><node package="{L}" bounds="[0,0][640,360]">
  <node package="{L}" bounds="[0,0][640,360]" resource-id="{L}:id/drag_layer">
    <node package="{L}" resource-id="{L}:id/overview_panel" bounds="[0,16][640,330]" focusable="true" focused="{'false' if focus else 'true'}">
      <node package="{L}" resource-id="{L}:id/task_view" bounds="[70,28][570,322]" focusable="true" clickable="true" enabled="true"
            focused="{'true' if focus else 'false'}" content-desc="{'Unrelated App' if wrong_label else 'FongMi-Xray'}">
        <node package="{L}" resource-id="{L}:id/icon" bounds="[100,32][160,90]"/>
        <node package="{L}" resource-id="{L}:id/snapshot" bounds="[80,95][560,310]"/>
      </node>{extra}
    </node>
    <node package="{L}" resource-id="{L}:id/overview_actions_view" bounds="[120,330][520,360]"/>
    <node package="{L}" resource-id="{L}:id/page_indicator" bounds="[220,330][420,360]"/>
  </node>
 </node></hierarchy>'''
class Device:
    def __init__(self):
        self.t=10.;self.mode="FRONT";self.keys=[];self.focus=True;self.bad=False
        self.wrong_return=False;self.refuse_kill=False;self.unsaved=False
    def clock(self):return self.t
    def environment(self):return ("30","1","1","arm64-v8a")
    def home_launcher(self):return L
    def launcher_owner(self,pkg):return O if pkg==L and self.mode in {"BG","GONE","OVERVIEW"} else None
    def clean_playback(self):return True
    def pid(self):
        return {"FRONT":"429","BG":"429","GONE":"","OVERVIEW":"","RETURN":"605"}[self.mode]
    def dump_activity(self):
        if self.mode in {"GONE","OVERVIEW"}:
            return F["dump"](state="DESTROYED",app="null")
        if self.mode=="BG":return F["dump"](bundle="null" if self.unsaved else "Bundle[mParcelledData.dataSize=560]")
        root=F["resumed"]()
        if self.wrong_return and self.mode=="RETURN":return root.replace("abba","baba")
        return root
    def home_key(self):
        assert self.mode=="FRONT";self.keys.append("HOME");self.mode="BG"
    def kill_owned_background(self):
        assert self.mode=="BG";self.keys.append("KILL_BG_STOCK_ONLY")
        if not self.refuse_kill:self.mode="GONE"
    def overview_key(self):
        assert self.mode=="GONE";self.keys.append("OVERVIEW");self.mode="OVERVIEW"
    def read_overview(self,pkg):
        assert self.mode=="OVERVIEW" and pkg==L
        return O,recents(focus=self.focus,wrong_label=self.bad)
    def key_overview(self,owner,key):
        assert owner==O and self.mode=="OVERVIEW";self.keys.append(key)
        if key=="TAB":self.focus=True
        else:
            assert self.focus and key=="DPAD_CENTER";self.mode="RETURN"
    def wait(self,fn,reason,budget):
        end=self.t+budget
        while self.t<end:
            v=fn()
            if v:return v
            self.t+=.6
        raise ValueError(reason)

class Cases(unittest.TestCase):
    def run_case(self,d,marks):
        return P["restore"](d,marks.append,confirmed_isolated=True,deadline=960.,clock=d.clock)
    def test_visible_reentry_changes_pid_not_task(self):
        d=Device();m=[]
        self.assertTrue(self.run_case(d,m))
        self.assertEqual(d.keys,["HOME","KILL_BG_STOCK_ONLY","OVERVIEW","DPAD_CENTER"])
        self.assertEqual(d.pid(),"605");self.assertEqual(len(m),3)
    def test_only_witnessed_container_tab_then_one_center(self):
        d=Device();d.focus=False;m=[]
        self.assertTrue(self.run_case(d,m))
        self.assertEqual(d.keys,["HOME","KILL_BG_STOCK_ONLY","OVERVIEW","TAB","DPAD_CENTER"])
    def test_unsaved_or_running_bg_never_switch_to_unknown_task(self):
        d=Device();d.unsaved=True
        with self.assertRaisesRegex(ValueError,"NO_SAVED_STATE"):self.run_case(d,[])
        self.assertEqual(d.keys,["HOME"])
        d=Device();d.refuse_kill=True
        with self.assertRaisesRegex(ValueError,"PROCESS_NOT_GONE"):self.run_case(d,[])
        self.assertEqual(d.keys,["HOME","KILL_BG_STOCK_ONLY"])
    def test_wrong_card_zero_activation(self):
        d=Device();d.bad=True;m=[]
        with self.assertRaisesRegex(ValueError,"OVERVIEW_UNWITNESSED"):self.run_case(d,m)
        self.assertEqual(d.keys,["HOME","KILL_BG_STOCK_ONLY","OVERVIEW"])
        self.assertEqual(len(m),2)
    def test_wrong_restored_task_not_a_pass(self):
        d=Device();d.wrong_return=True;m=[]
        with self.assertRaisesRegex(ValueError,"REENTERED_TASK_UNWITNESSED"):self.run_case(d,m)
        self.assertEqual(len(m),2)
    def test_ambiguous_focused_or_mixed_package_refuses(self):
        sample=lambda raw:P["card"](raw,O,L,expected_label="FongMi-Xray")
        self.assertIsNotNone(sample(recents()))
        dup=f'<node package="{L}" resource-id="{L}:id/task_view" bounds="[80,90][500,286]" focused="false" clickable="true" focusable="true" enabled="true" content-desc="FongMi-Xray"/>'
        for raw in (recents(extra=dup),recents().replace('focused="true"','focused="false"'),
                   recents().replace(L,"com.fake",1),recents().replace("overview_panel","unsupported")):
            self.assertIsNone(sample(raw))
if __name__=="__main__":unittest.main(verbosity=2)
