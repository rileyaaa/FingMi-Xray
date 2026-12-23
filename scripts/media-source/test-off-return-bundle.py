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
FRAMES=NEW['OFF_RETURN_FRAMES']
PURPOSES=(
 ("pidof",NEW['PKG']),("dumpsys","activity","activities"),("dumpsys","window"),
 ("dumpsys","media_session"),("dumpsys","activity","services",NEW['SERVICE']),
 ("pidof",NEW['PKG']),("dumpsys","activity","activities"),("dumpsys","window"))
assert tuple(" ".join(t) for t in PURPOSES)==tuple(k[1] for k in FRAMES)

class Paired(BASE):
    def __init__(self,condition="normal"):
        super().__init__()
        self.condition=condition;self.rounds=0;self.serial=0;self.frames=0;self.writes=0
    def value(self,args):
        if args==PURPOSES[3]:
            self.rounds+=1
        return super().shell(*args)
    def shell(self,*args,**kw):
        if args==("sh","-c",NEW['OFF_RETURN_SCRIPT']):
            self.frames+=1
            self.now+=(0.69 if self.rounds else 0.04)
            parts=[]
            for n,(label,_) in enumerate(FRAMES):
                if self.condition=="slow_guest" and self.frames==2:self.now+=1.07
                self.now+=0.025
                content=self.value(PURPOSES[n])
                if self.condition=="late_pid" and n==5:content="999"
                if self.condition=="late_task" and n==6:content=content.replace("abcd","321")
                if self.condition=="late_window" and n==7:content=content.replace("bcd","eee")
                if self.condition=="new_session" and n==3:content=content.replace("AtlasRecord","NewRecord")
                if self.condition=="new_service" and n==4:content=content.replace("beef","aa22")
                if self.condition=="missing_piece" and n==4:continue
                if self.condition=="wrong_item" and n==3:content=content.replace(NEW["VOD"]["EPISODES"][1],NEW["VOD"]["EPISODES"][2])
                if self.condition=="one_state" and n==3:content=FX["media"](3,2910,12009)
                parts.append(NEW["OFF_RETURN_PREFIX"]+label+"\n"+content.strip("\n"))
            end="" if self.condition=="no_end" else "\n"+NEW["OFF_RETURN_END"]
            return "\n"+"\n".join(parts)+end
        assert args in PURPOSES, f"no equivalent read-only command: {args!r}"
        self.serial+=1
        self.now+=(0.69 if self.rounds else 0.04)
        return self.value(args)
    def run_tail(self,mode):
        c=BEFORE if mode=="old" else NEW
        kw={} if mode=="old" else dict(bundled_off_return=True)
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
        self.assertIsNone(NEW["split_off_return"]("x"* (5* NEW["MAX_DUMP"]+1)))
    def test_same_playing_publication_is_not_progress(self):
        with self.assertRaisesRegex(Stop,"BG_OFF_RETURN_BUDGET_EXPIRED|BG_PLAYBACK_NOT_ADVANCING"):
            Paired("one_state").run_tail("new")
    def test_actual_posix_shell_dry_parse(self):
        self.assertAllowed()
        r=subprocess.run(['/bin/sh','-n','-c',NEW['OFF_RETURN_SCRIPT']],capture_output=True,check=True,timeout=2)
        self.assertEqual(r.stderr,b"")
    def assertAllowed(self):
        shell=NEW["OFF_RETURN_SCRIPT"].splitlines()
        self.assertEqual(shell[0],"set -e")
        self.assertEqual(shell[2::2],[" ".join(args) for args in PURPOSES])
        self.assertEqual(len(shell),18)
if __name__=="__main__":unittest.main(verbosity=2)
