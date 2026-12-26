from pathlib import Path
import runpy
import subprocess
import unittest
from types import SimpleNamespace

D=Path(__file__).resolve().parent
NEW=runpy.run_path(str(D/'tv-ci-background.py'))
BEFORE=NEW
FX=runpy.run_path(str(D/'test-tv-ci-background.py'))
PROOF=FX['PROOF']
Stop=FX['Stop']
BASE=FX['Fake']
FRAMES=NEW['OFF_RETURN_FOCUSED_FRAMES']
PURPOSES=(
 ("pidof",NEW['PKG']),("dumpsys","activity","activities"),("dumpsys","window","displays"),
 ("cat","/proc/uptime"),("dumpsys","media_session"),("cat","/proc/uptime"),("dumpsys","activity","services",NEW['SERVICE']),
 ("pidof",NEW['PKG']),("dumpsys","activity","activities"),("dumpsys","window","displays"))
assert tuple(" ".join(t) for t in PURPOSES)==tuple(k[1] for k in FRAMES)

class Paired(BASE):
    def __init__(self,condition="normal"):
        super().__init__()
        self.condition=condition;self.rounds=0;self.serial=0;self.frames=0;self.writes=0
    def value(self,args):
        if args==("dumpsys","media_session"):
            self.rounds+=1
        if args==("cat","/proc/uptime"):
            return f"{self.now:.2f} 0.00"
        if args==("dumpsys","window","displays"):
            return "WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n  Display: mDisplayId=0 stacks=1\n"+super().shell("dumpsys","window")
        return super().shell(*args)
    def shell(self,*args,**kw):
        if args==("sh","-c",NEW['OFF_RETURN_FOCUSED_SCRIPT']):
            self.frames+=1
            self.now+=(0.69 if self.rounds else 0.04)
            parts=[]
            for n,(label,_) in enumerate(FRAMES):
                if self.condition=="slow_guest" and self.frames==2:self.now+=1.07
                self.now+=0.025
                content=self.value(PURPOSES[n])
                if self.condition=="late_pid" and label=="PID_AFTER":content="999"
                if self.condition=="late_task" and label=="ACTIVITY_AFTER":content=content.replace("abcd","321")
                if self.condition=="late_window" and label=="WINDOW_AFTER":content=content.replace("bcd","eee")
                if self.condition=="new_session" and label=="MEDIA":content=content.replace("AtlasRecord","NewRecord")
                if self.condition=="new_service" and label=="SERVICE":content=content.replace("beef","aa22")
                if self.condition=="missing_piece" and label=="SERVICE":continue
                if self.condition=="wrong_item" and label=="MEDIA":content=content.replace(NEW["VOD"]["EPISODES"][1],NEW["VOD"]["EPISODES"][2])
                if self.condition=="one_state" and label=="MEDIA":content=FX["media"](3,2910,12009)
                parts.append(NEW["OFF_RETURN_PREFIX"]+label+"\n"+content.strip("\n"))
            end="" if self.condition=="no_end" else "\n"+NEW["OFF_RETURN_END"]
            return "\n"+"\n".join(parts)+end
        assert args in PURPOSES or args==("dumpsys","window"), f"no equivalent read-only command: {args!r}"
        self.serial+=1
        self.now+=(0.69 if self.rounds else 0.04)
        return self.value(args)
    def run_tail(self,mode):
        c=BEFORE if mode=="old" else NEW
        kw={} if mode=="old" else dict(bundled_off_return=True,gap_note=lambda _:None)
        t=c['Lifecycle'](self.tv,PROOF,self.owner,clock=self.clock,**kw)
        t.task=c['Record']('abcd',c['component'](c['VIDEO']),17)
        m=c['episode_read'](PROOF,FX['media'](2,2800,11900))
        t.record=(m.owner,m.record_tag)
        t.service=('beef','42')
        prior=c['Point'](m,11.9)
        return t.advance('foreground',after=prior,accept=lambda p:t.follows(prior,p,5200),
                         off_return_note=self.report.append)
