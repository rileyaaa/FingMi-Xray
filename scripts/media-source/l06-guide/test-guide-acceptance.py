from contextlib import contextmanager,redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import runpy
import socket
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
H=Path(__file__).resolve().parent
L=runpy.run_path(str(H/"guide-acceptance.py"))
S=runpy.run_path(str(H.parent/"v06-profile/session-release.py"))
EMPTY="""MEDIA SESSION SERVICE (dumpsys media_session)

0 sessions listeners.
Global priority session is null
User Records:
Record for full_user=0
  Volume key long-press listener: null
  Volume key long-press listener package:\x20
  Media key listener: null
  Media key listener package:\x20
  OnMediaKeyEventDispatchedListener: added 0 listener(s)
  OnMediaKeyEventSessionChangedListener: added 0 listener(s)
  Last MediaButtonReceiver: null
  Media button session is null
  Sessions Stack - have 0 sessions:
Audio playback (lastly played comes first)
"""

class Stop(ValueError):pass

class FakeHome:
    def __init__(self,focus="settings",shift=False):
        self.focus=focus;self.shift=shift;self.keys=[];self.pid=50;self.view="HomeActivity";self.data=EMPTY
        self.label="Synthetic TV";self.t=1000.0
    def current(self,tv,view):
        return "a1" if self.view==view else None
    def shell(self,*a,**kwargs):
        if a[0]=="pidof":return str(self.pid)
        if a==("dumpsys","media_session"):return self.data
        raise AssertionError(a)
    def clock(self):
        self.t+=.21;return self.t
    def wait(self,p,label,count):
        for _ in range(4):
            v=p()
            if v:return v
        raise Stop(label)
    def ui(self):return self
    def node(self,n,key):
        self.change=self.shift
        if self.shift:self.pid=51
        return {"text":self.label}
    def state(self,n,source):
        if source!=self.label:return None
        return SimpleNamespace(roles=("vod","live","search","settings"),focus=self.focus)
    def key(self,tv,value,message):
        menu=("vod","live","search","settings")
        self.keys.append(value)
        if value=="DPAD_CENTER":
            if self.focus!="live":raise AssertionError("target not owned")
            self.view="LiveActivity"
        elif value=="DPAD_DOWN" and self.focus=="title":self.focus="vod"
        elif value in ("DPAD_LEFT","DPAD_RIGHT"):
            self.focus=menu[menu.index(self.focus)+(1 if value=="DPAD_RIGHT" else -1)]
        else:raise AssertionError(value)
    def handles(self):
        tv={"shell":self.shell,"ui":self.ui,"wait":self.wait,"Stop":Stop}
        vod={"current_window":self.current,"resource":self.node,"home_state":self.state,"dpad_key":self.key}
        live={"live_owner":lambda _tv:(self.pid,"b2") if self.view=="LiveActivity" else None}
        return tv,vod,live

