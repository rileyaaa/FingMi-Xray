"""Ordinary controls and timing contract with a fake Android, not Android evidence."""
from pathlib import Path
import runpy
from types import SimpleNamespace as N
import unittest
D=Path(__file__).resolve().parent
T=runpy.run_path(str(D/"tv-ci-comment-trial.py"))
M=runpy.run_path(str(D/"tv-ci-comment-fixture.py"))
NAME=M["CANDIDATES"]
MEDIA=("synthetic-first","synthetic-second","synthetic-third")


class Probe:
    def __init__(self,why=""):
        self.why=why
        self.script=M["Script"]()
        self.catalog=M["Catalogue"]("http://127.0.0.1:18000")
        self.time=12.
        self.since=0.
        self.phase="DETAIL"
        self.desired=None
        self.current=None
        self.command=[]
        self.result=[]
        self.requests=set()
        self.notes=[]
        self.visual=[]
        if why in ("natural-first","natural-frozen","natural-before-home"):
            self.current=NAME[0]
            self.since=self.time
            self.requests.add(MEDIA[0])
            self.script.begin(self.catalog.route(self.catalog.lookup[0]))

    def req(self,condition,message):
        if not condition:raise ValueError(message)

    def wait(self,f,why,limit):
        until=self.time+limit
        while self.time<until:
            got=f()
            if got:return got
            self.time+=.25
        raise ValueError(why)

    def sh(self,*argv,**kw):
        if argv==("pidof","com.fongmi.android.tv"):
            return "42"
        if argv==("dumpsys","media_session"):
            return "MEDIA SESSION SERVICE (dumpsys media_session)\n"
        raise AssertionError(argv)

    def inspect(self):
        return N(order=NAME) if self.phase=="DETAIL" else None

    def focus(self,tv,_screen,_row,target):
        self.desired=target.copy().pop()

    def choose(self,key):
        self.command.append(key)
        if key=="DPAD_CENTER":
            if self.desired==self.current:
                self.phase="FULL"
                return
            self.current=self.desired
            self.since=self.time
            i=NAME.index(self.current)
            if self.why!="wrong-media" or i!=1:
                self.requests.add(MEDIA[i])
            if i==0:
                if self.why!="no-old-search":
                    self.script.begin(self.catalog.route(self.catalog.lookup[0]))
            else:
                n=self.catalog.route(self.catalog.lookup[1])
                self.req(self.script.begin(n),"UNARMED_SEARCH")
                self.script.body_sent(n)
                if self.why in ("old-source-wins","old-wire-only","old-wire-complete"):
                    previous=self.catalog.route(M["XML"][0])
                    self.script.begin(previous)
                    if self.why=="old-wire-complete":
                        self.script.body_sent(previous)
                if self.why!="no-new-comment":
                    self.script.body_sent(self.catalog.route(M["XML"][1]))
        elif key=="BACK" and self.phase=="FULL":
            self.phase="DETAIL"
        elif key=="BACK" and self.phase=="DETAIL":
            self.phase="HOME"
        else:raise AssertionError(key)

    def sample(self,_raw,episode,*a,**k):
        if self.current!=episode:return None
        relative=round(1000*(self.time-self.since))
        position=0 if (self.why=="natural-frozen" and episode==NAME[0] or
                       self.why=="timed-frozen" and episode==NAME[1]) else relative
        record="other" if self.why=="timed-new-owner" and episode==NAME[1] and relative>=12000 else "fixture-only"
        tick=round(self.time*1000)
        if self.why=="timed-android30-publications":
            position=relative//3000*3000
            tick=round(self.since*1000)+position
        if self.why=="timed-position-jump" and episode==NAME[1] and relative>=12000:
            position+=5100
        return N(position=position,owner=(42,101,0),record_tag=record,updated=tick,
                 title="TITLE_MATCH",status="PLAYING",speed=1.)

    def control(self,key,*,timeout):
        if key=="OWNED_FULLSCREEN":return self.phase=="FULL"
        if key in ("COMMENT_TINT","COMMENT_TINT_DETAIL"):
            self.time+=.25
            if key=="COMMENT_TINT_DETAIL":
                if self.why.startswith("timed-"):
                    if self.why=="timed-android30-publications":self.time+=1.
                    pos=self.time-self.since
                    self.visual.append(round(pos,2))
                    code="EMPTY"
                    if 12<=pos<25:
                        code="GREEN_UNSCOPED" if pos<18 or self.why=="timed-never-strict" else "NEW_BAND"
                    if self.why=="timed-lead-colour" and pos<12:code="GREEN_UNSCOPED"
                    if self.why=="timed-old" and 12<=pos<25:code="RED_UNSCOPED"
                    if self.why=="timed-tail-colour" and pos>=28:code="NEW_BAND"
                    if self.why=="timed-late-result" and 12<=pos<25:
                        self.time+=9
                        code="NEW_BAND"
                    if self.why=="timed-old-wire" and 12<=pos<25:
                        route=self.catalog.route(M["XML"][0])
                        self.script.begin(route);self.script.body_sent(route)
                    return N(observation=key+"_"+code)
                code={"green-only":"GREEN_UNSCOPED","old-band":"OLD_BAND",
                      "mix":"TWO_BANDS","old-wire-complete":"TWO_BANDS"}.get(self.why,"NEW_BAND")
                return N(observation=key+"_"+code)
            code={"old-photo":"OLD","no-colour":"EMPTY"}.get(self.why,"NEW")
            return N(observation=key+"_"+code)
        raise AssertionError(key)

    def run(self,*,natural_since=None,detailed_colours=False,timed_colours=False):
        tv={"require":self.req,"wait":self.wait,"shell":self.sh,"Stop":ValueError}
        owner=N(pid="42",verify=lambda *_:None)
        codec={"scope":lambda item,pid:item is not None and item.owner[0]==pid,
               "same":lambda a,b:a.owner==b.owner and a.record_tag==b.record_tag,
               "guest_tick":lambda sh:None if self.why=="timed-invalid-clock" else int(self.time*1000)}
        vod={"PKG":"com.fongmi.android.tv","EPISODES":NAME,"MEDIA":MEDIA,"SHOW":"Atlas Series 593",
             "choose_dpad":self.focus,"prime_detail":lambda *a:None,"observed_episode":self.sample,
             "current_window":lambda tv,name:self.phase=="HOME"}
        proof={"parse":lambda r,t:N(status="SESSION_MISSING" if self.why!="failed-release" else "PLAYING",active=True),
               "publication_pair":runpy.run_path(str(D/"tv-ci-media-proof.py"))["publication_pair"]}
        def before_key(k):
            if self.why in ("early-first","natural-first","natural-frozen","natural-before-home") and k==MEDIA[0] or self.why=="early-second" and k==MEDIA[1]:
                raise ValueError("VOD_MEDIA_ALREADY_REQUESTED")
            if self.why=="untrusted-message":
                raise ValueError("data the receipt is not allowed to output")
            return self.time
        journal=N(untouched_media_gate=before_key,newly_started=lambda item,_:item in self.requests,
                  full_file_after=lambda item,cut:item in self.requests and self.why!="natural-before-home")
        return T["exercise"](tv,vod,proof,codec,owner,self.inspect,self.choose,self.control,
                             self.script,journal,self.result.append,deadline=132.,now=lambda:self.time,
                             natural_since=natural_since,note=self.notes.append,detailed_colours=detailed_colours,
                             timed_colours=timed_colours)


