import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import wire as w

def output(s):
    return w.PAYLOAD+s+"\n"+"\n".join(w.FINISH)+"\n"

class Wire(unittest.TestCase):
    def reject(self,text,rc,mode):
        with self.assertRaisesRegex(ValueError,w.BLOCKED):w.frame(text,rc,mode)
    def test_three_distinct_finite_markers(self):
        mode="P06_FORMAT_AC3"
        for token,kind in w.KEYS.items():
            self.assertEqual(w.frame(output(token),0,mode),w.OneKey(kind))
            self.reject(output(token),0,"P06_FORMAT_PANEL_READ")
    def test_read_selection_is_not_focus(self):
        self.assertEqual(w.frame(output("P06_FORMAT_PRIVATE;0;1"),0,"P06_FORMAT_PANEL_READ"),w.Snapshot(0,1))
        self.reject(output("P06_FORMAT_PRIVATE;0;1"),0,"P06_FORMAT_AC3")
    def test_already_chosen_is_only_a_read(self):
        self.assertEqual(w.frame(output("P06_FORMAT_PRIVATE;1;0"),0,"P06_FORMAT_AC3"),w.Snapshot(1,0))
    def test_foreign_and_malformed(self):
        for i in ("P06_FORMAT_NAV_TAP","P06_FORMAT_PRIVATE;01;0","P06_FORMAT_PRIVATE;0;7",
                  "P06_FORMAT_PRIVATE;0;1;more","P06_FORMAT_PRIVATE;0;1\nFRAME", "é"):
            self.reject(output(i),0,"P06_FORMAT_PANEL_READ")
    def test_bad_exit_status_or_multiple_lines(self):
        out=output("P06_FORMAT_PRIVATE;0;1")
        for v,code in ((out,1),(out,False),(out.replace("WITNESSED","REFUSED"),0),
                       (out.replace("CODE: -1","CODE: 0"),0),(out+out,0)):
            self.reject(v,code,"P06_FORMAT_PANEL_READ")
    def test_known_cancel_envelope_is_reason_only_never_credit(self):
        for label in w.REASONS:
            key="P06_FORMAT_REJECT_"+label.removeprefix("P06_AUDIO_PANEL_")
            out=w.PAYLOAD+key+"\n"+"\n".join(w.FAIL_FINISH)+"\n"
            with self.subTest(label=label),self.assertRaisesRegex(ValueError,"^"+label+"$") as error:
                w.frame(out,0,"P06_FORMAT_PANEL_READ")
            self.assertEqual(w.safe_error(error.exception),label)
            self.reject(output(key),0,"P06_FORMAT_PANEL_READ")
        self.assertEqual(w.safe_error(ValueError("unexpected payload")),"P06_AUDIO_HELPER_RESULT_UNWITNESSED")
        self.reject(w.PAYLOAD+"P06_FORMAT_REJECT_UNKNOWN\n"+"\n".join(w.FAIL_FINISH)+"\n",
                    0,"P06_FORMAT_PANEL_READ")
        self.reject(w.PAYLOAD+"P06_FORMAT_PRIVATE;0;1\n"+"\n".join(w.FAIL_FINISH)+"\n",
                    0,"P06_FORMAT_PANEL_READ")
    def test_only_verified_reopen_after_center(self):
        before=w.Snapshot(0,1); entered=w.OneKey("CENTER"); new=w.Snapshot(1,1)
        self.assertEqual(w.after(before,entered,new,1),"P06_AUDIO_CHANGED_TRACK_READBACK")
        for a,b,c,target in ((before,entered,before,1),(new,entered,new,1),(before,w.OneKey("DOWN"),new,1),
                            (before,entered,w.Snapshot(2,1),1),(before,new,new,1)):
            with self.assertRaisesRegex(ValueError,w.BLOCKED):w.after(a,b,c,target)

unittest.main(verbosity=2)
