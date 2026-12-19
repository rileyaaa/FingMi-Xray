import re, runpy, pathlib, sys, unittest, xml.etree.ElementTree as E
from types import SimpleNamespace

HERE=pathlib.Path(__file__).resolve().parent
BASE=HERE.parent
V=runpy.run_path(str(BASE/"tv-ci-vod.py"))
Q=runpy.run_path(str(HERE/"settings-driver.py"))
S=runpy.run_path(str(HERE.parent/"tv-ci-source-storage.py"))
PKG=Q["PKG"]
HOME,SETTINGS,PLAYER,PRELOAD=(Q[s] for s in ("HOME","SETTINGS","PLAYER","PRELOAD"))
SOURCE=V["SOURCE"]
TOKENS={s:f"{i+16:x}ff" for i,s in enumerate((HOME,SETTINGS,PLAYER,PRELOAD))}
class Stop(ValueError):pass
def req(c,why):
    if not c:raise Stop(why)

def node(p=None,id=None,text="",bounds=(0,0,1280,720),click=False,focus=False,cls="android.widget.LinearLayout"):
    attrib={"package":PKG,"class":cls,"text":text,"enabled":"true","visible-to-user":"true","clickable":str(click).lower(),
      "focusable":str(click or id=="title").lower(),"focused":str(focus).lower(),
      "bounds":"[%d,%d][%d,%d]"%bounds}
    if id is not None:attrib["resource-id"]=PKG+":id/"+id
    return E.Element("node",attrib) if p is None else E.SubElement(p,"node",attrib)

class FakeAdb:
    def __init__(self,kind="normal"):
        self.kind=kind;self.activity=HOME;self.focus={HOME:"title",SETTINGS:"category",PLAYER:"engine",PRELOAD:"preload"}
        self.payload="";self.dups=[];self.keys=[];self.mutations=[]
        self.master=kind=="enabled";self.next=self.master or kind=="master_did_not_enable" and False
        self.ret=False;self.mark=False;self.hostlimit=100
    def state(self):
        root=node()
        cls=self.activity;focus=self.focus[cls]
        if cls==HOME:
            node(root,"title",SOURCE,(0,0,1000,65),focus=focus=="title")
            grid=node(root,"recycler",bounds=(0,80,1200,650))
            row=node(grid,"row_content",bounds=(0,80,1200,260),cls="androidx.leanback.widget.HorizontalGridView")
            for i,(role,txt) in enumerate((("vod","Vod"),("search","Search"),("setting","Setting"))):
                x=80+220*i
                card=node(row,bounds=(x,110,x+180,250),click=True,focus=focus==role)
                node(card,"text",txt,(x+30,150,x+150,188),cls="android.widget.TextView")
        else:
            rows=({SETTINGS:["category","player"],PLAYER:["engine","preload"],PRELOAD:["preload"]+(["preloadNext"] if self.master else [])})[cls]
            for i,id in enumerate(rows):
                y=70+120*i
                r=node(root,id,bounds=(50,y,900,y+90),click=True,focus=focus==id)
                if cls==PLAYER and id=="engine":
                    node(r,"engineText","MPV" if self.kind=="mpv" else "EXO",(175,y+15,550,y+75))
                if cls==PRELOAD:
                    label="關" if self.kind=="traditional" else "Off"
                    yes="開" if self.kind=="traditional" else "On"
                    state=self.master if id=="preload" else self.next
                    node(r,id+"Text",yes if state else label,(175,y+15,550,y+75))
                    if self.kind=="duplicate" and id=="preloadNext":node(r,id+"Text","On",(560,y+15,720,y+75))
        wrapper=E.Element("hierarchy",{"rotation":"0"});wrapper.append(root)
        return E.tostring(wrapper,encoding="unicode")
    def shell(self,*args,timeout=5,check=True):
        def reply(s="",rc=0):return s if check else SimpleNamespace(stdout=s,returncode=rc)
        if args==("pidof",PKG):
            return reply("593" if not self.mark else "594")
        if args==("dumpsys","window"):
            via=self.activity
            suffix="bad" if self.kind=="wrong_return" and self.ret and via==PLAYER else ""
            return reply(f"  mCurrentFocus=Window{{{TOKENS[via]+suffix} u0 {PKG}/.ui.activity.{via}}}")
        if args[:2]==("uiautomator","dump"):
            self.payload=self.state();self.dups.append(args[2])
            return reply(f"UI hierchary dumped to: {args[2]}")
        if args[0]=="cat":
            req(args[1] in self.dups,"bad xml")
            return reply(self.payload)
        if args[:2]==("rm","-f"):
            self.dups.remove(args[-1]);return reply()
        if args[:3]==("input","dpad","keyevent"):
            cls=self.activity;focus=self.focus[cls];key=args[-1].removeprefix("KEYCODE_")
            self.keys.append((cls,focus,key))
            if key=="BACK":
                self.activity={PRELOAD:PLAYER,PLAYER:SETTINGS,SETTINGS:HOME}[cls]
                self.ret=True;return reply()
            if cls==HOME:
                if key=="DPAD_DOWN" and focus=="title":self.focus[cls]="vod"
                elif key=="DPAD_RIGHT" and focus in ("vod","search"):
                    self.focus[cls]="setting" if self.kind=="skip_neighbor" or focus=="search" else "search"
                elif key=="DPAD_CENTER" and focus=="setting":
                    self.activity=SETTINGS;self.mark=self.kind=="wrong_pid"
                else:raise AssertionError((cls,focus,key))
            elif key=="DPAD_DOWN":
                self.focus[cls]={SETTINGS:"player",PLAYER:"preload",PRELOAD:"preloadNext"}[cls]
            elif key=="DPAD_CENTER":
                if cls==SETTINGS and focus=="player":self.activity=PLAYER
                elif cls==PLAYER and focus=="preload":self.activity=PRELOAD
                elif cls==PRELOAD and focus=="preload":
                    self.master=self.kind!="master_did_not_enable";self.mutations.append("master")
                elif cls==PRELOAD and focus=="preloadNext":
                    self.next=self.kind!="next_did_not_enable";self.mutations.append("next")
                else:raise AssertionError((cls,focus,key))
            else:raise AssertionError((cls,focus,key))
            return reply()
        raise AssertionError(args)
    def wait(self,p,reason,sec):
        for _ in range(6):
            if (value:=p()) is not None and value is not False:return value
        raise Stop(reason)
    def run(self,read_disabled=False):
        import time
        d=S["Driver"]({"shell":self.shell,"wait":self.wait,"require":req},time.monotonic()+100)
        d.pid="593"
        return Q["read_disabled" if read_disabled else "launch_and_verify"](d,V,SOURCE)