class Proof(unittest.TestCase):
    def test_complete_real_order_with_fake_player(self):
        p=Probe();self.assertTrue(p.run())
        self.assertEqual(p.command,["DPAD_CENTER","DPAD_CENTER","DPAD_CENTER","BACK","BACK"])
        self.assertEqual(p.result[-1],"P09_NORMAL_BACK_RELEASE")

    def test_no_old_solicited_search_no_second_key(self):
        p=Probe("no-old-search")
        with self.assertRaises(ValueError):p.run()
        self.assertEqual(p.command,["DPAD_CENTER"])
        self.assertEqual(p.result,[])

    def test_false_game_no_new_media_no_current_comment_or_old_presence(self):
        for why in ("wrong-media","no-new-comment","old-photo","no-colour","old-source-wins","failed-release"):
            p=Probe(why)
            with self.assertRaises(ValueError):p.run()
            self.assertNotIn("P09_NORMAL_BACK_RELEASE",p.result,why)
            if why=="wrong-media":self.assertNotIn("P09_SECOND_PLAYING_AND_DELAYED_FIRST_RELEASED",p.result)
            if why in ("no-new-comment","old-photo","no-colour"):self.assertNotIn("P09_SCOPED_NEW_COLOUR_ON_ADVANCING_SECOND",p.result)

