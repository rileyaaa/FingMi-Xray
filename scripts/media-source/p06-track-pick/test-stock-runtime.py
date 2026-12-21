import pathlib,sys,runpy,hashlib,contextlib,unittest
from types import SimpleNamespace as O
D=pathlib.Path(__file__).resolve().parent
S=runpy.run_path(str(D/"stock_runtime.py"))
V=runpy.run_path(str(D.parent/"tv-ci-vod.py"))
P=runpy.run_path(str(D.parent/"tv-ci-media-proof.py"))
C=runpy.run_path(str(D.parent/"tv-ci-vod-codec.py"))
# Expected API 30 MediaSessionRecord dump for the pinned Media3 1.11.1
# default ID. Keep this expectation independent from the code under test.
TAG="androidx.media3.session.id."
assert len(sys.argv)==3
media=pathlib.Path(sys.argv[1]).read_bytes()
mp4=pathlib.Path(sys.argv[2]).read_bytes()
sys.argv=[sys.argv[0]]
assert media.startswith(b"\x1a\x45\xdf\xa3")

def setup(fault=""):
    state=O(time=0.,kind="detail",modal_id=None,opens=0,selected=0,focus=0,events=[],tail_read=False, body=False)
    def sleep(s):state.time+=s
    S["stock_once"].__globals__["time"]=O(monotonic=lambda:state.time,sleep=sleep)
    def need(ok,why):
        if not ok:raise ValueError(why)
    def wait(predicate,why,seconds):
        for _ in range(1+int(seconds*2)):
            ok=predicate()
            if ok:return ok
            sleep(.5)
        raise ValueError(why)
    def current(tv,name):
        if name!="VideoActivity" or state.kind=="home":return None
        return state.modal_id or "basevideo"
    owner=O(pid="444",window="basevideo",verify=lambda _tv,_s:need(current(None,"VideoActivity")=="basevideo","WRONG_WMS"))
    def media_dump():
        pub=1000+int(state.time*850)
        tag=TAG+"other" if fault=="foreign_tag" or (fault=="retag" and state.opens) else TAG
        uid=20123 if fault=="reuid" and state.opens else 10123
        pid=445 if fault=="foreign_pid" else 444
        other_tag=TAG+"other" if fault=="mismatched_tag" else tag
        return (f"    {tag} com.fongmi.android.tv/{other_tag} (userId=0)\n"
                f"      ownerPid={pid}, ownerUid={uid}, userId=0\n"
                "      package=com.fongmi.android.tv\n"
                "      active=true\n"
                "      metadata: size=2, description=Atlas Series 593, Atlas Episode Two\n"
                f"      state=PlaybackState {{state=PLAYING(3), position={pub+1000}, speed=1.0, updated={pub}}}\n")
    def read_detail():
        return O(order=("Atlas Episode One","Atlas Episode Two","Atlas Episode Three")) if state.kind=="detail" else None
    def keys(name):
        state.events.append(name)
        if name=="DPAD_CENTER":
            if not state.body:state.body=True
            else:state.kind="fullscreen"
        elif name=="BACK":
            if state.kind=="fullscreen":state.kind="detail"
            elif state.kind=="detail":state.kind="home"
            else:raise AssertionError("extra Back")
        else:raise AssertionError(name)
    l={"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so","sys.boot_completed":"1"}
    def sh(*args,timeout,check=True):
        assert timeout>0
        if args[0]=="getprop":return l[args[1]]
        if args==("pidof",S["PKG"]):return "444"
        if args==("pm","list","instrumentation",S["MODULE"]):return f"instrumentation:{S['INST']} (target={S['MODULE']})"
        if args==("dumpsys","media_session"):return media_dump()
        if args[:5]==("am","instrument","-w","-r","-e"):
            assert state.modal_id
            mode=args[-2]
            if mode=="P06_FORMAT_PANEL_READ":
                answer="P06_FORMAT_PRIVATE;"+str(state.selected)+";"+str(state.focus)
            else:
                dest=("P06_FORMAT_AAC","P06_FORMAT_AC3","P06_FORMAT_EAC3").index(mode)
                if dest==state.focus:
                    answer="P06_FORMAT_ENTER_ACK";state.modal_id=None
                    if fault!="unchanged":state.selected=dest
                elif dest>state.focus:
                    state.focus+=1;answer="P06_FORMAT_NAV_DOWN"
                else:
                    state.focus-=1;answer="P06_FORMAT_NAV_UP"
            return O(returncode=0,stdout="INSTRUMENTATION_STATUS: probe="+answer+"\n"+
                     "\n".join(S["W"]["FINISH"])+"\n")
        raise AssertionError(args)
    def controls(mode,timeout):
        if mode=="OWNED_FULLSCREEN":return state.kind=="fullscreen" and state.modal_id is None
        if mode=="AUDIO":
            assert state.kind=="fullscreen" and state.modal_id is None
            state.opens+=1;state.modal_id="dialog"+str(state.opens);state.focus=state.selected
            return fault!="menu_unproven"
        raise AssertionError(mode)
    def back_modal(tv,key,reason):
        assert key=="BACK" and state.modal_id and current(None,"VideoActivity")!=owner.window
        state.events.append("AUDIO_MODAL_BACK")
        state.modal_id=None
    def probe_release(tv,vod,release,pid,cut):
        assert cut>state.time and pid==444 and state.kind=="home"
        state.tail_read=True
        return fault!="no_release"
    @contextlib.contextmanager
    def catalog(tv,vod,mp4_,asset,guard):
        assert guard is S["A"]["InitialCoverage"] and asset==media
        class Fake:
            def arm(self):pass
            def proved_initial_body(self):return state.body and fault!="bad_body"
        try:yield "http://127.0.0.1:9",Fake()
        finally:state.events.append("FIXTURE_RETIRED")
    v={"SHOW":"Atlas Series 593","EPISODES":("Atlas Episode One","Atlas Episode Two","Atlas Episode Three"),
       "show_catalog":lambda *_:owner,"direct_detail":lambda *_:(read_detail,keys),"prime_detail":lambda *_:None,
       "choose_dpad":lambda *_:None,"observed_episode":V["observed_episode"],
       "current_window":current,"dpad_key":back_modal}
    codec={"scope":C["scope"],"same":C["same"]}
    e={"choose":lambda *_:"EXO" if fault!="wrong_engine" else "MPV","active":lambda *_:True}
    ob={"only_loopback":lambda:True,"installed":lambda _sh,p:"1"*64 if p==S["PKG"] else "2"*64,
        "strict_release":probe_release}
    tv={"require":need,"wait":wait,"shell":sh}
    def run(emit):
        return S["stock_once"](tv,v,{"catalog":catalog},P,codec,e,{},controls,emit,mp4=mp4,media=media,
                               size=len(media),sha=hashlib.sha256(media).hexdigest(),deadline=300.,
                               expected_app_sha="1"*64,expected_helper_sha="2"*64,observe=ob)
    return state,run
