"""A04 whole normal journey on fake ADB, real authored loopback and exact parsers."""
from pathlib import Path
from types import SimpleNamespace
import runpy
import subprocess
import time
import unittest
from xml.etree.ElementTree import Element

here=Path(__file__).resolve().parent
work=here.parent
def load(name):return runpy.run_path(str(here/name))
seed=load("home-history-stock.py")
md=load("home-history-seed-media.py")
proof=runpy.run_path(str(here.parent/"tv-ci-media-proof.py"))
keys=load("home-history-keys.py")
cat=load("home-history-seed.py")
modes=runpy.run_path(str(here.parent/"tv-ci-media.py"))
cat_bridge=load("test-home-history-seed.py")
home_bridge=load("test-home-history-keys.py")
media_bridge=load("test-home-history-seed-media.py")
file=load("test-home-history-fixture.py")
fixture=file["Actual"]
vod=file["V"]
store_path=work/"tv-ci-source-storage.py"
assert subprocess.check_output(["git","hash-object",str(store_path)]).decode().strip()=="fcbdbf4e575af0855982fe841a5784f4425327c6"
storage=runpy.run_path(str(store_path))
project=work/"v06-profile"
for name,sha in (("profile-journey.py","7060bbf2a782e011644ec40a8a1a2d9c9be955b7"),
                 ("session-release.py","a80be362c5a7d1dbcc74dd4f7367c38614170362")):
    assert subprocess.check_output(["git","hash-object",str(project/name)]).decode().strip()==sha
release=runpy.run_path(str(project/"session-release.py"))
service=runpy.run_path(str(project/"profile-journey.py"))["service_observation"]
PKG=seed["PKG"]; N=seed["MOVIES"]; SITE=seed["SITE"]
node=home_bridge["node"]

AB="MEDIA SESSION SERVICE (dumpsys media_session)\n\n0 sessions listeners.\nGlobal priority session is null\nUser Records:\nRecord for full_user=0\n"
AB+="  Volume key long-press listener: null\n  Volume key long-press listener package: \n  Media key listener: null\n  Media key listener package: \n"
AB+="  OnMediaKeyEventDispatchedListener: added 0 listener(s)\n  OnMediaKeyEventSessionChangedListener: added 0 listener(s)\n"
AB+="  Last MediaButtonReceiver: null\n  Media button session is null\n  Sessions Stack - have 0 sessions:\nAudio playback (lastly played comes first)\n"
SERVICE_HEADER="ACTIVITY MANAGER SERVICES (dumpsys activity services)\n"
assert release["complete_stack_absent"](AB,0) and service(SERVICE_HEADER+"  (nothing)\n")=="SERVICE_NOT_LISTED"

class Stop(ValueError):pass

