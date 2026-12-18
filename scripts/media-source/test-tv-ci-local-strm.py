"""Real loopback/file/MP4 sidecar tests; only the Android transport is synthetic."""
from http.client import HTTPConnection
from pathlib import Path
import runpy
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
L = runpy.run_path(str(HERE / "tv-ci-local-strm.py"))
S = runpy.run_path(str(HERE / "tv-ci-source-storage.py"))
P = runpy.run_path(str(HERE / "tv-ci-media-proof.py"))
PKG, SYS = L["PKG"], S["SYS"]
TOKEN = "0123abcd4567eeee"
SESSION_HEAD = "MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"


class Clock:
    def __init__(self):
        self.at = time.monotonic()
    def __call__(self):
        # A real socket callback and host sample are ordered in this timeline.
        self.at += .001
        return self.at
    def sleep(self, n):
        self.at += n


def fetch(port, path, *, method="GET", headers=None):
    h = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        h.request(method, path, headers=headers or {})
        r = h.getresponse()
        return r.status, r.read()
    finally:
        h.close()


class Fake:
    def __init__(self, fault=""):
        self.fault = fault
        self.clock = Clock()
        self.where, self.focus_token = "HomeActivity", "abc"
        self.flags, self.dirs, self.remotes, self.views, self.gets = [], set(), {}, [], []
        self.checked = False
        self.index = -1
        self.pub = 0
        self.port = None
        self.active_map = False
        self.reported = []
        self.ack_seen = False
        self.who = {"attempt": "1", "run": "1"}
        self.phase = "ANDROID_READY"

    def require(self, yes, why):
        if not yes:
            raise ValueError(why)

    def load(self):
        return dict(v=47, identity=self.who, phase=self.phase, tests={L["ABI"]:
            {"install": "VERIFIED", "cases": {L["CASE"]: "STARTED"}}})

    def adb(self, *a, timeout=4, check=True):
        self.flags.append(("adb", *a[:2]))
        if a == ("reverse", "--list"):
            return f"emulator {self.port} {self.port}" if self.active_map else ""
        if a[:2] == ("reverse", "--no-rebind"):
            assert not self.active_map and len(a) == 4 and a[2] == a[3]
            self.port = a[2]
            self.active_map = True
            return ""
        if a[:2] == ("reverse", "--remove"):
            assert a[2] == self.port
            self.active_map = False
            return ""
        if a[0] == "push":
            assert a[2] not in self.remotes and a[2].rsplit("/", 1)[0] in self.dirs
            self.remotes[a[2]] = Path(a[1]).read_bytes()
            return ""
        raise AssertionError(a[:2])

    def plane(self):
        if self.where == "Settings":
            focus = SYS + "/.Settings$AppManageExternalStorageActivity"
        elif self.where == "Foreign":
            focus = "android/.Other"
        else:
            focus = PKG + "/.ui.activity." + self.where
        return f" mCurrentFocus=Window{{{self.focus_token} u0 {focus}}}"

    def xml(self):
        a = SYS
        def node(extra, bounds="[0,0][200,70]"):
            return f'<node package="{a}" enabled="true" bounds="{bounds}" {extra}>'
        widget = node('class="android.widget.Switch" checkable="true" checked="' +
                      ("true" if self.checked else "false") + '"', "[100,20][190,65]")
        return ('<hierarchy rotation="0">'+node('text="FingMi-Xray"', "[0,100][200,145]")+"</node>"+
            node('focusable="true" clickable="true" focused="true"')+
            node('text="Allow access to manage all files"', "[0,5][95,40]")+"</node>"+
            widget+"</node></node></hierarchy>")

    def readback(self):
        if self.where != "VideoActivity" and not (self.fault=="active_after_exit" and self.pub):
            return "" if self.fault=="empty_after_exit" and self.pub else SESSION_HEAD
        self.pub += 1
        title = L["FIXTURES"][self.index][1]
        if self.fault == "wrong_title":
            title = "Unrelated"
        owner = 113 if self.fault == "wrong_pid" else 101
        pos = 1000 if self.fault == "frozen" else self.pub * 1050
        upd = 1000 if self.fault == "frozen" else 1000 + self.pub * 1000
        return (SESSION_HEAD + f"    Media3 {PKG}/Media3 (userId=0)\n"
                f"      ownerPid={owner}, ownerUid=10123, userId=0\n"
                f"      package={PKG}\n      active=true\n"
                f"      metadata: size=9, description={title}, null, null\n"
                f"      state=PlaybackState {{state=PLAYING(3), position={pos}, speed=1.0, updated={upd}}}\n")

    def request(self, *, before=False):
        path = self.views[-1][7:].removeprefix("/")
        out = self.remotes["/" + path]
        if self.index == 1 and self.fault == "stock_bom":
            # This is deliberately a stand-in for the separately reproduced
            # old parse outcome, not an execution of the Android player.
            assert out.startswith(b"\xef\xbb\xbf")
            return
        # The fake also models an over-eager GET/wrong partial body independent
        # of any playback/status; these reach the actual sidecar HTTP server.
        assert out.removeprefix(b"\xef\xbb\xbf").endswith(b"\r\n")
        url = out.decode("utf-8-sig").removesuffix("\r\n")
        base, route = url[7:].split("/", 1)
        host, p = base.split(":")
        assert host == "127.0.0.1" and int(p) == int(self.port.split(":")[1])
        if self.fault == "head_only":
            status, body = fetch(int(p), "/"+route, method="HEAD")
            assert status == 200 and not body
        elif self.fault == "range_hole":
            status, body = fetch(int(p), "/"+route, headers={"Range": "bytes=0-31"})
            assert status == 206 and len(body) == 32
        else:
            status, body = fetch(int(p), "/"+route)
            assert status == 200 and body[4:8] == b"ftyp"
        self.gets.append((self.index, before))

    def shell(self, *a, timeout=4, check=True):
        self.flags.append(("shell", *a[:2]) if a[0] != "input" else ("key", a[-1]))
        def result(text="", code=0):
            if check:
                assert code == 0
                return text
            return SimpleNamespace(stdout=text,returncode=code)
        if a[0] == "getprop":
            return result({"ro.build.version.sdk":"28" if self.fault=="api28" else "30",
                           "ro.kernel.qemu":"1","sys.boot_completed":"1"}[a[1]])
        if a[:2] == ("pidof", PKG):
            return result("101")
        if a[:2] == ("dumpsys", "window"):
            return result(self.plane())
        if a[:2] == ("dumpsys", "media_session"):
            return result(self.readback())
        if a == ("dumpsys", "activity", "activities"):
            p = "other.sample" if self.fault == "wrong_permission_target" else PKG
            return result(f" intent={{act={S['SYSTEM_ACTION']} dat=package:{p} }}")
        if a[:3] == ("cmd", "package", "resolve-activity"):
            assert "-p" in a and a[-1] == PKG and a[4:6] == ("-a", L["ACTION"])
            who = "android/.Other" if self.fault=="wrong_resolver" else L["COMPONENT"]+"ExternalActivity"
            return result("priority=0 preferredOrder=0 match=0x608000 specificIndex=-1 isDefault=true\n"+who)
        if a[:3] == ("am","start","-W"):
            assert a == ("am","start","-W","-a",S["SYSTEM_ACTION"],"-d","package:"+PKG)
            self.where = "Settings"
            return result("Status: ok")
        if a[:2] == ("am","start"):
            assert "-n" not in a and a[2:5] == ("-a",L["ACTION"],"-d")
            assert a[6:10] == ("-t", "text/plain", "-p", PKG)
            self.views.append(a[5])
            self.index += 1
            self.pub = 0
            started="Starting: Intent { act=android.intent.action.VIEW typ=text/plain pkg="+PKG+" (has extras) }"
            if self.fault=="bad_ack":
                return result("Status: timeout")
            if self.fault=="android_error_zero":
                return result(started+"\nError: Activity not started, you do not have permission to access it.")
            if self.fault=="no_forward":
                return result(started)
            if not self.checked:
                self.where = "Settings"
                if self.fault=="early_get":
                    self.request(before=True)
            else:
                self.where = "VideoActivity"
                self.request()
            return result(started)
        if a[0] == "test":
            assert a[1] in ("-e","-L")
            return result(code=0 if a[1]=="-e" and (a[2] in self.remotes or a[2] in self.dirs) else 1)
        if a[0] == "mkdir":
            self.dirs.add(a[1])
            return result()
        if a[0] == "rmdir":
            assert not any(path.startswith(a[1]+"/") for path in self.remotes)
            self.dirs.remove(a[1])
            return result()
        if a[:2] == ("uiautomator","dump"):
            assert self.where=="Settings"
            self.remotes[a[2]]=self.xml()
            return result()
        if a[0]=="cat":
            return result(self.remotes[a[1]])
        if a[:2]==("rm","-f"):
            assert "atlas-l04-" in a[2]
            self.remotes.pop(a[2], None)
            return result()
        if a[0]=="sha256sum":
            return result(L["sha256"](self.remotes[a[1]]).hexdigest()+"  "+a[1])
        if a[:3]==("input","dpad","keyevent"):
            if a[3]=="KEYCODE_DPAD_CENTER":
                assert self.where=="Settings"
                self.checked = not self.checked
            elif a[3]=="KEYCODE_BACK":
                if self.where=="Settings" and self.checked:
                    self.where = "Foreign" if self.fault=="wrong_window" else "VideoActivity"
                    self.request()
                elif self.where=="Settings":
                    self.where="HomeActivity"
                else:
                    assert self.where=="VideoActivity"
                    self.where="HomeActivity"
            else:
                raise AssertionError(a)
            return result()
        raise AssertionError(a)

    def tv(self):
        return dict(shell=self.shell,adb=self.adb,require=self.require,REPORT=self)

    def run(self):
        # No Android here. Stub just the network-namespace shape witnessed
        # by the outer signed runner; the sockets/HTTP bodies are all real.
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                L["socket"],"if_nameindex",return_value=[(1,"lo")]):
            return L["run"](self.tv(),Path(tmp),self.reported.append,version=47,
                            deadline=self.clock()+400,clock=self.clock,sleep=self.clock.sleep)


