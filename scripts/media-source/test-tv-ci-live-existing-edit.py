"""Normal existing live-source cancel/reject/cold restart, using only synthetic HTTP and TV doubles."""
from pathlib import Path
from types import SimpleNamespace as N
import runpy
import time
import unittest
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
M=runpy.run_path(str(HERE/"tv-ci-live-import.py"))
old=runpy.run_path(str(HERE/"test-tv-ci-live-import.py"))
storage=runpy.run_path(str(HERE/"tv-ci-source-storage.py"))
proof=runpy.run_path(str(HERE/"tv-ci-media-proof.py"))
PKG=M["PKG"]; A=M["M3U"]; B=M["BAD"]; C=M["CANCELLED"]
INNER=("00ab",PKG,".ui.activity.SettingActivity")
OUTER=("0011",PKG,".ui.activity.SettingActivity")
HOME=("0012",PKG,".ui.activity.HomeActivity")


class EditUI(old["FakeUI"]):
    def __init__(self,f,fault=""):
        super().__init__(f,fault)
        self.draft=None
        self.trace=[]
        self.cold=False
        self.restart_default=""

    def enter(self,value,prior,arm):
        super().enter(value,prior,arm)
        self.restart_default=self.visible

    def wait(self,sample,code,seconds):
        stop=time.monotonic()+min(1.6,seconds)
        while time.monotonic()<stop:
            result=sample()
            if result:return result
            time.sleep(.002)
        raise ValueError(code)

    def selected(self,value,received):
        self.wait(lambda:received() and value==self.visible,"L04_IMPORT_SELECTED_SOURCE_UNWITNESSED",30)

    def existing_edit(self,current,changed):
        assert self.visible==current and self.surface=="Settings" and self.draft is None
        self.trace.append(("long_ok",current))
        self.draft=changed
        return INNER

    def cancel_existing_edit(self,owner,source):
        assert owner==INNER and self.draft==source==self.f.url(C)
        self.trace.append(("cancel",source))
        self.draft=None
        if self.fault in {"cancel_head","cancel_get"}:
            old["fetch"](self.f,C,method="HEAD" if self.fault=="cancel_head" else "GET")
        if self.fault=="cancel_changed_selection":self.visible=source

    def confirm_source(self,owner,changed,arm):
        assert owner==INNER and self.draft==changed==self.f.url(B)
        self.trace.append(("confirm",changed))
        arm()
        assert old["fetch"](self.f,B)==(200,self.f.data[B])
        self.draft=None
        self.error=B
        self.visible=changed  # setting refresh follows the tentative in-memory source
        if self.fault=="disk_overwrite":self.restart_default=changed

    def cold_existing_default(self):
        assert self.surface=="Home" and not self.cold
        self.cold=True
        assert self.visible==self.f.url(B)
        self.trace.append(("cold",))
        self.visible=self.restart_default

    def play(self,caption,received,arm):
        assert self.cold
        self.trace.append(("play",caption))
        if self.fault=="late_cancelled_fetch":
            old["fetch"](self.f,C,method="HEAD")
        return super().play(caption,received,arm)

    def exit_live(self,owner):
        self.trace.append(("release",owner))
        super().exit_live(owner)


