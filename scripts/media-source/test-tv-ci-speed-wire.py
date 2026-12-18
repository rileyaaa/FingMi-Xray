from ast import ClassDef, FunctionDef, Module, parse
from pathlib import Path
import re
from types import SimpleNamespace
from typing import NamedTuple
import unittest

p=Path(__file__).resolve().with_name("tv-ci-media.py")
tree=parse(p.read_text())
uses={"SpeedActionEvidence","speed_action_packet"}
ns=dict(NamedTuple=NamedTuple,re=re,TRACK_REFUSALS={"TRACK_CHIP_CLICK_REFUSED"})
exec(compile(Module([n for n in tree.body if isinstance(n,(ClassDef,FunctionDef)) and n.name in uses],[]),str(p),"exec"),ns)
parse_packet=ns["speed_action_packet"]

def probe(value,*,passed=True):
    result="WITNESSED" if passed else "NO_MATCH"
    code="-1" if passed else "0"
    return f"INSTRUMENTATION_STATUS: probe={value}\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal={result}\nINSTRUMENTATION_CODE: {code}\n"

class SpeedPacket(unittest.TestCase):
    def test_fixed_private_tick_accepted_only_with_complete_finish(self):
        obj=parse_packet(SimpleNamespace(returncode=0,stdout=probe("SPEED_PRIVATE;112332")))
        self.assertTrue(obj)
        self.assertEqual(obj.guest_ms,112332)
    def test_raw_values_and_wrong_mark_are_not_echoed(self):
        for raw in (probe("SPEED_PRIVATE;112332\nTOKEN a"),probe("SPEED_PRIVATE;0"),probe("SPEED_PRIVATE;001"),
                    probe("SPEED_PRIVATE;111111111111"),probe("TRACK_CHIP_CLICKED"),probe("SPEED_PRIVATE;7500",passed=False),
                    probe("SPEED_PRIVATE;500")+"a"*513,probe("SPEED_PRIVATE;12")+"INSTRUMENTATION_CODE: -1\n"):
            result=parse_packet(SimpleNamespace(returncode=0,stdout=raw))
            self.assertFalse(result)
            self.assertIsNone(result.guest_ms)
            self.assertEqual("PROTOCOL",result.reason)
    def test_successful_action_mark_never_when_adb_failed(self):
        self.assertEqual("COMMAND_FAILED",parse_packet(SimpleNamespace(returncode=1,stdout=probe("SPEED_PRIVATE;15"))).reason)
    def test_known_failure_maps_to_bounded_category(self):
        result=parse_packet(SimpleNamespace(returncode=0,stdout=probe("TRACK_CHIP_CLICK_REFUSED",passed=False)))
        self.assertFalse(result)
        self.assertEqual("SPEED_CHIP_NOT_WITNESSED",result.reason)

if __name__=="__main__":unittest.main(verbosity=2)