class Scenario(unittest.TestCase):
    def fault(self, mode, why, phases=()):
        dev = Fake(mode)
        with self.assertRaisesRegex(ValueError, why):
            dev.run()
        self.assertEqual(dev.reported, list(phases))
        self.assertFalse(dev.active_map or dev.remotes or dev.dirs or dev.checked)
        return dev

    def test_two_files_real_loopback_same_bytes_and_cleanup(self):
        dev = Fake()
        self.assertTrue(dev.run())
        self.assertEqual(dev.reported, [x[2] for x in L["FIXTURES"]] + [L["CLEAN"]])
        self.assertEqual(dev.gets, [(0,False),(1,False)])
        self.assertFalse(dev.active_map or dev.remotes or dev.dirs or dev.checked)
        self.assertEqual(dev.flags.count(("key","KEYCODE_DPAD_CENTER")),2)
        self.assertEqual(len(dev.views),2)
    def test_old_BOM_no_body_keeps_only_plain(self):
        self.fault("stock_bom","STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED",(L["FIXTURES"][0][2],))
    def test_early_GET_before_permission_back(self):
        d=self.fault("early_get","STRM_GET_PREDATES_ACTION")
        self.assertEqual(d.gets,[(0,True)])
    def test_wrong_window_cannot_get_attributed(self):
        d=self.fault("wrong_window","STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED")
        self.assertEqual(d.gets,[(0,False)])
    def test_window_replaced_during_read(self):
        d=Fake("changed_window")
        # Change the owned window after the first valid publication.
        original=d.readback
        d.readback=lambda: original() if d.pub!=1 else replace_focus(d,original)
        with self.assertRaisesRegex(ValueError,"STRM_PLAY_WINDOW_CHANGED"):
            d.run()
        self.assertFalse(d.reported or d.active_map or d.remotes or d.dirs or d.checked)
    def test_exit_requires_release_not_only_home(self):
        self.fault("active_after_exit","STRM_EXIT_SESSION_NOT_RELEASED")
    def test_empty_dump_is_not_player_release(self):
        self.fault("empty_after_exit","STRM_EXIT_SESSION_NOT_RELEASED")
    def test_wrong_pid(self):
        self.fault("wrong_pid","STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED")
    def test_wrong_title(self):
        self.fault("wrong_title","STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED")
    def test_unchanged_publication_never_passes(self):
        self.fault("frozen","STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED")
    def test_head_is_not_a_body(self):
        self.fault("head_only","STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED")
    def test_range_with_open_hole_is_not_full_body(self):
        self.fault("range_hole","STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED")
    def test_wrong_resolver_no_activity_send(self):
        self.assertEqual(self.fault("wrong_resolver","STRM_VIEW_RESOLVER_NOT_WITNESSED").views,[])
    def test_activity_ack_failed_never_grant(self):
        d=self.fault("bad_ack","STRM_VIEW_DISPATCH_UNWITNESSED")
        self.assertNotIn(("key","KEYCODE_DPAD_CENTER"),d.flags)
    def test_android_can_report_error_with_zero_exit_and_starting_prefix(self):
        d=self.fault("android_error_zero","STRM_VIEW_DISPATCH_REJECTED")
        self.assertEqual(len(d.views),1)
        self.assertFalse(any(op[0]=="key" for op in d.flags))

    def test_shell_dispatched_not_enough_to_claim_actual_forward(self):
        d=self.fault("no_forward","STORAGE_PERMISSION_SURFACE_NOT_RUN")
        self.assertEqual(len(d.views),1)
        self.assertFalse(any(op[0]=="key" for op in d.flags))

    def test_wrong_permissions_screen_zero_keys(self):
        d=self.fault("wrong_permission_target","STORAGE_PERMISSION_TARGET_NOT_RUN")
        self.assertFalse(any(op[0]=="key" for op in d.flags))
    def test_api28_does_not_create_fixtures_or_send_view(self):
        d=self.fault("api28","STRM_NOT_RUN_WRONG_GUEST")
        self.assertFalse(any(op[0]=="adb" for op in d.flags))
    def test_wrong_receipt_no_transport_at_all(self):
        d=Fake();d.phase="RUNNER_READY"
        with self.assertRaisesRegex(ValueError,"STRM_NOT_RUN_WRONG_CASE_OR_BUDGET"):
            d.run()
        self.assertEqual(d.flags,[])
    def test_clip_real_h264_36_seconds(self):
        raw=L["make_clip"]()
        with tempfile.TemporaryDirectory() as tmp:
            clip=Path(tmp)/"synthetic.mp4"
            clip.write_bytes(raw)
            ff=subprocess.check_output(
                ("ffprobe","-v","error","-count_frames","-show_entries",
                 "stream=codec_name,nb_read_frames:format=duration",
                 "-of","default=nw=1",str(clip)),stderr=subprocess.DEVNULL,timeout=10)
        self.assertIn(b"codec_name=h264",ff)
        self.assertIn(b"nb_read_frames=288",ff)
        self.assertIn(b"duration=36.000000",ff)
    def test_complete_ranges_and_cleanliness_via_real_HTTP(self):
        d=Fake(); raw=L["make_clip"]()
        bridge=L["Limits"](d.tv(),time.monotonic,time.sleep,time.monotonic()+20).view()["adb"]
        with L["server"](bridge,raw,TOKEN,time.monotonic) as (port,j):
            path=L["media_path"](TOKEN,0)
            self.assertEqual(fetch(port,path+"/wrong")[0],404)
            j.arm(0)
            e=len(raw)//2
            self.assertEqual(fetch(port,path,headers={"Range":f"bytes=0-{e-1}"}),(206,raw[:e]))
            self.assertFalse(j.witness(0,time.monotonic()))
            self.assertEqual(fetch(port,path,headers={"Range":f"bytes={e}-"}),(206,raw[e:]))
            # The client can consume Content-Length before the server completes
            # flush() and records the last range. Wait for that actual event.
            end=time.monotonic()+1.
            while not j.witness(0,time.monotonic()) and time.monotonic()<end:
                time.sleep(.005)
            self.assertTrue(j.witness(0,time.monotonic()))
            self.assertFalse(j.witness(1,time.monotonic()))
        self.assertFalse(d.active_map)
    def test_body_not_before_first_sample(self):
        d=Clock(); j=L["Journal"](32,d)
        j.arm(0); before=d(); request=j.begin(0); j.sent(0,0,32,request)
        self.assertFalse(j.witness(0,before))
        self.assertTrue(j.witness(0,d()))


