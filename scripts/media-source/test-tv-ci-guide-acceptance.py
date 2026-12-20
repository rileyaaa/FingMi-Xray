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
    def test_list_diagnostics_are_not_witnesses_or_accepted_for_other_modes(self):
        parse=M["parse_control_output"]
        for suffix in S["LIST_REFUSALS"]:
            atom="LIVE_GUIDE_LIST_"+suffix
            cmd=f"INSTRUMENTATION_STATUS: probe={atom}\nINSTRUMENTATION_STATUS_CODE: 1\n"
            no="INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"
            yes="INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
            self.assertEqual(parse("LG_LIST",SimpleNamespace(returncode=0,stdout=cmd+no)).reason,atom)
            self.assertEqual(parse("LG_ROWS",SimpleNamespace(returncode=0,stdout=cmd+no)).reason,"PROTOCOL")
            self.assertFalse(parse("LG_LIST",SimpleNamespace(returncode=0,stdout=cmd+yes)))
            self.assertFalse(parse("LG_LIST",SimpleNamespace(returncode=0,stdout=cmd+cmd+yes)))

    def test_second_guide_diagnostics_can_only_report_fixed_refusal(self):
        for suffix in ("PLAYER_CONTEXT","CHANNEL_PANE","PROGRAMME_PANE","ROW_NODE_COUNT","PANE_OR_COUNT",
                       "TITLE_PAIR","TIME_FORMAT","ROW_BOUNDS"):
            atom="LIVE_GUIDE_SECOND_"+suffix
            prefix=f"INSTRUMENTATION_STATUS: probe={atom}\nINSTRUMENTATION_STATUS_CODE: 1\n"
            denied="INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"
            accepted="INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
            made=lambda raw:SimpleNamespace(returncode=0,stdout=raw)
            exact=M["parse_control_output"]("LG_SECOND_ROWS",made(prefix+denied))
            self.assertEqual(exact.reason,atom)
            self.assertFalse(exact)
            self.assertFalse(M["parse_control_output"]("LG_SECOND_ROWS",made(prefix+accepted)))
            self.assertEqual(M["parse_control_output"]("LG_ROWS",made(prefix+denied)).reason,"PROTOCOL")

    def use(self, anomaly, runner=S):
        seq=[];notes=[];stage=["home"];navigator=[anomaly!="touch"]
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
            if mode=="LNAV":
                navigator[0]=anomaly!="navigation"
                return navigator[0]
            if anomaly=="owner" and mode=="LG_ROWS":
                stage[0]="alien"
            if anomaly in ("drawer_absent","wrong_focus","bad_code") and mode=="LG_LIST":
                atom={"drawer_absent":"DRAWER_ABSENT","wrong_focus":"FOCUS_UNWITNESSED","bad_code":"arbitrary local text"}[anomaly]
                return M["ControlEvidence"](False,"LIVE_GUIDE_LIST_"+atom)
            return anomaly!=mode and {"LG_PLAYER":"player","LG_LIST":"list","LG_ROWS":"guide"}[mode]==stage[0]
        def play(origin,server):
            stage[0]="player"
        def key(tv,value,reason):
            seq.append(value)
            if stage[0]=="player" and value=="DPAD_CENTER" and not navigator[0]:
                navigator[0]=True
                return  # Android may consume the first key to leave touch mode.
            stage[0]={("player","DPAD_CENTER"):"list",("list","DPAD_CENTER"):"guide",("list","DPAD_RIGHT"):"guide",
                      ("guide","BACK"):"player",("player","BACK"):"home"}[(stage[0],value)]
        tv=dict(require=req,wait=wait,shell=sh,select_playlist=play,d07_initial=lambda *_:None,
                d07_session=lambda:("1" if anomaly=="second" else "0",3,200),media_state=lambda:(3 if anomaly=="playing" else 0,0))
        helpers=dict(dpad_key=key,current_window=lambda tv,kind:"A" if stage[0]=="home" else None)
        guide=dict(loopback_guide=fixture,GUIDE="xml",LOGOS=("logo",),live_owner=lambda tv:(99,"B" if stage[0]=="alien" else "A"))
        with patch.object(socket,"if_nameindex",return_value=[(1,"lo"),(2,"ens0")] if anomaly=="network" else [(1,"lo")]):
            try:
                result=runner["run_test"](tv,helpers,guide,b"mock",ctl,notes.append,abi="arm64-v8a",deadline=time.monotonic()+(100 if anomaly=="time" else 125))
                return result,seq,notes
            except ValueError as e:return str(e),seq,notes
    def test_real_button_sequence_and_inactive_exit(self):
        result,seq,notes=self.use("")
        self.assertIs(result,True)
        self.assertEqual(seq,["LG_PLAYER","LNAV","DPAD_CENTER","LG_LIST","DPAD_RIGHT","LG_ROWS","BACK","LG_PLAYER","BACK","REVERSE_REMOVED"])
        self.assertEqual(notes[-1],"CLEAN_EXIT_NO_PLAYBACK")
    def test_priming_handles_a_consumed_first_key_without_repeating_activation(self):
        result,seq,_=self.use("touch")
        self.assertIs(result,True)
        self.assertEqual(seq.count("DPAD_CENTER"),1)
        self.assertEqual(seq.count("DPAD_RIGHT"),1)

    def test_focus_refusal_never_dispatches_guide_key_and_only_fixed_codes_escape(self):
        for anomaly,expected in (("navigation","GUIDE_NAVIGATION_NOT_READY"),
                                 ("drawer_absent","GUIDE_LG_LIST_NOT_WITNESSED_DRAWER_ABSENT"),
                                 ("wrong_focus","GUIDE_LG_LIST_NOT_WITNESSED_FOCUS_UNWITNESSED"),
                                 ("bad_code","GUIDE_LG_LIST_NOT_WITNESSED")):
            with self.subTest(anomaly=anomaly):
                outcome,seq,notes=self.use(anomaly)
                self.assertEqual(outcome,expected)
                self.assertEqual(seq.count("DPAD_CENTER"),0 if anomaly=="navigation" else 1)
                self.assertNotIn("DPAD_RIGHT",seq)
                self.assertNotIn("CLEAN_EXIT_NO_PLAYBACK",notes)
                self.assertEqual(seq[-1],"REVERSE_REMOVED")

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
