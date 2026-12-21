from pathlib import Path
import runpy
import unittest
G=runpy.run_path(str(Path(__file__).with_name("task_gate.py")))
P=G["PKG"];A=G["ACT"]

def dump(state="STOPPED", app="WindowProcessController{cafe 429}", bundle="Bundle[mParcelledData.dataSize=560]",
         record="abba",task="42",tree="acdc",top="com.android.launcher3/.Launcher t1",uid="0"):
    stopped="false" if state=="RESUMED" else "true"
    return f"""ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)
Display #0 (activities from top to bottom):
  Stack #{task}:
    * Task{{{tree} #{task} visible=true type=standard mode=fullscreen A=10142:{P}}}
      * Hist #0: ActivityRecord{{{record} u{uid} {A} t{task}}}
          packageName={P} processName={P}
          app={app}
          rootOfTask=true task=Task{{{tree} #{task} visible=true type=standard mode=fullscreen A=10142:{P}}}
          mActivityComponent={A}
          mHaveState=true mIcicle={bundle}
          state={state} stopped={stopped} delayedResume=false finishing=false

  Resumed activities in task display areas (from top to bottom):
  ResumedActivity: ActivityRecord{{{record or 'abba'} u0 {top}}}
  mCurTaskIdForUser={{0=43}}
"""
def resumed():
    return dump(state="RESUMED",top=A+" t42",bundle="null")
def proper(base=None,after=None,returned=None,old="429",none="",fresh="605"):
    parse=G["activity"]
    return G["proper_recreation"](parse(dump() if base is None else base),
          parse(dump(state="DESTROYED",app="null") if after is None else after),
          parse(resumed() if returned is None else returned),old,none,fresh)

class Controls(unittest.TestCase):
    def test_normal_retained_task_new_process_and_top(self):
        self.assertTrue(proper())
    def test_flag_true_without_actual_bundle_is_not_saved_state(self):
        for b in ("null","Bundle[mParcelledData.dataSize=0]","Bundle[EMPTY_PARCEL]"):
            self.assertFalse(proper(base=dump(bundle=b)))
    def test_background_task_cannot_just_stay_running(self):
        self.assertFalse(proper(after=dump()))
        self.assertFalse(proper(none="429"))
        self.assertFalse(proper(fresh="429"))
    def test_different_task_or_foreground_alternative_never_recovers(self):
        self.assertFalse(proper(after=dump(record="baba",app="null")))
        self.assertFalse(proper(after=dump(task="43",app="null")))
        self.assertFalse(proper(after=dump(uid="10",app="null")))
        self.assertFalse(proper(returned=dump(state="RESUMED")))
    def test_truncated_displaced_or_duplicate_header_is_not_a_task(self):
        x=dump()
        for raw in (x[:x.index("mActivityComponent")],x.replace("Display #0","Display #1"),x+x,
                    x.replace("  Stack #42:","Display #1 (activities from top to bottom):"),
                    x.replace("rootOfTask=true","rootOfTask=false")):
            self.assertIsNone(G["activity"](raw))
    def test_incorrect_restore_epoch_does_not_claim_reentry(self):
        self.assertFalse(proper(base=dump(top=A+" t42")))
        self.assertFalse(proper(returned=dump(state="RESUMED",top=A+" t42",app="null",bundle="null")))
        self.assertFalse(proper(returned=resumed().replace("finishing=false","finishing=true")))
if __name__=="__main__":unittest.main(verbosity=2)