class NormalStock(unittest.TestCase):
    def test_stock_launch_choices_then_ordinary_back(self):
        s,f=setup();out=[]
        self.assertTrue(f(out.append))
        self.assertEqual(tuple(out),S["J"]["STEP"])
        self.assertEqual(s.events.count("DPAD_CENTER"),2)
        self.assertEqual(s.events.count("BACK"),2)
        self.assertTrue(s.tail_read and s.events[-1]=="FIXTURE_RETIRED")
    def test_failed_earlier_gate_cannot_activate_choices(self):
        for kind in ("bad_body","wrong_engine","menu_unproven","unchanged"):
            s,f=setup(kind);out=[]
            with self.subTest(case=kind),self.assertRaises(ValueError):f(out.append)
            self.assertFalse(s.tail_read)
            self.assertNotIn(S["J"]["STEP"][-1],out)
    def test_wrong_record_and_pid_have_no_menu_or_credit(self):
        for fault,code in (("foreign_tag","VIDEO_OWNER"),("mismatched_tag","INITIAL_MEDIA"),("foreign_pid","INITIAL_MEDIA")):
            with self.subTest(fault=fault):
                s,f=setup(fault);out=[]
                with self.assertRaisesRegex(ValueError,code):f(out.append)
                self.assertEqual((s.opens,out,s.tail_read),(0,[],False))
                self.assertEqual(s.events[-1],"FIXTURE_RETIRED")
    def test_replaced_record_has_no_track_credit(self):
        for fault in ("retag","reuid"):
            with self.subTest(fault=fault):
                s,f=setup(fault);out=[]
                with self.assertRaisesRegex(ValueError,"EPISODE_NOT_ADVANCING"):f(out.append)
                self.assertEqual(s.opens,1)
                self.assertEqual(out,[])
                self.assertEqual(s.selected,0)
                self.assertFalse(s.tail_read)
    def test_strict_release_part_of_case(self):
        s,f=setup("no_release");out=[]
        with self.assertRaisesRegex(ValueError,"NORMAL_EXIT"):f(out.append)
        self.assertEqual(tuple(out),S["J"]["STEP"][:-1])
        self.assertEqual(s.events.count("BACK"),2)
unittest.main(verbosity=2)
