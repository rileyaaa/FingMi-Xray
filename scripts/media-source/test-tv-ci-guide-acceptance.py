from contextlib import contextmanager
from pathlib import Path
import runpy
import socket
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

d=Path(__file__).resolve().parent
S=runpy.run_path(str(d/"tv-ci-live-guide.py"))
M=runpy.run_path(str(d/"tv-ci-media.py"))

class Case(unittest.TestCase):
    def test_protocol(self):
        for mode in S["KNOWN"]:
            cmd="INSTRUMENTATION_STATUS: probe=LIVE_GUIDE_STATE_WITNESSED\nINSTRUMENTATION_STATUS_CODE: 1\n"
            yes="INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
            self.assertTrue(M["parse_control_output"](mode, SimpleNamespace(returncode=0,stdout=cmd+yes)))
            for x in (yes,cmd+cmd+yes,cmd.replace("LIVE_GUIDE_STATE_WITNESSED","LIVE_NAV_READY")+yes,
                      cmd+yes.replace("-1","0")):
                self.assertFalse(M["parse_control_output"](mode,SimpleNamespace(returncode=0,stdout=x)))
    def use(self, anomaly):
        seq=[];notes=[];stage=["home"]
        def req(value,reason):
            if not value:raise ValueError(reason)
        def wait(fn,label,timeout):
            r=fn()
            req(r,label)
            return r
        def sh(*args):return {("date","+%s"):"1797582000",("date","+%z"):"+0800",
                             ("pidof","com.fongmi.android.tv"):"99"}[args]
        @contextmanager
        def fixture(*_,**kw):
            self.assertEqual(kw["sample"],b"mock")
            try:
                yield "http://127.0.0.1:3313",object(),lambda which: anomaly != "no "+which
            finally:
                seq.append("REVERSE_REMOVED")
        def ctl(mode,timeout):
            seq.append(mode)
            if anomaly=="owner" and mode=="LG_ROWS":
                stage[0]="alien"
            return anomaly!=mode and {"LG_PLAYER":"player","LG_LIST":"list","LG_ROWS":"guide"}[mode]==stage[0]
        def play(origin,server):
            stage[0]="player"
        def key(tv,value,reason):
            seq.append(value)
            stage[0]={("player","DPAD_CENTER"):"list",("list","DPAD_CENTER"):"guide",
                      ("guide","BACK"):"player",("player","BACK"):"home"}[(stage[0],value)]
        tv=dict(require=req,wait=wait,shell=sh,select_playlist=play,d07_initial=lambda *_:None,
                d07_session=lambda:("1" if anomaly=="second" else "0",3,200),media_state=lambda:(3 if anomaly=="playing" else 0,0))
        helpers=dict(dpad_key=key,current_window=lambda tv,kind:"A" if stage[0]=="home" else None)
        guide=dict(loopback_guide=fixture,GUIDE="xml",LOGOS=("logo",),live_owner=lambda tv:(99,"B" if stage[0]=="alien" else "A"))
        with patch.object(socket,"if_nameindex",return_value=[(1,"lo"),(2,"ens0")] if anomaly=="network" else [(1,"lo")]):
            try:
                result=S["run_test"](tv,helpers,guide,b"mock",ctl,notes.append,abi="arm64-v8a",deadline=time.monotonic()+(100 if anomaly=="time" else 125))
                return result,seq,notes
            except ValueError as e:return str(e),seq,notes
    def test_real_button_sequence_and_inactive_exit(self):
        result,seq,notes=self.use("")
        self.assertIs(result,True)
        self.assertEqual(seq,["LG_PLAYER","DPAD_CENTER","LG_LIST","DPAD_CENTER","LG_ROWS","BACK","LG_PLAYER","BACK","REVERSE_REMOVED"])
        self.assertEqual(notes[-1],"CLEAN_EXIT_NO_PLAYBACK")
    def test_missing_title_source_or_exit_incomplete(self):
        for purpose,error in (("LG_LIST","GUIDE_LG_LIST_NOT_WITNESSED"),("LG_ROWS","GUIDE_LG_ROWS_NOT_WITNESSED"),
                              ("no xml","GUIDE_XML_BODY_NOT_WITNESSED"),("no logo","GUIDE_LOGO_BODY_NOT_WITNESSED"),
                              ("owner","GUIDE_WINDOW_CHANGED"),("second","GUIDE_SAME_PLAYBACK_REQUIRED"),
                              ("playing","GUIDE_STOP_NOT_WITNESSED")):
            with self.subTest(purpose=purpose):
                outcome,seq,notes=self.use(purpose)
                self.assertEqual(outcome,error)
                self.assertNotIn("CLEAN_EXIT_NO_PLAYBACK",notes)
                self.assertEqual(seq[-1],"REVERSE_REMOVED")
    def test_scope_and_time_stop_prior_to_any_action(self):
        self.assertEqual(self.use("time"),(False,[],[]))
        self.assertEqual(self.use("network"),("GUIDE_LOOPBACK_NAMESPACE_REQUIRED",[],[]))

if __name__=="__main__":
    unittest.main(verbosity=2)
