from pathlib import Path
import runpy
import unittest
from types import SimpleNamespace

p=runpy.run_path(str(Path(__file__).with_name("p10-frame-clock.py")))
encode=lambda obs:"P10_CLOCK_PRIVATE;"+"/".join(",".join(map(str,x)) for x in obs)
BASE={"first_updated":8000,"first_pos":23000,"back_tick":7920,"calibrated_before":8120,"calibrated_after":9800}
KNOWN=((8250,8270,93),(8500,8520,94),(8750,8770,95),(9000,9020,96),(9250,9270,97),(9500,9520,98))

class Witness(unittest.TestCase):
    def test_legitimate_same_clip_after_one_publication(self):
        self.assertEqual(p["private_ticks"](encode(KNOWN)),KNOWN)
        self.assertTrue(p["edge"](KNOWN,**BASE))
    def test_repeat_one_frame_cannot_masquerade_as_moving(self):
        self.assertFalse(p["edge"](tuple((a,b,93) for a,b,_ in KNOWN),**BASE))
    def test_wrong_capture_epoch_and_rewind_rejected(self):
        for options in (dict(first_pos=72000),dict(first_updated=6500),dict(calibrated_after=9430),
                        dict(calibrated_before=8450),dict(back_tick=8550)):
            self.assertFalse(p["edge"](KNOWN,**{**BASE,**options}))
        for obs in ((93,94,95,170,97,98),(93,94,95,94,97,98),(93,94,95,98,98,100)):
            self.assertFalse(p["edge"](tuple((x,y,v) for (x,y,_),v in zip(KNOWN,obs,strict=True)),**BASE))
    def test_it_cannot_borrow_wrong_mode_or_unbounded_wire(self):
        encoded=encode(KNOWN)
        for body in (encoded.replace("P10", "SPEED",1),encoded+"\n",encoded+" X",
                     encode(KNOWN[:4]),encoded.replace(",93",",340",1),encoded.replace("8270","8500",1)):
            self.assertIsNone(p["private_ticks"](body))
    def test_instrumentation_envelope_never_exposes_raw_capture(self):
        status="INSTRUMENTATION_STATUS: probe="+encode(KNOWN)+"\n"
        wire=status+"INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
        self.assertEqual(p["packet"](SimpleNamespace(returncode=0,stdout=wire)),KNOWN)
        for body in (wire.replace("WITNESSED","NO_MATCH"),wire+"arbitrary extra output",
                     wire.replace("P10_CLOCK_PRIVATE","BG_CLOCK_PRIVATE"),wire.replace("CODE: 1","CODE: 0")):
            self.assertIsNone(p["packet"](SimpleNamespace(returncode=0,stdout=body)))
        self.assertIsNone(p["packet"](SimpleNamespace(returncode=1,stdout=wire)))
    def test_zero_seek_can_still_prove_a_legitimate_fresh_frame(self):
        obs=((8250,8270,1),(8500,8520,2),(8750,8770,3),(9000,9020,4),(9250,9270,5),(9500,9520,6))
        self.assertTrue(p["edge"](obs,**{**BASE,"first_pos":0}))

if __name__=="__main__":unittest.main(verbosity=2)
