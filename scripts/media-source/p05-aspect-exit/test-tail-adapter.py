from pathlib import Path
from types import SimpleNamespace as Obj
import hashlib,runpy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tail_adapter as a
ROOT=Path(__file__).resolve().parent.parent
fixture=ROOT/"tv-ci-vod.py"
raw=fixture.read_bytes()
assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()=="b19c2649afbb11804241f8d5191d5e21d24626e8"
VOD=runpy.run_path(str(fixture))
assert VOD["SHOW"]=="Atlas Series 593" and VOD["EPISODES"][1]=="Atlas Episode Two"
R=runpy.run_path(str(ROOT/"v06-profile/session-release.py"))
EMPTY="\n".join((R["PREFIX"],"","0 sessions listeners.","Global priority session is null",
                  "User Records:","Record for full_user=0",
                  *tuple(x+("0 listener(s)" if x.endswith("added ") else "null") for x in R["USER_FIELDS"]),
                  "  Sessions Stack - have 0 sessions:",R["AUDIO"]))
OWNED="\n".join(("    Player com.fongmi.android.tv/Player (userId=0)",
                  "      ownerPid=321, ownerUid=10023, userId=0",
                  "      package=com.fongmi.android.tv","      launchIntent=null",
                  "      mediaButtonReceiver=null","      active=false","      flags=0",
                  "      rating type=0","      controllers: 0","      state=STOPPED",
                  "      audioAttrs=null","      volumeType=1, controlType=0, max=100, current=50",
                  "      metadata: null","      queueTitle=null, size=0"))
RETAINED=EMPTY.replace("  Sessions Stack - have 0 sessions:", "  Sessions Stack - have 1 sessions:\n"+OWNED)
assert R["complete_stack_absent"](EMPTY,0)
assert R["app_absence_status"](RETAINED,0)=="OWN_STACK_RECORD"
P=Obj(owner=(321,10023,0),title="TITLE_MATCH",record_tag="test-session",status="PLAYING",
      speed=1.,active=True,updated=1000,position=12000)
def fakes(fault=""):
    x=Obj(t=0.,n=0,ops=[],last=0.,views=[],releases=0,seed=0)
    def pause(s):x.t+=s
    def cmd(*args,timeout,check=True):
        assert timeout>0
        x.ops.append(args)
        if args[0]=="pidof":return "321" if fault!="badpid" else "322"
        if args==("dumpsys","window"):
            if x.n<2:
                current="VideoActivity"
                token="ab05"
            else:
                current="HomeActivity" if fault!="bad-catalog" else "Another"
                token="cd07"
            window="mCurrentFocus=Window{"+token+" u0 "+a.PACKAGE+"/.ui.activity."+current+"}"
            if fault=="double-window":return window+"\n"+window
            return window
        if args[:2]==("am","instrument"):
            x.seed+=1
            return Obj(returncode=0,stdout="\n".join(a.WIRE) if fault!="seed" else "unexpected")
        if args[:2]==("input","dpad"):
            assert args==("input","dpad","keyevent","KEYCODE_BACK")
            x.n+=1
            return Obj(returncode=0 if fault!="key" else 1,stdout="")
        if args==("dumpsys","media_session"):return RETAINED if fault=="retained" else EMPTY.split(R["AUDIO"])[0] if fault=="session" else EMPTY
        if args[:3]==("dumpsys","activity","services"):
            x.releases+=1
            return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)" if fault!="service" else "cut off"
        raise AssertionError(args)
    def ctrl(mode,timeout):
        assert timeout>0
        x.views.append(mode)
        assert mode in ("OWNED_FULLSCREEN","VOD_DETAIL") # never the repeat ENGINE_CHECK_EXO or old aspect capture
        if mode=="OWNED_FULLSCREEN":return x.n==0 and fault!="initial"
        return Obj(detail=Obj(order=VOD["EPISODES"])) if x.n==1 and fault!="detail" else None
    vod=dict(VOD)
    if fault=="other-show":vod["SHOW"]="Former fixture"
    if fault=="other-episode":vod["EPISODES"]=(VOD["EPISODES"][0],VOD["EPISODES"][2],VOD["EPISODES"][1])
    io=Obj(pid=321,deadline=58.,sample=lambda:P)
    return x,lambda:a.owned_exit({"shell":cmd},vod,R,
                                ctrl,io,P,clock=lambda:x.t,sleep=pause)

class Test(unittest.TestCase):
    def test_success_once_without_reopening_engine(self):
        x,run=fakes()
        self.assertEqual(run(),"NORMAL_BACK_AND_RELEASE")
        self.assertEqual((x.n,x.seed,x.releases),(2,1,2))
    def test_fail_before_keys_no_fallback(self):
        for kind,reason in (("seed","SEED"),("badpid","PID"),("initial","INITIAL_FULL"),("double-window","INITIAL_VIDEO")):
            with self.subTest(case=kind):
                x,run=fakes(kind)
                with self.assertRaisesRegex(a.NotWitnessed,reason):run()
                self.assertEqual(x.n,0)
    def test_other_stock_show_or_second_episode_refused_before_helper_or_keys(self):
        for fault in ("other-show","other-episode"):
            x,run=fakes(fault)
            with self.assertRaisesRegex(a.NotWitnessed,"^P05_EXIT_SEED_TIME_OR_IDENTITY_NOT_RUN$"):run()
            self.assertEqual((x.ops,x.n,x.seed,x.releases),([],0,0,0))
    def test_no_ordinary_back_replay_or_false_empty(self):
        for kind,reason,keys in (("key","DISPATCH",1),("detail","DETAIL",1),("bad-catalog","CATALOG",2),
                                 ("session","RELEASE_DOUBLE",2),("retained","RELEASE_DOUBLE",2),("service","RELEASE_DOUBLE",2)):
            with self.subTest(case=kind):
                x,run=fakes(kind)
                with self.assertRaisesRegex(a.NotWitnessed,reason):run()
                self.assertEqual(x.n,keys)
unittest.main(verbosity=2)
