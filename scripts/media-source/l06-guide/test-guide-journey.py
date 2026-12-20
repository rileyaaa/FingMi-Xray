from dataclasses import replace
from pathlib import Path
import runpy
import unittest

g=runpy.run_path(str(Path(__file__).with_name("guide-journey-evidence.py")))
Read=g["Read"]; Transfer=g["Transfer"]
def pair(at,station,pid=42,window="a1",pos=3000):
    base=Read(at,pid,window,station,pos,True,g["ATLAS"][station])
    return base,replace(base,at=at+.82,pos=pos+780)

def warm():
    return dict(warm=pair(10,0),cold=pair(35,0,51),warm_start=2,quit_at=15,relaunch_at=20,normal_exit_at=45,
                xml_gets=[Transfer(g["XML"],4,5,"COMPLETE")],
                receipt=[Transfer(g["PAGE"][0],25,31,"COMPLETE")],deadline=60)

def late():
    return dict(old_station_visible=pair(4,0),b_before=pair(13,1),b_after=pair(19,1,pos=9040),
                switch_at=7,unblock_at=16,guide=[Transfer(g["PROGRAMME"][0],5,17,"COMPLETE"),
                Transfer(g["PROGRAMME"][1],9,11,"COMPLETE")],media=[Transfer(g["PAGE"][1],8,11,"COMPLETE")],deadline=28)

class Evidence(unittest.TestCase):
    def test_real_cold_pid_and_new_media(self):
        self.assertEqual(g["cold_cache"](**warm()),"COLD_GUIDE_VISIBLE_WITH_NO_XML_GET")

    def test_failed_or_retried_xml_is_still_a_request(self):
        for result in ("FAILED","DISCONNECTED","COMPLETE"):
            x=warm();x["xml_gets"].append(Transfer(g["XML"],21,22,result))
            self.assertIsNone(g["cold_cache"](**x))

    def test_cannot_borrow_old_process_or_position(self):
        for override in (dict(cold=pair(35,0,42)),dict(warm=pair(10,1)),dict(receipt=[]),
                         dict(cold=pair(46,0,53)),dict(deadline=700)):
            self.assertIsNone(g["cold_cache"](**{**warm(),**override}))

    def test_late_complete_and_true_cancellation_are_disjoint(self):
        x=late()
        self.assertEqual(g["late_switch"](**x),"OLD_BODY_FINISHED_B_RETAINED")
        x["guide"][0]=replace(x["guide"][0],outcome="DISCONNECTED")
        self.assertEqual(g["late_switch"](**x),"OLD_CONNECTION_CLOSED_B_RETAINED")

    def test_release_too_soon_or_no_old_request(self):
        for changes in (dict(start=8),dict(end=15),dict(outcome="FAILED"),dict(end=21)):
            x=late();x["guide"][0]=replace(x["guide"][0],**changes)
            self.assertIsNone(g["late_switch"](**x))

    def test_clock_cannot_jump_while_old_epg_is_released(self):
        x=late();x["b_after"]=pair(19,1,pos=50000)
        self.assertIsNone(g["late_switch"](**x))

    def test_incomplete_observation_cannot_emit_a_receipt(self):
        for x in ({**late(),"old_station_visible":()}, {**late(),"b_after":(None,None)}):
            self.assertIsNone(g["late_switch"](**x))
        self.assertIsNone(g["cold_cache"](**{**warm(),"warm":()}))

    def test_no_refresh_can_cover_an_old_response(self):
        for outcome,end in (("COMPLETE",18),("FAILED",18),("PENDING",17)):
            x=late();x["guide"].append(Transfer(g["PROGRAMME"][1],17,end,outcome))
            self.assertIsNone(g["late_switch"](**x))

    def test_no_new_actual_b_media_or_programme(self):
        for key in ("guide","media"):
            x=late();x[key].pop()
            self.assertIsNone(g["late_switch"](**x))

    def test_two_fresh_identical_fixed_responses_never_stand_for_an_epg_refresh(self):
        b=g["PAGE"][1]; body=g["WholeBody"]
        x=late(); two=(body(b,8.,9.,0,120,120),body(b,9.,10.,0,120,120))
        args={**x,"spans":two,"media_size":120}
        self.assertEqual(g["late_media_state"](two,7.,13.,120),"REPEATED_IDENTICAL_B_FULL_BODIES")
        self.assertEqual(g["late_switch"](**args),"OLD_BODY_FINISHED_B_RETAINED")
        x["guide"].append(Transfer(g["PROGRAMME"][1],16.5,18,"COMPLETE"))
        self.assertIsNone(g["late_switch"](**args))

    def test_duplicate_partial_wrong_size_stale_and_storm_cannot_manufacture_cover(self):
        b=g["PAGE"][1]; body=g["WholeBody"]
        def check(spans):return g["late_media_coverage"](spans,7.,13.,120)
        full=body(b,8.,9.,0,120,120)
        self.assertFalse(check((full,body(b,9.,10.,0,121,121))))
        self.assertFalse(check((body(b,8.,9.,0,55,120),body(b,9.,10.,0,55,120))))
        self.assertFalse(check((body(b,6.,8.,0,120,120),body(b,6.1,8.,0,120,120))))
        self.assertFalse(check(tuple(replace(full,started=8+i*.1,finished=9+i*.1) for i in range(5))))
        self.assertTrue(check((full,body(b,9.,10.,50,120,120))))

    def test_same_title_or_position_cannot_stand_for_after_switch(self):
        for after in (pair(19,1,43),pair(19,1,window="b2"),pair(19,0),pair(19,1,pos=2999)):
            self.assertIsNone(g["late_switch"](**{**late(),"b_after":after}))

if __name__=="__main__":unittest.main(verbosity=2)