class Cutoff(Fake):
    def __init__(self, point):
        super().__init__()
        self.point = point
        self.jump = self.clock.at + L["ACTIVE"] + 1
        self.jumped = False

    def cross(self):
        assert not self.jumped
        self.jumped = True
        self.clock.at = self.jump

    def adb(self, *a, **kw):
        v = super().adb(*a, **kw)
        if a[:2] == ("reverse", "--no-rebind"):
            if self.point == "reverse":
                self.cross()
            if self.point == "reverse_unverified_ack":
                return "unverified"
        if a == ("reverse", "--list") and self.active_map and self.point == "reverse_ambiguous":
            return v.rsplit(" ", 1)[0] + " tcp:1024"
        return v

    def shell(self, *a, **kw):
        if (self.point == "mkdir_preexisting" and a[:2] == ("test", "-e") and
                a[2].startswith("/sdcard/Download/atlas-l04-") and a[2].count("/") == 3):
            self.dirs.add(a[2])
        if self.point == "xml_preexisting":
            if a[:2] == ("test", "-e") and a[2].endswith("/ui-1.xml"):
                self.remotes.setdefault(a[2], "do not remove")
            if a[0] == "rmdir" and any(x.startswith(a[1]+"/") for x in self.remotes):
                assert kw["check"] is False
                return SimpleNamespace(stdout="directory not empty",returncode=1)
        v = super().shell(*a, **kw)
        if a[0] == "mkdir":
            if self.point == "mkdir":
                self.cross()
            if self.point == "mkdir_unacknowledged":
                raise OSError("synthetic ACK lost")
        if (a[:2] == ("uiautomator", "dump") and not self.jumped and
                (self.point == "xml" or self.point == "xml_after_grant" and self.checked)):
            self.cross()
        return v