class Fake:
    def __init__(self,s,get,*,fault=None):
        self.s,self.get,self.fault=s,get,fault
        self.t=time.monotonic();s.journal.clock=self.clock
        self.typ="HomeActivity";self.home="a001";self.w=self.home
        self.vod="";self.video="";self.selected=""
        self.focus=0;self.text="";self.history="top";self.typed=False
        self.settings_key="vod";self.full=False;self.frames=0;self.entered=[]
        self.actions=[];self.phases=[];self.released_n=0;self.long_n=0;self.media_bracket=[]
        addr="http://127.0.0.1:"+str(s.server_port)
        self.origin=addr;self.address=addr+seed["CONFIG"]
        self.category=cat_bridge["Guest"]("tab")
        self.tv={"Stop":Stop,"shell":self.sh,"wait":self.wait,"require":seed["must"]}
        model=self
        class Driver(storage["Driver"]):
            def snapshot(self,pkg=PKG,cls=None):
                owner=self.owns(pkg,cls)
                return storage["Surface"](owner,model.xml()) if owner else None
        self.driver=Driver(self.tv,self.t+520.);self.driver.pid="1234"
    def clock(self):return self.t
    def request(self,path):
        self.t+=.04
        status,body=self.get(self.s,path)
        if status!=200 or not body:raise AssertionError(("BODY",path,status))
        return body
    def wait(self,cb,reason,seconds):
        until=self.t+seconds
        while self.t<until:
            v=cb()
            if v is not None and v is not False:return v
            self.t+=.52
            # The real socket worker must be able to finish journaling
            # after the fake driver observed receipt of the last byte.
            time.sleep(.002)
        raise Stop(reason)
    def xml(self):
        if self.typ=="HomeActivity":
            result=home_bridge["screen"](self.history,moved_top=len(self.entered)<2)
            if not self.typed:
                for n in result:
                    if vod["belongs"](n,"title"):n.set("text","FongMi-Xray")
            if self.history=="top":
                roots=[n for n in result if n.get("clickable")=="true" and any(vod["belongs"](c,"text") for c in n)]
                for i,n in enumerate(roots):n.set("focused","true" if self.focus==i else "false")
            return result
        if self.typ=="VodActivity":return self.category.snap()[1]
        if self.typ=="SettingActivity":
            root=Element("hierarchy")
            if self.w=="a004":
                node(root,"text",self.text,"[20,30][500,144]",**{"class":"android.widget.EditText",
                    "focusable":"true","focused":"true" if self.settings_key=="edit" else "false"})
                node(root,"positive","確認","[30,242][220,330]",clickable="true",focusable="true",
                     focused="true" if self.settings_key=="positive" else "false")
            else:
                item=node(root,"vod",box="[10,20][700,200]",clickable="true",focusable="true",focused="true")
                node(item,"vodUrl",self.address if self.typed else "","[40,90][520,170]")
            return tuple(root.iter("node"))
        raise AssertionError(("XML",self.typ))
    def press(self,key,long):
        self.actions.append((self.typ,key,long));self.t+=.06
        if self.typ=="HomeActivity":
            if long:
                assert self.history=="card" and key=="DPAD_CENTER"
                self.long_n+=1;self.history="delete"
            elif self.history in ("delete","card") and key=="BACK":
                self.history="card" if self.history=="delete" else "top"
            elif key=="DPAD_DOWN" and self.history=="top" and len(self.entered)==2:
                self.history="card"
            elif key=="DPAD_RIGHT" and self.focus<5:self.focus+=1
            elif key=="DPAD_LEFT" and self.focus>0:self.focus-=1
            elif key=="DPAD_CENTER" and self.focus==5:
                self.typ,self.w="SettingActivity","a003"
            elif key=="DPAD_CENTER" and self.focus==0:
                self.vod="b00"+str(1+len(self.entered))
                self.typ,self.w="VodActivity",self.vod
                self.category=cat_bridge["Guest"]("tab")
                self.request(vod["API"]+"?ac=detail&t=1&pg=1")
            else:raise AssertionError(("HOME_KEY",key,self.focus,self.history))
        elif self.typ=="SettingActivity":
            if self.w=="a003" and key=="DPAD_CENTER":
                self.w="a004";self.settings_key="edit"
            elif self.w=="a004" and self.settings_key=="edit" and key=="DPAD_DOWN":
                self.settings_key="positive"
            elif self.w=="a004" and self.settings_key=="positive" and key=="DPAD_CENTER":
                assert self.text==self.address
                self.request(seed["CONFIG"]);self.request(vod["API"])
                self.w="a003";self.typed=True;self.settings_key="vod"
            elif self.w=="a003" and key=="BACK":self.typ,self.w,self.focus="HomeActivity",self.home,0
            else:raise AssertionError(("SETTINGS_KEY",key,self.w,self.settings_key))
        elif self.typ=="VodActivity":
            if key=="DPAD_CENTER" and self.category.focus in N:
                self.selected=self.category.focus
                self.entered.append(self.selected)
                self.video="c00"+str(len(self.entered))
                self.typ,self.w,self.full="VideoActivity",self.video,False
                j=N.index(self.selected)
                self.request(vod["API"]+"?ac=detail&ids="+("atlas-north","atlas-south")[j])
            elif key=="BACK":self.typ,self.w,self.focus="HomeActivity",self.home,0
            else:self.category.press(("1234",self.w,PKG,".ui.activity.VodActivity"),key)
        elif self.typ=="VideoActivity":
            if key=="DPAD_CENTER" and not self.full:
                j=N.index(self.selected)^(1 if self.fault=="wrong-body" else 0)
                self.request(md["CLIPS"][j]);self.full=True;self.frames=0
            elif key=="BACK" and self.full:
                self.full=False
            elif key=="BACK" and not self.full:
                self.typ,self.w="VodActivity",self.vod
            else:raise AssertionError(("VIDEO_KEY",key,self.full))
    def sh(self,*args,timeout=8,check=True):
        self.t+=.01
        def ret(v=""):return v if check else SimpleNamespace(returncode=0,stdout=v)
        if args==("pidof",PKG):return ret("1234")
        if args==("dumpsys","window"):
            return ret(f"mCurrentFocus=Window{{{self.w} u0 {PKG}/.ui.activity.{self.typ}}}")
        if args[:3]==("input","dpad","keyevent"):
            return ret(self.press(args[-1].removeprefix("KEYCODE_"),"--longpress" in args) or "")
        if args[:2]==("input","text"):
            if self.settings_key!="edit":raise AssertionError("SOURCE_WRONG_FOCUS")
            if args[2]=="h" and not self.text:
                self.text="http://"
            else:self.text+=args[2]
            return ret()
        if args==("dumpsys","media_session"):
            if self.typ=="VideoActivity" and self.full:
                self.frames+=1
                self.media_bracket.append(self.selected)
                other=N[1-N.index(self.selected)] if self.fault=="wrong-title" else self.selected
                return ret(media_bridge["state"](other,pos=1200+600*self.frames,updated=6000+600*self.frames))
            assert self.typ=="HomeActivity"
            return ret(AB)
        if args==("dumpsys","activity","services",PKG+"/.service.PlaybackService"):
            assert self.typ=="HomeActivity"
            self.released_n+=1
            return ret(SERVICE_HEADER+("  (nothing)\n" if self.fault!="service-retained" else
                       f"  User 0 active services:\n  * ServiceRecord{{ab u0 {PKG}/.service.PlaybackService}}\n"
                       "    app=ProcessRecord{abc}\n    created=-12s started=true connections=1\n"))
        raise AssertionError(("SHELL",args))
    def controls(self,mode,*,timeout):
        if mode=="A04_HISTORY_HELD_OK":
            assert self.typ=="HomeActivity" and self.history=="card" and self.long_n==0
            self.actions.append(("HomeActivity","DPAD_CENTER",True))
            self.long_n+=1;self.history="delete"
            return True
        if mode=="OWNED_FULLSCREEN":return self.typ=="VideoActivity" and self.full
        title=next((n for n in N if seed["MODE"][n]==mode),None)
        assert title is not None and self.typ=="VideoActivity"
        if self.full:return modes["parse_control_output"](mode,wire["reply"]("VOD_DETAIL_NOT_READY",witnessed=False))
        code="A04_N:" if title==N[0] else "A04_S:"
        if self.fault=="wrong-wire":code="A04_S:" if code=="A04_N:" else "A04_N:"
        return modes["parse_control_output"](mode,wire["reply"](code+wire["CORE"]))
    def run(self):
        inst=seed["Normal"](self.tv,vod,cat,md,keys,proof,release,service,self.driver,self.controls,
                            cut=self.t+505.,clock=self.clock)
        return inst.run(self.origin,self.s.journal,self.phases.append)

