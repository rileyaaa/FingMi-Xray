"""Exact inherited A05 UI adapter on a true localhost fixture and fake Android."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
import time,unittest

H=Path(__file__).resolve().parent
V=run_path(str(H/"valid-edit.py"))
I=run_path(str(H/"test-driver-integration.py"))
BASE=I["BASE"];J=BASE["J"];APP=I["APP"]

class Device(I["Guest"]):
    def __init__(self,origin,case):
        super().__init__(origin,case)
        self.phase_b=False
        self.existing="732"
    def shell(self,*p,timeout,check=True):
        if self.editing and self.stage=="editor" and p==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
            assert self.focus=="positive" and self.editor==self.origin+V["B"]
            self.edits+=1
            self.keys.append(("edit-modal","DPAD_CENTER"))
            self.fetch("B",site=False)
            self.active=self.origin+(V["A"] if self.case=="warm-old-setting" else V["B"])
            self.title=V["TITLE"] if self.case!="warm-wrong-title" else V["O"]["SOURCE"]
            self.stage,self.focus="settings","vod"
            self.phase_b=True
            return NS(stdout="",returncode=0)
        if self.phase_b and self.stage=="settings" and p==("input","dpad","keyevent","KEYCODE_BACK"):
            if self.case=="warm-old-request":self.fetch("A",site=True)
            if self.case!="warm-no-body":self.fetch("B",site=True)
        if self.phase_b and self.stage=="editor" and p==("dumpsys","notification"):
            raise AssertionError("normal successful edit does not require notification")
        return super().shell(*p,timeout=timeout,check=check)
    def start(self):
        assert self.stage=="stopped" and self.edits==1
        self.cold_calls+=1
        self.pid=self.existing if self.case=="old-pid" else "809"
        self.stage,self.epoch="home","bc"
        self.title=V["O"]["SOURCE"] if self.case=="persisted-old" else V["TITLE"]
        if self.case!="cold-no-body":
            self.fetch("A" if self.case in ("persisted-old","cold-wrong-body") else "B",site=True)
        return self.pid

class Tests(unittest.TestCase):
    def trial(self,case,seen,why=None):
        with J["fixture"]() as (origin,j):
            device=Device(origin,case); cut=time.monotonic()+685.
            stock=BASE["Stock"](device.tv,origin,cut,lambda:True,True,j)
            d=V["Stock"](stock,BASE["N"],origin,view_tool=device.check_helper)
            facts=[]
            if case=="premature-b":device.fetch("B",site=False)
            f=lambda:V["flow"](d,origin,j,facts.append,deadline=cut)
            if why:
                with self.assertRaisesRegex(ValueError,"^"+why+"$"):f()
            else:
                self.assertEqual(f()[:2],("809",V["TITLE"]))
                self.assertEqual(device.http,[("A","CONFIG"),("A","SITE"),("B","CONFIG"),("B","SITE"),("B","SITE")])
            self.assertEqual(facts,list(V["PROOFS"][:seen]))
            return device
    def test_warm_and_cold(self):
        device=self.trial("ok",2)
        self.assertEqual(device.edits,1);self.assertEqual(device.modal_calls,1)
        self.assertEqual(device.cold_calls,1)
    def test_no_edit_before_owned_modal_or_with_early_traffic(self):
        for case,reason in (
            ("not-edit-ui","A05_EDIT_NEW_DIALOG_NOT_WITNESSED"),
            ("unowned-helper","A05_EDIT_HELPER_NOT_OWNED"),
            ("premature-b","A05_VALID_EDIT_PREMATURE_B"),
        ):
            with self.subTest(case=case):
                device=self.trial(case,1,reason)
                self.assertEqual(device.edits,0)
    def test_warm_requires_new_settings_home_and_http(self):
        for case,reason in (
            ("warm-old-setting","A05_VALID_EDIT_SETTINGS_B_UNWITNESSED"),
            ("warm-wrong-title","A05_VALID_EDIT_HOME_B_UNWITNESSED"),
            ("warm-old-request","A05_VALID_EDIT_HOME_B_UNWITNESSED"),
            ("warm-no-body","A05_VALID_EDIT_HOME_B_UNWITNESSED"),
        ):
            with self.subTest(case=case):
                device=self.trial(case,1,reason)
                self.assertEqual(device.edits,1);self.assertEqual(device.cold_calls,0)
    def test_cold_rejects_previous_pid_or_old_and_missing_media_list(self):
        for case,reason in (
            ("old-pid","A05_VALID_EDIT_COLD_NEW_PROCESS"),
            ("persisted-old","A05_VALID_EDIT_HOME_B_UNWITNESSED"),
            ("cold-no-body","A05_VALID_EDIT_HOME_B_UNWITNESSED"),
            ("cold-wrong-body","A05_VALID_EDIT_HOME_B_UNWITNESSED"),
        ):
            with self.subTest(case=case):
                device=self.trial(case,2,reason)
                self.assertEqual(device.cold_calls,1)
if __name__=="__main__":unittest.main(verbosity=2)