class Tests(unittest.TestCase):
    def test_same_read_wall_budget_atomic_bundle(self):
        old=Paired()
        with self.assertRaisesRegex(Stop,"BG_OFF_RETURN_PUBLICATION_GAP"):old.run_tail("old")
        self.assertEqual((old.rounds,old.serial,old.frames),(2,16,0))
        new=Paired();stage=new.run_tail("new")
        self.assertEqual((new.rounds,new.serial,new.frames),(2,0,2))
        self.assertGreater(stage.media.position,2800)
        self.assertLess(new.now-12.0,3)
    def test_actual_guest_stall_does_not_relax_duration(self):
        f=Paired("slow_guest")
        with self.assertRaisesRegex(Stop,"BG_OFF_RETURN_PUBLICATION_GAP|BG_OFF_RETURN_BUDGET_EXPIRED"):
            f.run_tail("new")
    def test_same_owned_pid_task_window_service_record_and_item(self):
        for n,want in [('late_window','BG_SURFACE_CHANGED'),('late_task','BG_ACTIVITY_REPLACED'),
                       ('late_pid','BG_PID_REPLACED'),('new_session','BG_RECORD_CHANGED'),
                       ('new_service','BG_RECORD_CHANGED'),('wrong_item','BG_SESSION_REPLACED')]:
            with self.subTest(n=n),self.assertRaisesRegex(Stop,want):Paired(n).run_tail("new")
    def test_incomplete_normal_shell_replies_cannot_pass(self):
        for n in ("missing_piece","no_end"):
            with self.subTest(n=n),self.assertRaisesRegex(Stop,"BG_OFF_BUNDLE_UNWITNESSED"):Paired(n).run_tail("new")
        self.assertIsNone(NEW["split_off_return"]("x"* (5* NEW["MAX_DUMP"]+1),focused=True))
    def test_same_playing_publication_is_not_progress(self):
        with self.assertRaisesRegex(Stop,"BG_OFF_RETURN_BUDGET_EXPIRED|BG_PLAYBACK_NOT_ADVANCING"):
            Paired("one_state").run_tail("new")
    def test_live_default_display_not_historical_or_another_display(self):
        prefix="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n"
        row=f"    mCurrentFocus=Window{{bcd u0 {NEW['VIDEO']}}}"
        base=prefix+"  Display: mDisplayId=0 stacks=1\n"+row
        self.assertEqual(NEW["live_default_window_owner"](base),("bcd",NEW["component"](NEW["VIDEO"])))
        self.assertEqual(NEW["live_default_window_owner"](base.replace("stacks=1","stacks=1 mSingleTaskInstance")),("bcd",NEW["component"](NEW["VIDEO"])))
        for raw in (base.replace("mDisplayId=0","mDisplayId=2"),row,base+"\n  Display: mDisplayId=1 stacks=0",
                    prefix+row+"\n  Display: mDisplayId=0 stacks=1",base+"\n"+row,base.replace("mCurrentFocus=Window","mCurrentFocus=Other")):
            with self.subTest(raw=raw):
                self.assertIsNone(NEW["live_default_window_owner"](raw))

    def test_gap_fact_only_owned_clock_witness(self):
        P=NEW["Point"]
        def point(stamp,span):
            return P(SimpleNamespace(updated=stamp,position=stamp-10000),(stamp-10000)/1000,guest_wire=span)
        anchor=point(10000,(10000,10020)); stale=point(10000,(13400,13420))
        end=point(16100,(16100,16130)); later=point(13000,(13400,13450))
        f=NEW["off_gap_fact"]
        self.assertEqual(f(anchor,[],end),"OFF_GAP_INTERMEDIATE_SAMPLE_UNWITNESSED")
        self.assertEqual(f(anchor,[stale],end),"OFF_GAP_NOMINAL_WINDOW_STILL_OLD")
        self.assertEqual(f(anchor,[later],end),"OFF_GAP_INTERMEDIATE_PUBLICATION_OBSERVED")
        self.assertEqual(f(anchor,[point(10000,None)],end),"OFF_GAP_GUEST_CLOCK_UNWITNESSED")
        self.assertEqual(f(anchor,[point(10000,(10010,10040))],end),"OFF_GAP_GUEST_CLOCK_UNWITNESSED")
        self.assertEqual(NEW["guest_media_span"]("13.41 20.00","13.42 20.00",later.media),(13410,13429))
        for a,b in (("13.41 20.00","13.40 20.00"),("13.41 20.00","14.42 20.00"),("13.41 20.00","12.00 20.00"),("bad","13.41 20.00")):
            self.assertIsNone(NEW["guest_media_span"](a,b,later.media))
    def test_gap_diagnostic_preserves_first_edge_and_observed_position(self):
        def point(dt,pos,host):
            return NEW["Point"](SimpleNamespace(updated=10000+dt,position=4000+pos),
                                host,guest_wire=(10000+dt,10010+dt))
        anchor=point(0,0,0)
        end=point(6300,6260,6.3)
        for dt,pos,host,reason in (
                (199,0,0.3,"STARTUP_ONLY"),(200,250,0.19,"HOST_PAIR_TOO_CLOSE"),
                (200,0,0.2,"LATER_POSITION_UNCHANGED"),(6000,249,6,"LATER_PROGRESS_BELOW_250MS"),
                (6000,250,6,"INTERMEDIATE_PUBLICATION_OBSERVED")):
            sample=point(dt,pos,host)
            self.assertEqual(NEW["off_gap_fact"](anchor,[point(50,0,0.05),sample],end),"OFF_GAP_"+reason)

    def test_actual_late_publication_keeps_failure_and_one_diagnostic(self):
        class GapTrace(Paired):
            def __init__(self,invalid_clock):
                super().__init__()
                self.invalid_clock=invalid_clock
                self.notes=[]
            def value(self,args):
                if args==("dumpsys","media_session"):
                    self.rounds+=1
                    return FX["media"](3,9000,18100) if self.now>=18.25 else FX["media"](3,2900,12000)
                if args==("cat","/proc/uptime") and self.invalid_clock:
                    return "not a clock"
                return super().value(args)
            def execute(self):
                c=NEW
                t=c["Lifecycle"](self.tv,PROOF,self.owner,clock=self.clock,bundled_off_return=True,gap_note=self.notes.append)
                t.task=c["Record"]("abcd",c["component"](c["VIDEO"]),17)
                m=c["episode_read"](PROOF,FX["media"](2,2800,11900))
                t.record=(m.owner,m.record_tag);t.service=("beef","42")
                prior=c["Point"](m,11.9)
                return t.advance("foreground",after=prior,accept=lambda p:t.follows(prior,p,5200),
                                 off_return_note=self.report.append)
        for invalid,expected in ((False,"OFF_GAP_NOMINAL_WINDOW_STILL_OLD"),(True,"OFF_GAP_GUEST_CLOCK_UNWITNESSED")):
            trial=GapTrace(invalid)
            with self.subTest(invalid=invalid),self.assertRaisesRegex(Stop,"^BG_OFF_RETURN_PUBLICATION_GAP$"):
                trial.execute()
            self.assertEqual(trial.notes,[expected])
            self.assertEqual(trial.report,[])
            self.assertEqual(trial.ops,[])

    def test_actual_posix_shell_dry_parse(self):
        self.assertAllowed()
        r=subprocess.run(['/bin/sh','-n','-c',NEW['OFF_RETURN_FOCUSED_SCRIPT']],capture_output=True,check=True,timeout=2)
        self.assertEqual(r.stderr,b"")
    def assertAllowed(self):
        shell=NEW["OFF_RETURN_FOCUSED_SCRIPT"].splitlines()
        self.assertEqual(shell[0],"set -e")
        self.assertEqual(shell[2::2],[" ".join(args) for args in PURPOSES])
        self.assertEqual(len(shell),22)
if __name__=="__main__":unittest.main(verbosity=2)