class Test(unittest.TestCase):
    def test_full_normal_from_clean_stock_through_true_driver(self):
        for label in ("normal","traditional"):
            with self.subTest(label=label):
                x=FakeAdb(label);self.assertEqual(x.run(),"EXO_AND_NEXT_PRELOAD_ON")
                self.assertEqual(x.mutations,["master","next"])
                self.assertEqual(x.activity,HOME);self.assertFalse(x.dups)
                self.assertEqual(sum(k[2]=="BACK" for k in x.keys),3)
    def test_already_on_does_not_give_an_extra_switch_press(self):
        x=FakeAdb("enabled");self.assertEqual(x.run(),"EXO_AND_NEXT_PRELOAD_ON")
        self.assertEqual(x.mutations,[]);self.assertFalse(x.dups)
    def test_skipped_focus_does_not_open_settings(self):
        x=FakeAdb("skip_neighbor")
        with self.assertRaisesRegex(ValueError,"HOME_FOCUS"):x.run()
        self.assertTrue(x.keys);self.assertFalse([k for k in x.keys if k[2]=="DPAD_CENTER"])
    def test_owner_change_after_key_stops(self):
        x=FakeAdb("wrong_pid")
        with self.assertRaisesRegex(ValueError,"STORAGE_SURFACE_UNWITNESSED"):x.run()
        self.assertEqual(x.mutations,[])
    def test_repeat_preload_read_is_only_observation(self):
        x=FakeAdb();self.assertEqual(x.run(True),"EXO_AND_PRELOAD_OFF")
        self.assertEqual(x.mutations,[]);self.assertEqual(x.activity,HOME)
        x=FakeAdb("enabled")
        with self.assertRaisesRegex(ValueError,"DEFAULT_PRELOAD_NOT_OFF"):x.run(True)
        self.assertEqual(x.mutations,[])
    def test_non_exo_is_not_forced_and_does_not_touch_switch(self):
        x=FakeAdb("mpv")
        with self.assertRaisesRegex(ValueError,"EXO_NOT_SELECTED"):x.run()
        self.assertEqual(x.mutations,[])
    def test_bad_ui_readback_does_not_report_enabled(self):
        for kind,err,mutations in (("master_did_not_enable","MASTER_DID_NOT_ENABLE",["master"]),("next_did_not_enable","NEXT_DID_NOT_ENABLE",["master","next"]),("duplicate","DUPLICATE_VALUE",["master"]),("wrong_return","PRELOAD_RETURN_OWNER",["master","next"])):
            with self.subTest(kind=kind):
                x=FakeAdb(kind)
                with self.assertRaisesRegex(ValueError,err):x.run()
                self.assertEqual(x.mutations,mutations)
                self.assertFalse(x.dups)
if __name__=="__main__":unittest.main(verbosity=2)
