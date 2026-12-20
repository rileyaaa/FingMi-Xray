from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import os
import runpy
import subprocess
import unittest
ROOT=Path(__file__).resolve().parent
C=runpy.run_path(str(ROOT/"snapshot.py"))
S=runpy.run_path(str(ROOT.parent/"tv-ci-source-storage.py"))
P=runpy.run_path(str(ROOT/"test-focus-evidence.py"))
H=runpy.run_path(str(ROOT/"test-pulse-drive.py"))
APP=C["APP"]; token="abc123"; owner=62
component=".ui.activity.VideoActivity"
WIN=("abc123",APP,component)
window=f"  mCurrentFocus=Window{{{token} u0 {APP}/{component}}}"
audio=P["dump"](P["line"](APP,P["A"],"GAIN"))
media=P["raw"]("PLAYING(3)",2500,81000)
values=(window,"62",audio,media,window,"62")
def proc(text,rc=0):return SimpleNamespace(stdout=text,returncode=rc)
def packet(parts=values, extra=""):
    return "".join(f"\n{tag}\n{x}" for (tag,_),x in zip(C["SLOTS"],parts))+"\n"+C["END"]+"\n"+extra
def check(txt,rc=0):
    return C["parse"](proc(txt,rc),WIN,owner,S["WIN"])

class Snapshot(unittest.TestCase):
    def test_exact_output_and_no_false_owners(self):
        self.assertEqual(check(packet()),(token,owner,audio.strip("\r\n"),media.strip("\r\n")))
        for i,replacement in ((0,"another"),(1,"620"),(4,window.replace(token,"def123")),
                              (5,"62 91"),(5,"63"),(0,window+"\n"+window)):
            with self.subTest(i=i,replacement=replacement):
                clone=list(values);clone[i]=replacement
                self.assertEqual(check(packet(clone)),"P06_SNAPSHOT_OWNER_CHANGED")
        self.assertEqual(check(packet(),rc=1),"P06_SNAPSHOT_SHELL_UNWITNESSED")
    def test_bad_boundary_and_malformed_none(self):
        for data in ("",packet(extra="blocked"),packet().replace(C["END"],""),
                "P06_OBS_UNKNOWN"+packet(),packet().replace("P06_OBS_PID_B","P06_OBS_PID_A"),
                packet(values[:4]+("",)),packet().replace("P06_OBS_AUDIO","P06_OBS_AUDIO\0"),
                packet().replace(audio,"a"*(1024*1024+1))):
            with self.subTest(n=len(data)):
                self.assertEqual(check(data),"P06_SNAPSHOT_PACKET_UNWITNESSED")
    def test_posix_shell_uses_only_fixed_commands_in_order(self):
        with TemporaryDirectory(prefix="p06-snapshot-") as d:
            root=Path(d)
            (root/"window").write_text(window)
            (root/"audio").write_text(audio)
            (root/"media_session").write_text(media)
            p=root/"pidof"
            p.write_text('#!/bin/sh\n[ "$#" = 1 ] && [ "$1" = com.fongmi.android.tv ] || exit 88\nprintf "%s" 62\n')
            p.chmod(0o700)
            p=root/"dumpsys"
            p.write_text('#!/bin/sh\n[ "$#" = 1 ] || exit 89\ncase "$1" in window|audio|media_session) cat "$P06_FIXTURE/$1";; *) exit 90;; esac\n')
            p.chmod(0o700)
            got=subprocess.run(["/bin/sh","-c",C["SCRIPT"]],env={"PATH":d+":/usr/bin:/bin","P06_FIXTURE":str(root)},
                               capture_output=True,text=True,check=True,timeout=5)
            self.assertEqual(check(got.stdout),(token,owner,audio.strip("\r\n"),media.strip("\r\n")))
            p.write_text("#!/bin/sh\nexit 91\n")
            got=subprocess.run(["/bin/sh","-c",C["SCRIPT"]],env={"PATH":d+":/usr/bin:/bin","P06_FIXTURE":str(root)},
                               capture_output=True,text=True,timeout=5)
            self.assertEqual(check(got.stdout,got.returncode),"P06_SNAPSHOT_SHELL_UNWITNESSED")
            self.assertNotIn(C["END"],got.stdout)
    def test_first_gate_stale_media_does_not_request_focus(self):
        d=H["Device"](); notes=[]
        def single(timeout):
            v=d.state(timeout)
            return v[0],v[1],audio,media
        with self.assertRaisesRegex(ValueError,"^P06_FIRST_STOCK_PLAYING_UNWITNESSED$"):
            H["D"]["run"](H["CFG"],deadline=90.,clock=d.clock,wait=d.wait,snapshot=single,pulse=d.pulse,
                          exit_normally=d.exit,audio=d.closed,emit=d.scores.append,diagnose=notes.append)
        self.assertIn("P06_BASELINE_PUBLICATION_STALE",notes)
        self.assertEqual((d.started,d.exits,d.scores),(0,0,[]))

if __name__=="__main__":unittest.main(verbosity=2)
