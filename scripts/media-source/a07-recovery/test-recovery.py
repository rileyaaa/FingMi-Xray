import hashlib
from pathlib import Path
import runpy
from types import SimpleNamespace as NS
import unittest

BASE=Path(__file__).resolve().parent.parent
R=runpy.run_path(str(BASE/"a07-recovery/hosted.py"))
M=runpy.run_path(str(BASE/"a07-local/test-journey.py"))
J=R["J"]
ABI=R["ABI"]
D=M["Fake"]
F=J["F"]
HOME=M["HOME"]
LIVE=M["LIVE"]
P=M["P"]

def attempt(d,read):
    def with_duration(mode,*,timeout):
        d.sleep(.18)
        return read(mode,timeout=timeout)
    return R["reject_empty"](d,d,with_duration,HOME,d.process,d.sess_absent,lambda z:z,d.clock)

class Rejection(unittest.TestCase):
    def test_only_exact_zero_and_known_good_file_inputs(self):
        path,loc,contents=R["inputs"]("c"*16,F["pinned_bytes"]())
        self.assertEqual(len(contents),4)
        self.assertEqual([len(contents[row[2]]) for row in loc],[0,11949])
        self.assertTrue(all(name.startswith(path+"/") for name in contents))
        for row in loc:
            for f,h in row[-1]:self.assertEqual(hashlib.sha256(contents[f]).hexdigest(),h)
            self.assertEqual(contents[row[1]].splitlines()[-1],"file://".encode()+row[2].encode())
        for wrong in (b"",F["pinned_bytes"]()+b"!",b"synthetic"):
            with self.assertRaisesRegex(ValueError,"ASSET_SCOPE"):R["inputs"]("c"*16,wrong)
        with self.assertRaisesRegex(ValueError,"PATH_SCOPE"):R["inputs"]("..",F["pinned_bytes"]())

    def test_error_and_normal_back_releases_full_stack(self):
        d=D();calls=[]
        def error(mode,*,timeout):calls.append(mode);return True
        owner,at=attempt(d,error)
        self.assertEqual((owner,d.keys),(LIVE,["HOME_LIVE_CENTER","BACK"]))
        self.assertGreaterEqual(at,10500)
        self.assertEqual(calls,[R["CODE"],R["CODE"],R["READY"]])

    def test_no_second_matching_error_no_back(self):
        for n in (0,1):
            d=D();calls=[]
            def error(mode,*,timeout):calls.append(mode);return len(calls)<=n
            with self.assertRaisesRegex(ValueError,"EMPTY_ERROR_NOT_WITNESSED"):attempt(d,error)
            self.assertEqual(d.keys,["HOME_LIVE_CENTER"])

    def test_stale_actor_and_existing_session_no_new_claim(self):
        d=D();d.stale_start=True
        with self.assertRaisesRegex(ValueError,"EMPTY_ENTRY_OWNER"):attempt(d,lambda mode,timeout:True)
        self.assertFalse(d.keys)
        d=D()
        def error(mode,timeout):d.status=HOME;return True
        with self.assertRaisesRegex(ValueError,"WINDOW_CHANGED"):attempt(d,error)
        self.assertEqual(d.keys,["HOME_LIVE_CENTER"])

    def test_error_view_alone_does_not_award_release(self):
        d=D();d.block_release=True
        with self.assertRaisesRegex(ValueError,"EMPTY_RELEASE_NOT_WITNESSED"):attempt(d,lambda mode,timeout:True)
        self.assertEqual(d.keys,["HOME_LIVE_CENTER","BACK"])

    def test_short_recovery_new_publication_not_v75_late_test(self):
        d=D();marks=[]
        self.assertTrue(J["watch"](d,d,(d.controls,d.parse,d.sess_absent,lambda x:x),M["location"](d),HOME,
                                   d.process,marks.append,200.,d.clock,short_recovery=True))
        self.assertIn(J["EARLY"],d.frames);self.assertNotIn(J["LATE"],d.frames)
        self.assertEqual(marks,[J["STEPS"][1]])
        d=D();original=d.parse
        def frozen(raw,title):
            item=original(raw,title)
            item.position=3000
            return item
        with self.assertRaisesRegex(ValueError,"RECOVERY_NOT_ADVANCING"):
            J["watch"](d,d,(d.controls,frozen,d.sess_absent,lambda y:y),M["location"](d),HOME,
                       d.process,lambda _:self.fail("false recovery"),200.,d.clock,short_recovery=True)
        self.assertNotIn("BACK",d.keys)

    def test_visible_info_does_not_trigger_early_or_blind_back(self):
        d=D();attempts=[]
        def control(mode,*,timeout):
            if mode==R["CODE"]:return True
            self.assertEqual(mode,R["READY"])
            self.assertEqual(d.keys,["HOME_LIVE_CENTER"])
            attempts.append(mode)
            return len(attempts)>=3
        attempt(d,control)
        self.assertEqual(d.keys,["HOME_LIVE_CENTER","BACK"])
        self.assertEqual(len(attempts),3)
        d=D()
        with self.assertRaisesRegex(ValueError,"EMPTY_EXIT_BANNER_NOT_SETTLED"):
            attempt(d,lambda mode,timeout:mode==R["CODE"])
        self.assertEqual(d.keys,["HOME_LIVE_CENTER"])

    def test_back_window_unwitnessed_is_not_picker_failure(self):
        d=D()
        def swallowed(owner,key):
            self.assertEqual((owner,key),(LIVE,"BACK"))
            d.keys.append(key)
        def unreadable(cls):
            if cls=="HomeActivity":raise ValueError("STORAGE_SURFACE_UNWITNESSED")
            return LIVE
        d.key=swallowed;d.screen=unreadable
        with self.assertRaisesRegex(ValueError,"EMPTY_BACK_HOME_UNWITNESSED"):
            attempt(d,lambda mode,timeout:True)
        self.assertEqual(d.keys,["HOME_LIVE_CENTER","BACK"])

    def test_packet_and_receipt_exact(self):
        mode=R["CODE"];code=M["MEDIA"]["parse_control_output"]
        raw=("INSTRUMENTATION_STATUS: probe="+mode+"\nINSTRUMENTATION_STATUS_CODE: 1\n"
             "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
        self.assertIs(code(mode,NS(returncode=0,stdout=raw)),True)
        self.assertIs(code(mode,NS(returncode=0,stdout=raw.replace(mode,J["EARLY"]))),False)
        self.assertIs(code(mode,NS(returncode=0,stdout=raw+"raw private path")),False)
        C=M["RECEIPT"]
        self.assertEqual(C["SCOPED_STEPS"][C[R["VERSION"]]],{R["CASE"]:R["STEPS"]})
        self.assertIn(C[R["VERSION"]],C["ARM64_TV_VERSIONS"])
        self.assertNotEqual(C[R["VERSION"]],C["A07_LOCAL_VERSION"])
if __name__=="__main__":unittest.main(verbosity=2)
