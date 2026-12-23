import hashlib
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace as NS
import unittest

BASE=Path(__file__).resolve().parent.parent
J=runpy.run_path(str(BASE/"a07-local/journey.py"))
H=runpy.run_path(str(BASE/"a07-local/hosted.py"))
F=J["F"]
P=J["PKG"]
HOME=("home",P,".HomeActivity")
LIVE=("live",P,".LiveActivity")
PICK=("pick",P,".FileActivity")
SET=("settings",P,".SettingActivity")
EDITOR=("editor",P,".SettingActivity")
SYS=("grant","com.android.settings","Settings")
STORAGE={"SYS":SYS[1],"rid":lambda n,x:n["id"]==x,"name":lambda n:n["name"]}
MEDIA=runpy.run_path(str(BASE/"tv-ci-media.py"))
RECEIPT=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
WHY="A07_LOCAL_TEST_POLL"
SHA="1"*64


class Fake:
    def __init__(self):
        self.now=10.;self.began=0.
        self.status=HOME;self.owner=(839,10002,0);self.process="839";self.rows={}
        self.position_offset=0;self.fixed_stamp=None;self.block_release=False
        self.stale_start=False;self.wrong_second_frame=False;self.wrong_title=False
        self.keys=[];self.frames=[];self.record="fingmi";self.flags=set()
        self.hooked=True;self.clean_flag=False;self.guest={};self.dirs=set()
    def clock(self):return self.now
    def owns(self,pkg,cls=None):
        return self.status if self.status[1]==pkg and (cls is None or self.status[2].endswith(cls)) else None
    def home_settings(self):self.status=SET
    def screen(self,cls):
        if not self.hooked or not self.status[2].endswith(cls):raise ValueError("BAD_SCREEN")
        return self.status
    def editor(self):self.status=EDITOR
    def editor_view(self):return (EDITOR,None) if self.status==EDITOR else None
    def choose(self,cond,cls,*,anchor):
        assert cls=="SettingActivity" and anchor is EDITOR and cond({"id":"choose"})
        self.keys.append("PICKER");self.status=SYS
    def permit(self,x):
        assert x is True and self.status is SYS
        self.keys.append("PERMIT");self.status=PICK
    def click(self,rule,*,cls,step,anchor):
        assert cls=="FileActivity" and self.status==PICK and anchor==PICK
        directory,playlist,*_=F["fixture_paths"]("b"*16)
        leaf= (directory if step=="DIR" else playlist).rsplit("/",1)[1]
        assert rule({"id":"name","name":leaf}) and not rule({"id":"name","name":leaf+"bad"})
        self.keys.append(step)
        if step=="SOURCE_FILE":self.status=SET
    def selected(self,uri,ready):
        expected=F["fixture_paths"]("b"*16)[3]
        if self.wrong_title or uri!=expected or not ready():raise ValueError("SELECTED_SOURCE_UNWITNESSED")
        assert self.status==SET
    def back_to_home(self):
        assert self.status==SET;self.status=HOME
    def home_function(self,name,hook):
        assert self.status==HOME and name=="live"
        hook();self.began=self.now;self.keys.append("HOME_LIVE_CENTER");self.status=LIVE
    def key(self,owner,key):
        assert self.status is owner is LIVE and key=="BACK"
        self.keys.append(key);self.status=HOME
    def sleep(self,s):self.now+=s
    def wait(self,fn,what,seconds):
        start=self.now
        while self.now-start<seconds:
            value=fn()
            if value:return value
            self.sleep(.80)
        raise ValueError(what)
    def controls(self,mode,*,timeout):
        assert self.status==LIVE
        self.frames.append(mode);self.sleep(.09)
        if mode=="LG_PLAYER":return True
        place=self.now-self.began
        if mode==J["LATE"] and self.wrong_second_frame:return False
        return mode==(J["EARLY"] if place<30 else J["LATE"])
    def ms(self):return int(self.now*1000)
    def sess_absent(self,raw,user):return user==0 and raw=="empty"
    def parse(self,raw,title):
        self.assert_parse=title
        ms=int((self.now-self.began)//3)*3000
        return NS(title="TITLE_OTHER" if self.wrong_title else "TITLE_MATCH",status="PLAYING",active=True,
                  owner=self.owner,speed=1.0,record_tag=self.record,position=ms+self.position_offset,
                  updated=int(self.began*1000)+ms if self.fixed_stamp is None else self.fixed_stamp)
    def sh(self,*a,timeout=5,check=True):
        if a==("cat","/proc/uptime"):return f"{self.now:.2f} 100.00"
        if a==("pidof",P):return self.process
        if a==("dumpsys","media_session"):
            return "empty" if self.status==HOME and not self.stale_start and not ("BACK" in self.keys and self.block_release) else "session"
        if a==("dumpsys","activity","services",J["SERVICE"]):return "PRESENT" if self.block_release else "RELEASED"
        if a[0]=="sha256sum":
            return hashlib.sha256(self.guest[a[1]]).hexdigest()+"  "+a[1]
        if a[0]=="test":
            yes=(a[2] in self.guest or a[2] in self.dirs) if a[1]=="-e" else False
            return NS(returncode=0 if yes else 1,stdout="")
        if a[0]=="mkdir":
            assert a[1] not in self.dirs
            self.dirs.add(a[1]);return NS(returncode=0,stdout="")
        if a[0]=="rm":
            self.guest.pop(a[-1],None);return ""
        if a[0]=="rmdir":
            assert not any(x.startswith(a[1]+"/") for x in self.guest)
            self.dirs.remove(a[1]);return ""
        raise AssertionError(a)
    def adb(self,op,src,dst,*,timeout):
        assert op=="push"
        self.guest[dst]=Path(src).read_bytes()+ (b"error" if "bad-transfer" in self.flags else b"")
    def activate_cleanup(self):self.clean_flag=True


def location(d):
    root,m3u,media,url,body=F["fixture_paths"]("b"*16)
    d.guest[m3u]=body
    d.guest[media]=b"FFmpeg content fixture supplied in real fixture test"
    return root,m3u,media,url,tuple((p,hashlib.sha256(d.guest[p]).hexdigest()) for p in (m3u,media))


def playback(d,marks):
    return J["watch"](d,d,(d.controls,d.parse,d.sess_absent,lambda x:x),location(d),HOME,d.process,
                      marks.append,200.,d.clock)


class Assertions(unittest.TestCase):
    def test_user_picker_only(self):
        d=Fake()
        self.assertEqual(J["choose"](d,STORAGE,location(d)),HOME)
        self.assertEqual(d.keys,["PICKER","PERMIT","DIR","SOURCE_FILE"])

    def test_wrong_source_not_a_pick(self):
        d=Fake();d.wrong_title=True
        with self.assertRaisesRegex(ValueError,"SELECTED_SOURCE_UNWITNESSED"):
            J["choose"](d,STORAGE,location(d))
        self.assertNotIn("HOME_LIVE_CENTER",d.keys)

    def test_playback_both_phases_and_back(self):
        d=Fake();facts=[]
        self.assertTrue(playback(d,facts))
        self.assertEqual(d.keys,["HOME_LIVE_CENTER","BACK"])
        self.assertTrue(J["EARLY"] in d.frames and J["LATE"] in d.frames)
        self.assertEqual(facts,[J["STEPS"][1]])

    def test_bad_late_frame_stale_clock_and_wrong_title_all_stop_before_back(self):
        for field,value in (("wrong_second_frame",True),("fixed_stamp",1),("wrong_title",True),
                            ("position_offset",-80000),("owner",(921,10002,0))):
            d=Fake();setattr(d,field,value);facts=[]
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"FRAME_UNWITNESSED"):
                playback(d,facts)
            self.assertEqual((d.keys,facts),(["HOME_LIVE_CENTER"],[]))

    def test_already_playing_never_injects_key(self):
        d=Fake();d.stale_start=True
        with self.assertRaisesRegex(ValueError,"PREEXISTING_SESSION"):
            playback(d,[])
        self.assertEqual(d.keys,[])

    def test_normal_back_without_release_does_not_verify_exit(self):
        d=Fake();d.block_release=True;facts=[]
        with self.assertRaisesRegex(ValueError,"RELEASE_NOT_WITNESSED"):
            playback(d,facts)
        self.assertEqual(facts,[J["STEPS"][1]])
        self.assertEqual(d.keys,["HOME_LIVE_CENTER","BACK"])

    def test_guest_byte_identity_and_cleanup(self):
        for bad in (False,True):
            d=Fake()
            if bad:d.flags.add("bad-transfer")
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as tmp:
                movie=Path(tmp)/"atlas-local.mp4";movie.write_bytes(b"generated-playback-fixture")
                def with_shelf():
                    with J["shelf"](d,d,"b"*16,movie,hashlib.sha256(movie.read_bytes()).hexdigest(),d.activate_cleanup) as paths:
                        self.assertEqual(len(d.guest),2)
                        self.assertEqual(d.status,HOME)
                        self.assertEqual(paths[3],F["fixture_paths"]("b"*16)[3])
                if bad:
                    with self.assertRaisesRegex(ValueError,"GUEST_BYTES_UNWITNESSED"):with_shelf()
                else: with_shelf()
                self.assertFalse(d.guest or d.dirs)
                self.assertTrue(d.clean_flag)

    def test_foreign_directory_is_never_removed(self):
        d=Fake();owned=F["fixture_paths"]("b"*16)[0];d.dirs.add(owned)
        with tempfile.TemporaryDirectory() as tmp:
            movie=Path(tmp)/"atlas-local.mp4";movie.write_bytes(b"bytes")
            with self.assertRaisesRegex(ValueError,"DIRECTORY_NOT_FRESH"):
                with J["shelf"](d,d,"b"*16,movie,hashlib.sha256(movie.read_bytes()).hexdigest(),d.activate_cleanup):
                    self.fail("foreign dir used")
        self.assertEqual(d.dirs,{owned})
        self.assertFalse(d.clean_flag)

    def test_screen_packets_exact(self):
        for mode in (J["EARLY"],J["LATE"]):
            good=("INSTRUMENTATION_STATUS: probe="+mode+"\nINSTRUMENTATION_STATUS_CODE: 1\n"
                  "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
            parse=MEDIA["parse_control_output"]
            self.assertIs(parse(mode,NS(returncode=0,stdout=good)),True)
            for v in (good.replace(mode,J["LATE"] if mode==J["EARLY"] else J["EARLY"]),good+"bogus\n",
                      good.replace("signal=WITNESSED","signal=NO_MATCH"),good[:100]):
                self.assertIs(parse(mode,NS(returncode=0,stdout=v)),False)
            self.assertIs(parse(mode,NS(returncode=1,stdout=good)),False)

    def test_distinct_receipt_contract(self):
        version=RECEIPT["A07_LOCAL_VERSION"]
        self.assertEqual(RECEIPT["SCOPED_STEPS"][version],{H["CASE"]:J["STEPS"]})
        self.assertEqual(RECEIPT["case_order"](version),(H["CASE"],))
        self.assertIn(version,RECEIPT["ARM64_TV_VERSIONS"])
        self.assertNotEqual(version,RECEIPT["A06_CACHE_VERSION"])

    def test_hosted_identity(self):
        def value(who,phase="ANDROID_READY",v=75,installed="NOT_RUN"):
            return NS(who=who,load=lambda:{"identity":who,"v":v,"phase":phase,"final":None,
                                           "tests":{"arm64-v8a":{"install":installed}}})
        who={"attempt":"1","job":"android-test"}
        def check(report,abi="arm64-v8a",pin=SHA,deadline=910.,interfaces=None):
            return H["attested"](RECEIPT,report,abi,pin,deadline,lambda:10.,{"lo"} if interfaces is None else interfaces)
        self.assertTrue(check(value(who)))
        for params in (
          (value(dict(who,attempt="2")),{}), (value(who,phase="AVD_READY"),{}),
          (value(who,v=74),{}),(value(who,installed="VERIFIED"),{}),
          (value(who),{"abi":"armeabi-v7a"}),(value(who),{"interfaces":{"lo","eth0"}}),
          (value(who),{"pin":"0"}),(value(who),{"deadline":1450.})
        ):
            self.assertFalse(check(params[0],**params[1]))

def test_direct_view_local_prerequisites():
    import subprocess,sys
    from pathlib import Path
    h=Path(__file__).resolve().parent/"direct-view"
    for case in ("test-direct-entry.py","test-direct-watch.py","test-direct-bridge.py","test-hosted.py"):
        rc=subprocess.run([sys.executable,"-I","-B",str(h/case)],check=False,capture_output=True,text=True,timeout=25)
        if rc.returncode:raise AssertionError((rc.stdout+rc.stderr)[-2300:])
        print(rc.stdout.rstrip(),flush=True)

if __name__=="__main__":
    test_direct_view_local_prerequisites()
    unittest.main(verbosity=2)
