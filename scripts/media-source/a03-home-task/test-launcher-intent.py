import runpy,pathlib,unittest
from types import SimpleNamespace as NS
D=pathlib.Path(__file__).resolve().parent
A=runpy.run_path(str(D/"launcher-intent.py"))
ORIGINAL=runpy.run_path(str(D/"test-device-adapter.py"))
Fake=ORIGINAL["Boundary"]
KEY=A["PKG"]
class Boundary(Fake):
    def __init__(self,issue=""):
        super().__init__()
        self.issue=issue;self.strict_launch=[]
        if issue=="not saved":self.d.unsaved=True
        if issue=="not dead":self.d.refuse_kill=True
        if issue=="new task":self.d.wrong_return=True
    def poll(self,*argv,timeout,check):
        a=argv[1:]
        ok=lambda x="":x if check else NS(returncode=0,stdout=x)
        if a[:4]==("cmd","package","resolve-activity","--brief") and "-p" in a:
            self.args.append(argv)
            assert a[4:8]==("--user","0","-a",A["MAIN"])
            assert a[8] in ("-c",) and a[10:]==("-p",KEY)
            n=a[9]
            assert n in (A["CATEGORY"],A["LEANBACK"])
            if self.issue=="no Leanback" and n==A["LEANBACK"]:return ok("No activity found")
            if self.issue=="wrong exported" and n==A["CATEGORY"]:return ok(KEY+"/.ui.activity.SettingActivity")
            if self.issue=="changed resolver" and self.d.mode=="GONE":return ok("No activity found")
            second="other.pkg/.Something\n" if self.issue=="ambiguous" else ""
            return ok("priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true\n"+second+A["ACT"]+"\n")
        if a[:2]==("am","start"):
            self.args.append(argv)
            self.asserted=(a==("am","start","-W","--user","0","-a",A["MAIN"],"-c",A["CATEGORY"],"-f",A["FLAGS"],"-n",A["ACT"]))
            assert self.asserted and self.d.mode=="GONE" and not check
            self.strict_launch.append(a)
            if self.issue=="bad ack":return ok("Warning: stale activity\nStatus: ok\nComplete")
            self.d.mode="RETURN"
            return ok("Starting: Intent { act="+A["MAIN"]+" }\nStatus: ok\nLaunchState: COLD\nActivity: "+A["ACT"]+"\nComplete")
        if self.d.mode=="RETURN" and a==("dumpsys","window","displays"):
            if self.issue=="foreign new window":return ok(ORIGINAL["display_dump"](ORIGINAL["LAUNCH_WIN"]))
            w=ORIGINAL["HOME_WIN"].replace("a07c0de","a407b2")
            return ok(ORIGINAL["display_dump"](w))
        if self.d.mode=="RETURN" and a==("pidof",KEY) and self.issue=="old PID":return ok("429")
        if a==("dumpsys","media_session") and (self.d.mode=="RETURN" and self.issue=="started media" or
            self.d.mode=="GONE" and self.issue=="pending media"):return ok("FOREIGN_SESSION")
        return super().poll(*argv,timeout=timeout,check=check)
    def driver(self):
        return A["LauncherIntent"](self.poll,(lambda payload,u:payload=="CLEAN_MEDIA" and u==0,
                 lambda payload:"RELEASED" if payload=="CLEAN_SERVICE" else "PRESENT"),
                 930.,980.,abi="arm64-v8a",clock=self.d.clock,sleep=lambda d:setattr(self.d,"t",self.d.t+d),interfaces={"lo"})
class Cases(unittest.TestCase):
    def check_one(self,issue,actions,phase_count):
        b=Boundary(issue);marks=[]
        def go():return A["practice"](b.driver(),marks.append,isolated=True,deadline=910.,clock=b.d.clock)
        if not issue:self.assertIs(go(),True)
        else:
            with self.assertRaisesRegex(ValueError,"^A03_LAUNCH_INTENT_"):go()
        self.assertEqual(b.d.keys,actions[:2])
        self.assertEqual(b.syskeys,(["HOME"] if actions else []))
        self.assertEqual(len(b.strict_launch),int(len(actions)==3))
        self.assertEqual(tuple(marks),A["PHASES"][:phase_count])
        packets=[x for x in b.args if x[:2]==("shell","am") and "kill" in x]
        self.assertTrue(all(p==("shell","am","kill","--user","0",KEY) for p in packets))
        self.assertFalse(any("force-stop" in x or "APP_SWITCH" in " ".join(x) or "uiautomator" in x for x in b.args))
    def test_normal_api30_framework_entry_no_task_or_activity_bypass(self):
        self.check_one("",["HOME","KILL_BG_STOCK_ONLY","START"],3)
    def test_wrong_resolver_never_backgrounds_or_kills(self):
        for issue in ("no Leanback","wrong exported","ambiguous"):
            with self.subTest(issue=issue):self.check_one(issue,[],0)
    def test_wrong_prior_state_never_launches(self):
        self.check_one("not saved",["HOME"],0)
        self.check_one("not dead",["HOME","KILL_BG_STOCK_ONLY"],0)
        for issue in ("changed resolver","pending media"):
            with self.subTest(issue=issue):self.check_one(issue,["HOME","KILL_BG_STOCK_ONLY"],1)
    def test_ack_alone_do_not_claim_own_resumption(self):
        for issue in ("bad ack","new task","foreign new window","old PID","started media"):
            with self.subTest(issue=issue):self.check_one(issue,["HOME","KILL_BG_STOCK_ONLY","START"],1)
if __name__=="__main__":unittest.main(verbosity=2)