class Main(unittest.TestCase):
    def test_closed_peer_is_a_separate_note_never_a_completed_body(self):
        case=L["CASES"][1]
        self.assertEqual(L["late_phase"]("OLD_BODY_FINISHED_B_RETAINED"),L["STEPS"][case][0])
        with self.assertRaisesRegex(ValueError,"^GUIDE_LATE_BODY_NOT_DELIVERED$"):
            L["late_phase"]("OLD_CONNECTION_CLOSED_B_RETAINED")
        with self.assertRaisesRegex(ValueError,"^GUIDE_LATE_NOTE_SCOPE$"):
            L["late_phase"]("unknown")

    def test_per_case_does_not_borrow_next_or_uninstall_budget(self):
        a,b=L["CASES"];now=2000.0
        ca=L["case_floor"](a);cb=L["case_floor"](b)
        self.assertIsNone(L["per_case_cut"](now+ca+40,now,a,b))
        self.assertGreaterEqual(L["per_case_cut"](now+ca+cb+L["STOCK_CLEAN"],now,a,b),now+ca)
        self.assertLessEqual(L["per_case_cut"](now+ca+cb+L["STOCK_CLEAN"],now,a,b),now+ca)
        self.assertIsNone(L["per_case_cut"](float("inf"),now,a,b))

    def test_cold_card_is_real_dpad_and_never_tap(self):
        for f,path in (("settings",["DPAD_LEFT","DPAD_LEFT","DPAD_CENTER"]),
                       ("title",["DPAD_DOWN","DPAD_RIGHT","DPAD_CENTER"])):
            tv=FakeHome(f)
            self.assertTrue(L["physical_live_card"](*tv.handles(),50,"Synthetic TV",1200.,clock=tv.clock))
            self.assertEqual(tv.keys,path)

    def test_pid_swap_never_arms_key(self):
        x=FakeHome(shift=True)
        with self.assertRaisesRegex(Stop,"GUIDE_HOME_NO_LIVE_CARD"):
            L["physical_live_card"](*x.handles(),50,"Synthetic TV",1200.,clock=x.clock)
        self.assertEqual(x.keys,[])

    def test_true_owned_home_needs_two_complete_releases(self):
        f=FakeHome();tv,vod,_=f.handles()
        release=L["release_reader"](tv,vod,S,clock=f.clock)
        self.assertIs(S["complete_stack_absent"](EMPTY,0),True)
        self.assertFalse(release(50))
        self.assertTrue(release(50))

    def test_truncated_stack_and_wrong_pid_never_show_release(self):
        f=FakeHome();tv,vod,_=f.handles()
        release=L["release_reader"](tv,vod,S,clock=f.clock)
        f.data=EMPTY.replace("Audio playback (lastly played comes first)","")
        self.assertFalse(release(50));self.assertFalse(release(50))
        f.data=EMPTY;f.pid=51
        self.assertFalse(release(50));self.assertFalse(release(50))


CI=runpy.run_path(str(H.parent/"tv-ci-receipt.py"))
PIN="1"*64
WHO={"run":"33221","attempt":"1","source":"5"*40,"job":"android-test"}
FIXED=H.parent/"p10-external/res/raw/p10_control.mp4"
SHA="e4783962a38e48275973b3826806e97cb4ecfab0b20802cbbe41bc28053e0f3f"

