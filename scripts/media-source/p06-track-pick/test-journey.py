import pathlib,runpy,unittest
from types import SimpleNamespace as O
from dataclasses import replace
D=pathlib.Path(__file__).resolve().parent
J=runpy.run_path(str(D/"journey.py"))
W=J["W"]
A=J["Owner"](448,"VideoActivity","c0de","androidx.media3.session.id.")
class Guest:
    def __init__(self,fault=""):
        self.t=0.;self.count=0;self.dialog=None;self.focus=0;self.selected=0;self.opens=0;self.acked=[]
        self.fault=fault;self.avatar=A;self.token_owner=A;self.pinned=0
    def now(self):return self.t
    def sleep(self,s):self.t+=s
    def player(self):return self.avatar
    def exact_synthetic_initial_body(self):return self.fault!="bad_body"
    def playback(self):
        stamp=int(self.t/1.05)*1050+200
        if self.fault=="frozen" or (self.fault=="freeze_after_switch" and self.selected==1):stamp=200
        return J["Media"](self.avatar,J["LABEL"],J["EPISODE"],"EXO" if self.fault!="engine" else "MPV",True,1.,stamp,stamp+450)
    def modal_owner(self):return self.dialog
    def open_normal_audio_menu(self):
        assert self.dialog is None
        self.opens+=1;self.focus=self.selected
        self.dialog=(self.token_owner.pid,self.token_owner.activity,"m"+str(self.opens))
        if self.fault=="stale" and self.opens>2:self.dialog=(A.pid,A.activity,"m2")
        return True
    def close_normal_audio_menu(self):
        assert self.dialog is not None
        self.dialog=None;return True
    def instrument(self,mode):
        assert self.dialog
        if self.fault=="modal-inventory":
            denied="P06_FORMAT_REJECT_INVENTORY"
            return O(stdout=W["PAYLOAD"]+denied+"\n"+"\n".join(W["FAIL_FINISH"])+"\n",returncode=0)
        if mode==J["READ"]:token="P06_FORMAT_PRIVATE;"+str(self.selected)+";"+str(self.focus)
        else:
            target=J["CHOICES"].index(mode)
            if target==self.focus:
                token="P06_FORMAT_ENTER_ACK"
                self.acked.append(target)
                if self.fault!="no_apply":self.selected=target
                if self.fault!="no_close":self.dialog=None
            else:
                token="P06_FORMAT_NAV_UP" if target<self.focus else "P06_FORMAT_NAV_DOWN"
                if self.fault!="froze_focus":self.focus+=-1 if target<self.focus else 1
            if self.fault=="swapped":self.dialog=(A.pid,A.activity,"new-root")
        return O(stdout=W["PAYLOAD"]+token+"\n"+"\n".join(W["FINISH"])+"\n",returncode=0)
    def release_by_normal_back(self,anchor,deadline):
        assert anchor==A and self.dialog is None
        return self.fault!="no_release"

class Trials(unittest.TestCase):
    def test_full(self):
        t=Guest();out=[]
        self.assertTrue(J["run"](t,out.append,asset_time_ms=155000,deadline=125.))
        self.assertEqual(tuple(out),J["STEP"]);self.assertEqual(t.acked,[1,2,0])
    def test_specific_denial_does_not_select_or_credit(self):
        t=Guest("modal-inventory");out=[]
        with self.assertRaisesRegex(J["Refused"],"^P06_AUDIO_PANEL_INVENTORY$"):
            J["run"](t,out.append,asset_time_ms=155000,deadline=125.)
        self.assertEqual((out,t.opens,t.acked),([],1,[]))
    def test_no_release_no_credit(self):
        t=Guest("no_release");out=[]
        with self.assertRaises(J["Refused"]):J["run"](t,out.append,asset_time_ms=155000,deadline=125.)
        self.assertEqual(tuple(out),J["STEP"][:-1])
    def test_no_unsafe_alternate(self):
        for fault in ("bad_body","frozen","engine","freeze_after_switch","stale","no_apply","no_close","froze_focus","swapped"):
            with self.subTest(fault=fault):
                t=Guest(fault);out=[]
                with self.assertRaises(J["Refused"]):J["run"](t,out.append,asset_time_ms=155000,deadline=125.)
                self.assertLessEqual(len(out),1);self.assertLessEqual(len(t.acked),1)
    def test_anchor_preserves_other_guardrails(self):
        for wrong in (replace(A,activity="Video Activity"),replace(A,window="wrong.window"),
                      replace(A,pid=0),replace(A,session="androidx.media3.session.id.extra")):
            with self.subTest(anchor=wrong):
                t=Guest();t.avatar=wrong;out=[]
                with self.assertRaisesRegex(J["Refused"],"P06_AUDIO_VIDEO_OWNER"):
                    J["run"](t,out.append,asset_time_ms=155000,deadline=125.)
                self.assertEqual((out,t.opens,t.acked),([],0,[]))
    def test_minimum_time_no_ui(self):
        t=Guest();out=[]
        with self.assertRaises(J["Refused"]):J["run"](t,out.append,asset_time_ms=155000,deadline=79.)
        self.assertEqual((out,t.opens),([],0))
unittest.main(verbosity=2)
