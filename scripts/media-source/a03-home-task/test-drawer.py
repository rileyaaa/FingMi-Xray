from pathlib import Path
import runpy,unittest
HERE=Path(__file__).resolve().parent
D=runpy.run_path(str(HERE/"drawer.py"))
ROOT=HERE
S=runpy.run_path(str(ROOT/"test-task-gate.py"))
L="com.android.launcher3"; WIN=("abc",L,".uioverrides.QuickstepLauncher")
T0=D["G"]["activity"](S["dump"]())
T1=D["G"]["activity"](S["dump"](state="DESTROYED",app="null"))

def layout(focus=0,*,duplicate=False,stale_package=False,wrong_grid=False,clipped=False):
    node=lambda i,tag,body: f'<node package="{L}" bounds="[0,0][800,640]" resource-id="{L}:id/{i}" {tag}>'+body+'</node>'
    icons=[]
    for i,name in enumerate(("Settings", "Clock", D["CARD_LABEL"],"Calculator")):
        if duplicate and i==0:name=D["CARD_LABEL"]
        a=i*180; b=a+157 if not(clipped and i==2) else 850
        pack="com.android.systemui" if stale_package and i==2 else L
        icons.append(f'<node package="{pack}" bounds="[{a},35][{b},250]" resource-id="{L}:id/icon" '
                     f'class="android.widget.TextView" clickable="true" enabled="true" focusable="true" '
                     f'focused="{str(focus==i).lower()}" text="{name}"/>')
    return '<hierarchy>'+node("root","",node("apps_view","",node("wrong" if wrong_grid else "apps_list_view","",''.join(icons))))+'</hierarchy>'

class Guest:
    def __init__(self,bad=""):
        self.bad=bad;self.keys=[];self.focus=0;self.started=False;self.returned=False
    def pid(self):return "990" if self.returned else ""
    def resolve_apps(self):return L if self.bad!="resolve" else "com.android.systemui"
    def dump_activity(self):
        return S["resumed"]() if self.returned and self.bad!="task" else (
               S["dump"](state="DESTROYED",app="null"))
    def clean_playback(self):return self.bad!="playing"
    def launcher_owner(self,x):
        assert x==L
        return WIN if self.bad!="owner" else None
    def apps_key_once(self,who):
        assert who==L and not self.started
        self.started=True;self.keys.append("ALL_APPS")
    def read_apps(self,who):
        assert self.started and who==L and not self.returned
        return WIN,layout(self.focus,duplicate=self.bad=="duplicate",wrong_grid=self.bad=="wrong",
                          stale_package=self.bad=="foreign",clipped=self.bad=="clip")
    def icon_key(self,win,key):
        assert win==WIN
        self.keys.append(key)
        if key=="DPAD_RIGHT":self.focus+=1 if self.bad!="skip" else 2
        else:
            assert key=="DPAD_CENTER" and self.focus==2
            self.returned=True
    def wait(self,pred,why,_):
        for _ in range(6):
            yes=pred()
            if yes:return yes
        raise ValueError(why)

class Normal(unittest.TestCase):
    def test_actual_card_semantics_control_three_normal_keys(self):
        g=Guest();facts=[]
        self.assertTrue(D["reenter"](g,L,T0,T1,"429",facts.append))
        self.assertEqual(g.keys,["ALL_APPS","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER"])
        self.assertEqual(facts,[D["FACT"]])
        self.assertNotIn("OVERVIEW",D["FACT"])
    def test_no_direct_launch_or_activation_if_wrong_source(self):
        for case in ("owner","resolve","playing"):
            g=Guest(case);facts=[]
            with self.subTest(case=case),self.assertRaises(ValueError): D["reenter"](g,L,T0,T1,"429",facts.append)
            self.assertEqual((g.keys,facts),([],[]))
        for case in ("duplicate","wrong","foreign","clip"):
            g=Guest(case);facts=[]
            with self.subTest(case=case),self.assertRaisesRegex(ValueError,"GRID_UNWITNESSED"):
                D["reenter"](g,L,T0,T1,"429",facts.append)
            self.assertEqual((g.keys,facts),(["ALL_APPS"],[]))
    def test_distinct_private_shape_categories_no_raw_content(self):
        evidence=D["grid_evidence"]
        for raw,owner,expected in (
            (layout(),None,"WINDOW"),("",WIN,"DUMP"),("<bad/>",WIN,"XML"),
            (layout().replace("apps_view","bad_pane"),WIN,"PANE"),
            (layout(wrong_grid=True),WIN,"GRID"),
            (layout(focus=-1),WIN,"FOCUS"),(layout(duplicate=True),WIN,"TARGET"),
            (layout(clipped=True),WIN,"GEOMETRY"),(layout(stale_package=True),WIN,"WINDOW"),
            (layout().replace("android.widget.TextView","unknown.widget.Class"),WIN,"CELL")):
            with self.subTest(expected=expected):
                self.assertEqual(evidence(raw,owner,L),(None,expected))
        one,good=evidence(layout(),WIN,L)
        self.assertIsNotNone(one)
        self.assertEqual(good,"OWNED")
        guest=Guest("duplicate");public=[]
        with self.assertRaisesRegex(ValueError,"^A03_LAUNCHER_GRID_UNWITNESSED_TARGET$"):
            D["reenter"](guest,L,T0,T1,"429",public.append)
        self.assertEqual((guest.keys,public),(["ALL_APPS"],[]))
    def test_skip_or_nonmatching_resumed_rejected(self):
        for case,end in (("skip","DPAD_RIGHT"),("task","DPAD_CENTER")):
            g=Guest(case);facts=[]
            with self.subTest(case=case),self.assertRaises(ValueError):D["reenter"](g,L,T0,T1,"429",facts.append)
            self.assertEqual(g.keys[-1],end)
            self.assertEqual(facts,[])
if __name__=="__main__":unittest.main(verbosity=2)