class CheckoutFixture(unittest.TestCase):
    def test_real_checkout_blob_not_a_private_receipt_and_digest_is_verified(self):
        exact=CI["read_fixed"]
        self.assertEqual(FIXED.stat().st_mode&0o777,0o644)
        with self.assertRaisesRegex(ValueError,"^RECEIPT_FILE$"):
            exact(FIXED,131732)
        data=L["authored_clip"](H.parent)
        self.assertEqual((len(data),hashlib.sha256(data).hexdigest()),(131732,SHA))
        with TemporaryDirectory(prefix="l06-existing-receipt-") as temp:
            private=Path(temp)/"receipt";private.write_bytes(b"private checkpoint")
            private.chmod(0o600)
            self.assertEqual(exact(private,42),b"private checkpoint")
            private.chmod(0o644)
            with self.assertRaisesRegex(ValueError,"^RECEIPT_FILE$"):exact(private,42)

    def test_tampered_short_or_oversized_clip_is_refused(self):
        original=FIXED.read_bytes()
        for data in (original[:-1],original+b"extra",original[:-1]+bytes([original[-1]^1])):
            with self.subTest(size=len(data)),TemporaryDirectory(prefix="l06-tampered-") as temp:
                p=Path(temp)/"p10-external/res/raw/p10_control.mp4"
                p.parent.mkdir(parents=True);p.write_bytes(data);p.chmod(0o644)
                with self.assertRaisesRegex(ValueError,"GUIDE_AUTHORED_FILE|GUIDE_AUTHORED_H264"):
                    L["authored_clip"](Path(temp))

    def test_directory_file_links_mode_and_fifo_are_refused(self):
        original=FIXED.read_bytes()
        for kind in ("directory","file","hardlink","mode","fifo"):
            with self.subTest(kind=kind),TemporaryDirectory(prefix="l06-type-") as temp:
                root=Path(temp).resolve()
                folder=root/"p10-external/res/raw";folder.parent.mkdir(parents=True)
                if kind=="directory":
                    safe=root/"other";safe.mkdir();folder.symlink_to(safe,target_is_directory=True)
                    (safe/"p10_control.mp4").write_bytes(original)
                else:
                    folder.mkdir();target=folder/"p10_control.mp4"
                    if kind in ("file","hardlink"):
                        outside=root/"unrelated";outside.write_bytes(original);outside.chmod(0o644)
                        if kind=="file":target.symlink_to(outside)
                        else:os.link(outside,target)
                    elif kind=="fifo":os.mkfifo(target,0o644)
                    else:target.write_bytes(original);target.chmod(0o600)
                with self.assertRaises((OSError,ValueError)):L["authored_clip"](root)

    def at_device_dispatch(self,implementation,root,report_dir):
        r=CI["Receipt"](report_dir,WHO);r.start(regression=True,guide_lifetime=True)
        for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
        called=[];reporter=lambda *a:called.append(a)
        def install(abi,apk,sha):
            self.assertEqual((abi,sha),("arm64-v8a",PIN));called.append("installed")
        @contextmanager
        def gateway(runner,*args):
            yield runner
        @contextmanager
        def helper(*args):
            yield lambda *a:True
        stock={"clean_handoff":lambda *a:True,"fresh":lambda *a:True,"line_gateway":gateway}
        def shell(*args,**kw):return ""  # fake stock boundaries only
        def warm(*args,**kwargs):
            self.assertEqual(hashlib.sha256(args[4]).hexdigest(),SHA);called.append("warm reach")
            for code in L["STEPS"][L["CASES"][0]]:args[-1](code)
            return True
        def late(*args,**kwargs):
            self.assertEqual(hashlib.sha256(args[3]).hexdigest(),SHA);called.append("late reach")
            args[-1]("OLD_BODY_FINISHED_B_RETAINED");return True
        m={"tv-ci-local-sources.py":stock,"tv-ci-live-guide.py":{},"tv-ci-vod.py":{},"tv-ci-source-storage.py":{},
           "tv-ci-guide-cross-day.py":{},"v06-profile/session-release.py":{}}
        f=implementation["batch"]; ns=f.__globals__
        implementation=ns["runpy"]
        def paths(name):
            return {"guide-cold-cache.py":{"run":warm},"guide-late-live.py":{"run":late}}[Path(name).name]
        runner={"shell":shell,"adb":reporter,"package_info":install,"Stop":Stop}
        drive=ns["drive"]
        inject={"script":lambda home,name:m[name],"drive":lambda *a:drive(*a,clock=lambda:1000.0,sleep=lambda _:None)}
        with patch.object(socket,"if_nameindex",lambda:((1,"lo"),)),patch.dict(ns,inject),             patch.object(implementation,"run_path",side_effect=paths),redirect_stdout(io.StringIO()):
            result=f(CI,{"PACKAGE":"synthetic-ui","helper":helper},runner,r,root/"arm64-v8a.apk",
                     "arm64-v8a",PIN,root,2200.0)
        return r.load(),called,result

    def test_full_batch_uses_exact_checkout_and_dispatches_both_cases(self):
        with TemporaryDirectory(prefix="l06-exact-stock-") as tmp:
            row,calls,remaining=self.at_device_dispatch(L,H.parent,Path(tmp)/"receipt")
            self.assertEqual(calls,["installed","warm reach","late reach"])
            self.assertEqual(remaining,[])
            arm=row["tests"]["arm64-v8a"]
            self.assertEqual(arm["apk_sha256"],PIN)
            self.assertEqual(tuple(arm["cases"]),L["CASES"])
            self.assertEqual(set(arm["cases"].values()),{"VERIFIED"})

    def test_untrusted_known_filename_fails_before_cases(self):
        with TemporaryDirectory(prefix="l06-fail-closed-") as tmp:
            root=Path(tmp).resolve()
            p=root/"p10-external/res/raw/p10_control.mp4"
            p.parent.mkdir(parents=True);p.write_bytes(b"not media");p.chmod(0o644)
            work=root/"receipt"
            with self.assertRaisesRegex(Stop,"^GUIDE_AUTHORED_H264_UNAVAILABLE$"):
                self.at_device_dispatch(L,root,work)
            item=CI["Receipt"](work,WHO).load()["tests"]["arm64-v8a"]
            self.assertEqual(item["apk_sha256"],PIN)
            self.assertEqual(item["cases"],{})

if __name__=="__main__":unittest.main(verbosity=2)