class ExistingImport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload=M["clip"]()

    def run_edit(self,fault="",why=None,prefix=4):
        bridge=old["Bridge"]()
        start=time.monotonic()
        bound=M["Bound"]({"adb":bridge.adb},start+25,time.monotonic,time.sleep)
        phases=[]
        with M["server"](bound,bound,"e7d1f103ade06668",self.payload) as fixture:
            d=EditUI(fixture,fault)
            if why is None:
                self.assertTrue(M["exercise_existing_edit"](d,fixture,phases.append))
                self.assertEqual(fixture.count(C),0)
                self.assertEqual(fixture.count(B),1)
                self.assertEqual(fixture.count(M["MPLAY"]),1)
            else:
                with self.assertRaisesRegex(ValueError,"^"+why+"$"):
                    M["exercise_existing_edit"](d,fixture,phases.append)
        self.assertFalse(bridge.owned)
        self.assertEqual(tuple(phases),M["EDIT_RECORDS"][:prefix])
        return d

    def test_normal_long_cancel_reject_cold_and_replay(self):
        d=self.run_edit()
        self.assertEqual([p[0] for p in d.trace],["long_ok","cancel","long_ok","confirm","cold","play","release"])

    def test_cancel_does_not_prove_absence_if_head_or_get_reaches_the_route(self):
        for fault in ("cancel_head","cancel_get"):
            with self.subTest(fault=fault):
                d=self.run_edit(fault,"L04_IMPORT_CANCEL_SENT_REQUEST",0)
                self.assertEqual([p[0] for p in d.trace],["long_ok","cancel"])

    def test_cancel_retains_warm_selection_and_rejected_submit_retains_cold_default(self):
        for fault,prefix in (("cancel_changed_selection",0),("disk_overwrite",2)):
            with self.subTest(fault=fault):
                d=self.run_edit(fault,"L04_IMPORT_SELECTED_SOURCE_UNWITNESSED",prefix)
                self.assertFalse(any(p[0]=="play" for p in d.trace))

    def test_cancelled_route_is_still_checked_after_cold_replay(self):
        self.run_edit("late_cancelled_fetch","L04_IMPORT_CANCEL_SENT_REQUEST",3)

    def rig(self):
        start=time.monotonic()
        bound=M["Bound"]({"require":M["require"]},start+10,time.monotonic,time.sleep)
        d=M["driver"](storage,proof,bound,bound,"aaeed1f166070a0a")
        d.pid="21"
        return d

    def test_real_driver_sends_one_stock_long_key_and_rejects_other_scope_or_owner(self):
        for mode in ("good","foreign","ack","wrong_scope"):
            with self.subTest(mode=mode):
                d=self.rig();calls=[]
                d.owns=lambda *_: OUTER if mode!="foreign" else INNER
                d.click=lambda _predicate,**opts:d.key(OUTER,"DPAD_CENTER")
                def sh(*args,**_):
                    calls.append(args)
                    return N(returncode=1 if mode=="ack" else 0,stdout="")
                d.sh=sh
                action=lambda:d.choose(lambda n:True,"SettingActivity",stage="LIVE_MENU" if mode=="wrong_scope" else "SOURCE_EDIT",
                                       anchor=OUTER,long_press=True)
                if mode=="good":action()
                else:
                    code={"foreign":"EDIT_LONG_OWNER_CHANGED","ack":"EDIT_LONG_NOT_ACKNOWLEDGED","wrong_scope":"EDIT_KEY_SCOPE"}[mode]
                    with self.assertRaisesRegex(ValueError,"^L04_IMPORT_"+code+"$"):action()
                self.assertEqual(calls,[("input","dpad","keyevent","--longpress","KEYCODE_DPAD_CENTER")]
                                      if mode in {"good","ack"} else [])
                self.assertFalse(d.next_long)

    def test_short_open_or_another_edit_dialog_cannot_type_the_source(self):
        for mode in ("good","short_open","same_window","different_value"):
            with self.subTest(mode=mode):
                d=self.rig();attempted=[]
                d.screen=lambda _:OUTER
                d.selected=lambda *_:None
                d.choose=lambda *_,**kw: self.assertTrue(kw.get("long_press"))
                expected="fixture-source-A"
                def snapshot(*_):
                    field=ET.Element("node",{"resource-id":PKG+":id/text","class":"android.widget.EditText",
                         "text":"other" if mode=="different_value" else expected})
                    positive=ET.Element("node",{"resource-id":PKG+":id/positive","text":"OK" if mode=="short_open" else "Edit"})
                    return N(owner=OUTER if mode=="same_window" else INNER,nodes=[field,positive])
                d.snapshot=snapshot
                def wait(sample,code,_seconds):
                    x=sample()
                    if x is None:raise ValueError(code)
                    return x
                d.wait=wait
                d.fill_pending_source=lambda *x:attempted.append(x) or INNER
                if mode=="good":self.assertEqual(d.existing_edit(expected,"B"),INNER)
                else:
                    with self.assertRaisesRegex(ValueError,"^L04_IMPORT_EXISTING_EDIT_NOT_WITNESSED$"):
                        d.existing_edit(expected,"B")
                self.assertEqual(len(attempted),int(mode=="good"))

    def test_cold_relaunch_same_tv_package_with_fresh_pid_or_refusal(self):
        for mode in ("good","retained","same_pid","wrong_launch"):
            with self.subTest(mode=mode):
                d=self.rig();calls=[];launched=False
                d.screen=lambda cls:HOME
                def sh(*args,**_):
                    nonlocal launched
                    calls.append(args)
                    if args==("am","force-stop",PKG):return ""
                    if args==("pidof",PKG):
                        if not launched:return N(stdout="21" if mode=="retained" else "",returncode=0)
                        return "21" if mode=="same_pid" else "22"
                    if args[:3]==("am","start","-W"):
                        assert args[-2:]==("-n",PKG+"/.ui.activity.HomeActivity")
                        launched=True
                        return "Status: error" if mode=="wrong_launch" else "Status: ok\n"
                    raise AssertionError(args)
                def wait(check,code,*_):
                    if not check():raise ValueError(code)
                d.sh=sh;d.wait=wait
                if mode=="good":
                    d.cold_existing_default()
                    self.assertEqual(d.pid,"22")
                else:
                    reason={"retained":"OLD_PROCESS_RETAINED","same_pid":"NEW_PID","wrong_launch":"HOME_START"}[mode]
                    with self.assertRaisesRegex(ValueError,"^L04_IMPORT_EXISTING_"+reason+"$"):
                        d.cold_existing_default()
                    self.assertEqual(d.pid,"21")
                self.assertFalse(any(r[:2]==("pm","clear") for r in calls))
                self.assertEqual(sum(r[:3]==("am","start","-W") for r in calls),int(mode!="retained"))


if __name__=="__main__":unittest.main(verbosity=2)
