import runpy,unittest
from pathlib import Path
from types import SimpleNamespace
m=runpy.run_path(str(Path(__file__).resolve().with_name("late-drawer-window.py")))
class Refusal(ValueError):pass
def need(ok,code):
    if not ok:raise Refusal(code)
class Timeline:
    def __init__(self,at=11.0,latency=1.1,rows=True):
        self.t=at
        self.latency=latency
        self.rows=rows
        self.calls=[]
        self.drawer=m["Drawer"].checked(10.0,10.18)
    def now(self):return self.t
    def unlock(self):self.calls.append("unlock")
    def wait(self,start):
        self.calls.append(("wait",start))
        self.t+=self.latency
        return object()
    def look(self,budget):
        self.calls.append(("rows",budget))
        self.t+=.35
        return self.rows
    def full(self):
        self.calls.append("fullscreen")
        return self.t>=15.18
    def run(self):
        return m["observe_late"](window=self.drawer,before=tuple(SimpleNamespace(at=x) for x in (9.0,9.7)),unblock=self.unlock,
            wait_old=self.wait,read_rows=self.look,read_player=self.full,clock=self.now,need=need)
class Checks(unittest.TestCase):
    def test_real_body_bracket_accessible_without_extra_actions(self):
        t=Timeline()
        start,after=t.run()
        self.assertEqual(start,11.)
        self.assertLess(after,15.)
        self.assertEqual(t.calls[:2],["unlock",("wait",11.)])
        self.assertEqual(len(t.calls),3)
    def test_already_insufficient_time_never_unlocks(self):
        t=Timeline(at=14.0)
        with self.assertRaisesRegex(Refusal,"^GUIDE_LATE_B_PRE_RELEASE_PANEL_BUDGET$"):t.run()
        self.assertEqual(t.calls,[])
    def test_normal_expiry_after_server_has_finished_is_not_a_pass_or_retry(self):
        t=Timeline(latency=4.6)
        with self.assertRaisesRegex(Refusal,"^GUIDE_LATE_B_AFTER_DRAWER_WINDOW_CLOSED$"):t.run()
        self.assertEqual(t.calls,["unlock",("wait",11.),"fullscreen"])
    def test_wrong_ui_and_near_deadline_are_not_reclassified_as_normal_expiry(self):
        t=Timeline(rows=False)
        with self.assertRaisesRegex(Refusal,"^GUIDE_LATE_B_AFTER_PROGRAMME_UNWITNESSED$"):t.run()
        t=Timeline(latency=3.75)
        with self.assertRaisesRegex(Refusal,"^GUIDE_LATE_B_AFTER_PANEL_BUDGET$"):t.run()
        self.assertNotIn("fullscreen",t.calls)
    def test_close_is_observed_only_after_latest_normal_expiry(self):
        t=Timeline(at=12.)
        observed=[]
        def wait(read):
            self.assertFalse(read())
            t.t=15.179
            self.assertFalse(read())
            t.t=15.18
            return read()
        def read():
            observed.append(t.now())
            return True
        m["await_normal_close"](t.drawer,11.9,read_player=read,wait_hidden=wait,clock=t.now,need=need)
        self.assertEqual(observed,[15.18])
    def test_unowned_or_stuck_panel_does_not_enable_the_final_back(self):
        t=Timeline(at=16.)
        with self.assertRaisesRegex(Refusal,"^GUIDE_LATE_B_EXIT_PLAYER_UNWITNESSED$"):
            m["await_normal_close"](t.drawer,12.,read_player=lambda:False,
                wait_hidden=lambda read:read(),clock=t.now,need=need)
if __name__=="__main__":unittest.main(verbosity=2)
