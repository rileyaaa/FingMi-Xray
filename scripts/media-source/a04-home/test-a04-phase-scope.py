"""A04 keeps partial dispatch observations separate from exported verified phases."""
from pathlib import Path
import runpy
import unittest
K=runpy.run_path(str(Path(__file__).with_name("test-home-history-keys.py")))
Q=K["Q"];V=K["VOD"];D=K["Device"];X=K["Rejected"];PH=K["PH"]
class Visit(D):
    def __init__(self,missing=0,reason="DUMP_NO_ACK",foreign=False):
        super().__init__()
        self.missing=missing;self.reason=reason;self.foreign=foreign;self.trace=[]
    def sample(self):
        got=super().snap()
        if self.missing and len(self.keys)==self.missing:
            return (("other",*self.owner[1:]),got[1]) if self.foreign else None
        return got
    def run(self):
        return Q["run"](V,self.sample,self.press,self.hold,self.prop,deadline=50.,
               wait=self.wait,need=self.need,clock=lambda:self.after,
               observe=lambda *a:self.trace.append(a),read_failure=lambda:self.reason)
class Phases(unittest.TestCase):
    def test_broad_error_is_precise_on_which_read_failed(self):
        for i,(stage,ack) in enumerate((("AFTER_DOWN","DOWN_ACK"),("AFTER_HOLD","OK_DISPATCH_ACK"),
                ("AFTER_CANCEL","CANCEL_BACK_ACK"),("AFTER_BACK","TOP_BACK_ACK")),1):
            with self.subTest(stage=stage):
                d=Visit(i)
                with self.assertRaisesRegex(X,"^A04_HOME_WINDOW_CHANGED$"):d.run()
                self.assertEqual(d.trace[-2:],[("KEY",ack),(stage,"DUMP_NO_ACK")])
                self.assertEqual(d.phases,list(PH[:i-1]));self.assertEqual(len(d.keys),i)
    def test_foreign_window_and_untrusted_reason_never_allow_next_action(self):
        for foreign,reason,expected in ((True,"DUMP_NO_ACK","OWNER_CAPTURE_REPLACED"),
                                        (False,"arbitrary guest output","READ_UNCLASSIFIED")):
            d=Visit(1,reason,foreign)
            with self.assertRaisesRegex(X,"^A04_HOME_WINDOW_CHANGED$"):d.run()
            self.assertEqual(d.trace,[("KEY","DOWN_ACK"),("AFTER_DOWN",expected)])
            self.assertEqual(d.keys,["DPAD_DOWN"]);self.assertFalse(d.phases)
    def test_ordinary_stable_journey_dispatches_exactly_once(self):
        d=Visit();self.assertTrue(d.run());self.assertEqual(d.phases,list(PH))
        self.assertEqual([k for _,k in d.trace],["DOWN_ACK","OK_DISPATCH_ACK","CANCEL_BACK_ACK","TOP_BACK_ACK"])
if __name__=="__main__":unittest.main(verbosity=2)