class PreKeyProof(unittest.TestCase):
    def test_never_relabels_requested_media_as_user_started(self):
        for issue,label,centers in (("early-first","P09_E01_MEDIA_PRECEDES_KEY",0),
                                    ("early-second","P09_E02_MEDIA_PRECEDES_KEY",1),
                                    ("untrusted-message","P09_E01_MEDIA_GATE_UNAVAILABLE",0)):
            with self.subTest(issue=issue):
                p=Probe(issue)
                with self.assertRaisesRegex(ValueError,"^"+label+"$"):
                    p.run()
                self.assertEqual(p.command.count("DPAD_CENTER"),centers)
                self.assertEqual(p.result,[] if not centers else ["P09_OLD_LOOKUP_HELD_AND_FIRST_PLAYING"])
                self.assertFalse(p.script.release.is_set())

class NaturalProof(unittest.TestCase):
    def test_real_natural_first_has_playing_dwell_and_does_not_press_e01_again(self):
        p=Probe("natural-first")
        self.assertTrue(p.run(natural_since=10.))
        self.assertEqual(p.notes,["P09_NATURAL_E01_PLAYING_BASELINE"])
        self.assertEqual(p.command,["DPAD_CENTER","DPAD_CENTER","BACK","BACK"])
        self.assertEqual(p.result[-1],"P09_NORMAL_BACK_RELEASE")

    def test_early_delivery_is_not_a_playback_clock(self):
        for reason,code in (("early-first","P09_E01_EARLY_NETWORK_WITHOUT_OWNED_PLAYBACK"),
                            ("natural-before-home","P09_E01_EARLY_NETWORK_WITHOUT_OWNED_PLAYBACK"),
                            ("natural-frozen","P09_E01_EARLY_PLAYBACK_NOT_ADVANCING")):
            with self.subTest(reason=reason):
                p=Probe(reason)
                with self.assertRaisesRegex(ValueError,"^"+code+"$"):
                    p.run(natural_since=10.)
                self.assertFalse(p.command)
                self.assertFalse(p.notes)
                self.assertFalse(p.result)