CORE="VOD_DETAIL_READY;7;123;L;episode,E1,51,118,117,164;20,10,420,55/24,100,422,183/24,205,422,264/33,215,138,249/165,215,220,249/51,118,117,164/134,118,200,164/219,118,285,164"
def reply(code,*,witnessed=True):
    return SimpleNamespace(returncode=0,stdout="INSTRUMENTATION_STATUS: probe="+code+
        "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal="+("WITNESSED" if witnessed else "NO_MATCH")+
        "\nINSTRUMENTATION_CODE: "+("-1" if witnessed else "0")+"\n")

wire={"CORE":CORE,"reply":reply}

class All(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.setUpClass.__func__(cls)
    mini=fixture.mini
    get=fixture.get
    def test_ordinary_actions_and_two_title_releases_before_history(self):
        with self.mini() as s:
            d=Fake(s,self.get)
            self.assertTrue(d.run())
            self.assertEqual(d.entered,list(reversed(N)))
            self.assertEqual(d.phases,list(keys["PHASES"]))
            self.assertEqual((d.released_n,d.long_n,d.history),(4,1,"top"))
            self.assertEqual(set(d.media_bracket),set(N))
            self.assertEqual(d.actions[-4:],[("HomeActivity","DPAD_DOWN",False),("HomeActivity","DPAD_CENTER",True),
                                            ("HomeActivity","BACK",False),("HomeActivity","BACK",False)])
    def test_source_success_is_not_media_release_or_history_success(self):
        for fault,expected in (("wrong-body","A04_SEED_MEDIA_NOT_WITNESSED"),("wrong-title","A04_SEED_MEDIA_NOT_WITNESSED"),
                               ("wrong-wire","PROTOCOL"),("service-retained","A04_SEED_EXIT_SESSION_AND_SERVICE_RELEASE")):
            with self.subTest(fault=fault),self.mini() as s:
                d=Fake(s,self.get,fault=fault)
                with self.assertRaisesRegex(ValueError,r"^"+expected+r"$"):d.run()
                self.assertEqual(d.entered,[N[1]])
                self.assertEqual((d.long_n,d.phases),(0,[]))
                self.assertTrue(d.typed)
                if fault=="wrong-wire":
                    self.assertNotIn(("VideoActivity","DPAD_CENTER",False),d.actions)

if __name__=="__main__":unittest.main(verbosity=2)
