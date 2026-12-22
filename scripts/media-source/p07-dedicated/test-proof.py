import dataclasses,pathlib,runpy,unittest
D=pathlib.Path(__file__).resolve().parent
M=runpy.run_path(str(D/"proof.py"));R=M["Reading"];E=M["Event"];f=M["journey"]
TITLE="AtlasRemoteSeek593"
class Guest:
    def __init__(self,issue=""):
        self.issue=issue;self.t=100000;self.u=self.t
        self.pos=10190;self.mode="PLAYING";self.keys=[];self.released=False
        self.win="88aa";self.who=2222;self.tag="session";self.title=TITLE
    def clock(self):return self.t/1000.
    def read(self):
        # The two times are in the guest monotonic domain, independent of host time.
        return R(self.win,self.who,self.tag,self.title,self.mode,self.pos,self.u,self.t,1. if self.mode=="PLAYING" else None)
    def wait(self,callback,seconds):
        end=self.t+int(seconds*1000)
        while self.t<end:
            if x:=callback():return x
            self.t+=510
            if self.mode=="PLAYING" and not (self.issue=="frozen resume" and len(self.keys)>=4):
                self.pos+=510;self.u=self.t
            if self.issue=="drifts while paused" and self.mode=="PAUSED":self.pos+=510
            if hasattr(self,"late") and self.t>=self.late:
                self.pos+=self.delta;self.u=self.t
                del self.late
        return None
    def current_body_and_focus(self):return self.issue not in ("no body","no focus")
    def key(self,key,prior):
        self.keys.append(key)
        start=self.t+50;self.t+=170
        bad=self.issue
        if bad=="lost ack":return None
        if bad!="wrong clock" or key!=M["FORWARD"]:self.u=self.t
        else:self.u=start-1
        if key in (M["PAUSE"],M["PLAY"]):self.mode="PAUSED" if self.mode=="PLAYING" else "PLAYING"
        if key==M["FORWARD"]:
            self.pos+=30000 if bad=="double seek" else 10000 if bad=="UI increments" else 15000
            if bad=="double seek late":self.late,self.delta=self.t+250,15000
            if bad=="intermediate then intended":self.pos-=5000;self.late,self.delta=self.t+840,5000
            if bad=="foreign session":self.tag="new session"
            if bad=="foreign root":self.win="new window"
            if bad=="changed title":self.title="unrelated"
        if key==M["REWIND"]:
            self.pos+=-10000 if bad=="ambiguous rewind" else 5000 if bad=="no reverse" else -5000
            if bad=="changed pid":self.who=4111
        return E(key,start,self.t,prior)
    def back_and_release(self,last):
        self.released=True
        return self.issue not in ("service retained","foreign final")
class Spec(unittest.TestCase):
    def run_case(self,issue=""):
        device=Guest(issue);facts=[]
        run=lambda:f(device,facts.append,deadline=350.,title=TITLE,clock=device.clock)
        return device,facts,run
    def test_remote_four_exact_keys_and_release(self):
        y,g,r=self.run_case();self.assertTrue(r())
        self.assertEqual(y.keys,list(M["KEYS"]));self.assertTrue(y.released);self.assertEqual(tuple(g),M["PHASES"])
    def test_unqualified_foreground_or_asset_is_zero_keys(self):
        for issue in ("no body","no focus"):
            y,g,r=self.run_case(issue)
            with self.assertRaisesRegex(ValueError,"BODY_OR_FOCUS"):r()
            self.assertFalse(y.keys);self.assertFalse(g)
    def test_wrong_distance_including_ui_and_double_seek(self):
        for issue in ("double seek","UI increments","wrong clock"):
            y,g,r=self.run_case(issue)
            with self.assertRaisesRegex(ValueError,"SEEK_DISTANCE_FORWARD"):r()
            self.assertEqual(y.keys,list(M["KEYS"][:2]));self.assertEqual(g,[M["PHASES"][0]])
    def test_two_movements_cannot_pass_an_intermediate_single_target(self):
        for issue in ("double seek","double seek late"):
            y,g,r=self.run_case(issue)
            with self.assertRaisesRegex(ValueError,"SEEK_DISTANCE_FORWARD_THIRTY_SECOND_DELTA$"):r()
            self.assertEqual(y.keys,list(M["KEYS"][:2]))
            self.assertEqual(g,[M["PHASES"][0]])
    def test_delayed_intended_move_can_supersede_intermediate_sample(self):
        y,g,r=self.run_case("intermediate then intended")
        self.assertTrue(r());self.assertEqual(tuple(g),M["PHASES"])
    def test_ten_rewind_is_ambiguous_not_counted(self):
        y,g,r=self.run_case("ambiguous rewind")
        with self.assertRaisesRegex(ValueError,"SEEK_DISTANCE_REWIND_AMBIGUOUS_TEN$"):r()
        self.assertEqual(y.keys,list(M["KEYS"][:3]))
        self.assertEqual(g,list(M["PHASES"][:2]))
    def test_ambiguous_ack_no_repeat(self):
        y,g,r=self.run_case("lost ack")
        with self.assertRaisesRegex(ValueError,"KEY_ACK_AMBIGUOUS"):r()
        self.assertEqual(y.keys,[M["PAUSE"]]);self.assertFalse(g)
    def test_retained_session_and_ownership(self):
        for issue,count in (("foreign session",2),("foreign root",2),("changed title",2),("changed pid",3)):
            y,g,r=self.run_case(issue)
            with self.assertRaisesRegex(ValueError,"AFTER_KEY_OWNER|BAD_SAMPLE"):r()
            self.assertEqual(len(y.keys),count);self.assertFalse(y.released)
    def test_held_position_and_reverse_are_not_implicit(self):
        for label,n in (("drifts while paused",1),("no reverse",3)):
            y,g,r=self.run_case(label)
            with self.assertRaisesRegex(ValueError,"PAUSE_HOLD|SEEK_DISTANCE_REWIND"):r()
            self.assertEqual(len(y.keys),n);self.assertFalse(y.released)
    def test_release_and_real_publications_required(self):
        for label in ("frozen resume","service retained","foreign final"):
            y,g,r=self.run_case(label)
            with self.assertRaisesRegex(ValueError,"RELEASE_OR_PROGRESS"):r()
            self.assertEqual(g,list(M["PHASES"][:3]));self.assertEqual(len(y.keys),4)
    def test_advance_must_not_be_a_single_forged_publication(self):
        y=Guest();a=y.read()
        b=dataclasses.replace(a,position=a.position+700,device=a.device+700)
        self.assertFalse(M["playing_pair"](a,b))
        b=dataclasses.replace(b,published=a.published+700)
        self.assertTrue(M["playing_pair"](a,b))
if __name__=="__main__":unittest.main(verbosity=2)