class CutoffCases(unittest.TestCase):
    def cutoff(self, point):
        d=Cutoff(point)
        with self.assertRaisesRegex(ValueError,"^STRM_DEADLINE$"):
            d.run()
        self.assertTrue(d.jumped)
        self.assertFalse(d.active_map or d.remotes or d.dirs or d.checked or d.reported)
        if point != "xml_after_grant":
            self.assertFalse(any(a[0]=="key" for a in d.flags))
        return d

    def test_checked_reverse_created_then_active_cut(self):
        d=self.cutoff("reverse")
        self.assertEqual(d.flags.count(("adb","reverse","--remove")),1)

    def test_checked_directory_created_then_active_cut(self):
        d=self.cutoff("mkdir")
        self.assertEqual(d.flags.count(("shell","rmdir",next(a[2] for a in d.flags if a[:2]==("shell","mkdir")))),1)

    def test_xml_created_then_active_cut(self):
        self.cutoff("xml")

    def test_xml_after_normal_grant_cutoff_also_revokes(self):
        d=self.cutoff("xml_after_grant")
        self.assertEqual(d.flags.count(("key","KEYCODE_DPAD_CENTER")),2)

    def test_lost_directory_ack_does_not_delete_unattributed_entry(self):
        d=Cutoff("mkdir_unacknowledged")
        with self.assertRaisesRegex(ValueError,"STRM_FIXTURE_CLEANUP_UNVERIFIED"):
            d.run()
        self.assertTrue(d.dirs)
        self.assertFalse(d.reported or d.active_map or d.remotes)
        self.assertFalse(any(x[:2]==("shell","rmdir") for x in d.flags))

    def test_preexisting_directory_does_not_get_removed(self):
        d=Cutoff("mkdir_preexisting")
        with self.assertRaisesRegex(ValueError,"STRM_FIXTURE_DIR_NOT_FRESH"):
            d.run()
        self.assertTrue(d.dirs)
        self.assertFalse(any(x[:2] in (("shell","mkdir"),("shell","rmdir")) for x in d.flags))
        self.assertFalse(d.reported or d.active_map or d.remotes)

    def test_occupied_xml_path_is_not_deleted(self):
        d=Cutoff("xml_preexisting")
        with self.assertRaisesRegex(ValueError,"STRM_FIXTURE_CLEANUP_UNVERIFIED"):
            d.run()
        self.assertEqual(list(d.remotes.values()),["do not remove"])
        self.assertTrue(next(iter(d.remotes)).endswith("/ui-1.xml"))
        self.assertFalse(d.active_map or d.reported or d.checked)
        self.assertFalse(any(x[:2]==("shell","uiautomator") for x in d.flags))

    def test_ambiguous_reverse_does_not_get_removed(self):
        d=Cutoff("reverse_ambiguous")
        with self.assertRaisesRegex(ValueError,"STRM_REVERSE_CLEANUP_UNVERIFIED"):
            d.run()
        self.assertTrue(d.active_map)
        self.assertFalse(d.reported or d.remotes or d.dirs)
        self.assertNotIn(("adb","reverse","--remove"), d.flags)

    def test_unverified_reverse_ack_does_not_mint_ownership(self):
        d=Cutoff("reverse_unverified_ack")
        with self.assertRaisesRegex(ValueError,"STRM_REVERSE_CLEANUP_UNVERIFIED"):
            d.run()
        self.assertTrue(d.active_map)
        self.assertFalse(d.reported or d.remotes or d.dirs)
        self.assertNotIn(("adb","reverse","--remove"),d.flags)


def replace_focus(dev, call):
    dev.focus_token = "abcd"
    return call()


if __name__ == "__main__":
    unittest.main(verbosity=2)