class DetailedColourProof(unittest.TestCase):
    def test_split_geometry_and_wire_without_promoting_partial_results(self):
        for issue,code,wire in (("green-only","P09_OPTICAL_GREEN_UNSCOPED","P09_WIRE_NO_OLD_XML_AT_SAMPLE"),
              ("old-band","P09_OPTICAL_OLD_BAND","P09_WIRE_NO_OLD_XML_AT_SAMPLE"),
              ("mix","P09_OPTICAL_TWO_BANDS","P09_WIRE_NO_OLD_XML_AT_SAMPLE"),
              ("old-wire-only","P09_OLD_XML_AFTER_EPISODE_CHANGE","P09_WIRE_OLD_XML_REQUESTED"),
              ("old-wire-complete","P09_OPTICAL_TWO_BANDS","P09_WIRE_OLD_XML_COMPLETED")):
            with self.subTest(issue=issue):
                p=Probe(issue)
                with self.assertRaisesRegex(ValueError,"^"+code+"$"):
                    p.run(detailed_colours=True)
                self.assertEqual(p.notes,[wire])
                self.assertNotIn("P09_SCOPED_NEW_COLOUR_ON_ADVANCING_SECOND",p.result)
                self.assertNotIn("P09_NORMAL_BACK_RELEASE",p.result)

    def test_new_band_retains_all_prior_playback_and_exit_checks(self):
        p=Probe()
        self.assertTrue(p.run(detailed_colours=True))
        self.assertFalse(p.notes)
        self.assertEqual(p.result[-1],"P09_NORMAL_BACK_RELEASE")

class TimedCueProof(unittest.TestCase):
    def test_distinct_times_empty_strict_green_empty_and_back(self):
        p=Probe("timed-ordinary")
        self.assertTrue(p.run(detailed_colours=True,timed_colours=True))
        self.assertTrue(any(t<12 for t in p.visual))
        self.assertTrue(any(12<=t<18 for t in p.visual),"unscoped first cue cannot pass")
        self.assertTrue(any(18<=t<25 for t in p.visual),"later strict band needed")
        self.assertTrue(any(28<t<35 for t in p.visual))
        self.assertEqual(p.result[-2:],["P09_SCOPED_NEW_COLOUR_ON_ADVANCING_SECOND","P09_NORMAL_BACK_RELEASE"])
        self.assertEqual(p.command,["DPAD_CENTER","DPAD_CENTER","DPAD_CENTER","BACK","BACK"])

    def test_api30_stored_publication_model_and_slow_helper(self):
        p=Probe("timed-android30-publications")
        self.assertTrue(p.run(detailed_colours=True,timed_colours=True))
        self.assertTrue(any(t>28 for t in p.visual))
        self.assertEqual(p.result[-1],"P09_NORMAL_BACK_RELEASE")

    def test_bounded_timed_failures_cannot_emit_optical_or_release_pass(self):
        cases={"timed-never-strict":"P09_OPTICAL_GREEN_UNSCOPED",
               "timed-lead-colour":"P09_LEAD_COLOURED",
               "timed-tail-colour":"P09_TAIL_COLOURED",
               "timed-old":"P09_OPTICAL_RED_UNSCOPED",
               "timed-old-wire":"P09_OLD_XML_AFTER_EPISODE_CHANGE",
               "timed-late-result":"P09_TIMED_NEW_ONLY_OVERLAY_UNWITNESSED",
               "timed-new-owner":"P09_TIMED_NEW_ONLY_OVERLAY_UNWITNESSED",
               "timed-position-jump":"P09_TIMED_NEW_ONLY_OVERLAY_UNWITNESSED",
               "timed-frozen":"P09_LEAD_CLEAR_UNWITNESSED",
               "timed-invalid-clock":"P09_LEAD_CLEAR_UNWITNESSED"}
        for issue,code in cases.items():
            with self.subTest(issue=issue):
                p=Probe(issue)
                with self.assertRaisesRegex(ValueError,"^"+code+"$"):
                    p.run(detailed_colours=True,timed_colours=True)
                self.assertEqual(len(p.result),2)
                self.assertNotIn("BACK",p.command)
                if issue=="timed-old-wire":self.assertEqual(p.notes,["P09_WIRE_OLD_XML_COMPLETED"])

    def test_no_timed_optical_without_v39_detailed_owner_probe(self):
        p=Probe("timed-ordinary")
        with self.assertRaisesRegex(ValueError,"^P09_TIMED_COLOUR_SCOPE$"):
            p.run(timed_colours=True)
        self.assertFalse(p.command)

if __name__=="__main__":unittest.main(verbosity=2)
