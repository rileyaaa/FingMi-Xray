import runpy,unittest
from pathlib import Path
from xml.etree.ElementTree import Element,SubElement
from itertools import chain
ROOT=Path(__file__).resolve().parent
c=runpy.run_path(str(ROOT/"home-history-seed.py"))
v=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
PKG=v["PKG"]
FILMS=c["FILMS"]

def confirm(ok,code):
    if not ok:raise ValueError(code)

class Guest:
    def __init__(self,focus="tab"):
        self.focus=focus; self.win="a1b2c3"; self.pid="1234"
        self.bad=None;self.keys=[]; self.t=10.;self.notes=[]
    def clock(self):return self.t
    def wait(self,cb,code,s):
        until=self.t+s
        while self.t<until:
            if (value:=cb()) is not None:return value
            self.t+=.5
        raise ValueError(code)
    def snap(self):
        owner=(self.pid,self.win,PKG,".ui.activity.VodActivity")
        self.t+=.04
        root=Element("hierarchy")
        def add(parent,kind,rect,*,text="",cid="",enabled=True,focusable=False,focused=False,clickable=False):
            attrs=dict(zip(("enabled","focusable","focused","clickable"),("true" if x else "false"
                         for x in (enabled,focusable,focused,clickable)),strict=True))
            attrs.update({"resource-id":PKG+":id/"+cid if cid else "","package":PKG,"class":"android.widget."+kind,
                         "text":text,"visible-to-user":"true","bounds":f"[{rect[0]},{rect[1]}][{rect[2]},{rect[3]}]"})
            return SubElement(parent,"node",attrs)
        header=add(root,"FrameLayout",(0,20,880,115),cid="recycler")
        add(header,"TextView",(25,30,170,105),text=v["CATEGORY"],cid="text",focusable=True,focused=self.focus=="tab")
        pager=add(root,"FrameLayout",(0,140,880,560),cid="pager")
        grid=add(pager,"FrameLayout",(0,140,880,560),cid="recycler")
        for i,name in enumerate(FILMS):
            if self.bad=="missing" and i==1:continue
            if self.bad=="overlap" and i==1:x=140
            else:x=40+320*i
            z=5 if self.focus==name else 0
            center=add(grid,"FrameLayout",(x-z,180-z,x+252+z,405+z),focusable=True,focused=self.focus==name,clickable=True)
            add(center,"TextView",(x+8,315,x+230,370),text=name,cid="name")
        if self.bad=="extra":add(grid,"Button",(650,180,855,405),clickable=True,focusable=True,text="unowned")
        if self.bad=="dup":add(grid,"TextView",(790,430,855,490),text=FILMS[0],cid="name")
        return owner,tuple(root.iter("node"))
    def press(self,owner,key):
        self.keys.append(key);self.notes.append(("key",self.t))
        if self.bad=="changed":self.win="xyz246";return
        if self.bad=="stuck":return
        if self.bad=="late":
            self.t+=30.;return
        if key=="DPAD_DOWN" and self.focus=="tab":self.focus=FILMS[0]
        elif key=="DPAD_RIGHT" and self.focus==FILMS[0]:self.focus=FILMS[1]
        elif key=="DPAD_LEFT" and self.focus==FILMS[1]:self.focus=FILMS[0]
        elif key=="DPAD_CENTER" and self.focus in FILMS:pass
        else:raise AssertionError(key)
    def gate(self):
        self.notes.append(("gate",self.t))
        return self.t
    def run(self,film,*,time=80.):
        return c["select"](v,self.snap,self.press,self.wait,confirm,"1234",film,self.gate,
                           deadline=self.t+time,clock=self.clock)

class SeedTest(unittest.TestCase):
    def test_initial_tab_selects_south_with_actual_focus_witness(self):
        g=Guest()
        when=g.run(FILMS[1])
        self.assertEqual(["DPAD_DOWN","DPAD_RIGHT","DPAD_CENTER"],g.keys)
        self.assertEqual(FILMS[1],g.focus)
        self.assertEqual([("gate",when),("key",when)],g.notes[-2:])
    def test_known_other_card_to_north_and_direct_owned_card(self):
        g=Guest(FILMS[1]);g.run(FILMS[0])
        self.assertEqual(["DPAD_LEFT","DPAD_CENTER"],g.keys)
        g=Guest(FILMS[0]);g.run(FILMS[0])
        self.assertEqual(["DPAD_CENTER"],g.keys)
    def test_no_false_focus_or_unknown_visible_shape(self):
        for code in ("missing","overlap","dup","extra","unfocused"):
            with self.subTest(code=code):
                g=Guest("other" if code=="unfocused" else "tab");g.bad=code
                with self.assertRaisesRegex(ValueError,"^A04_SEED_CATEGORY_CARDS_UNWITNESSED$"):g.run(FILMS[0])
                self.assertEqual([],g.keys)
    def test_wrong_owner_or_not_enough_time_zero_keys(self):
        g=Guest();g.pid="8765"
        with self.assertRaisesRegex(ValueError,"^A04_SEED_CATEGORY_OWNER_CHANGED$"):g.run(FILMS[1])
        self.assertEqual([],g.keys)
        g=Guest()
        with self.assertRaisesRegex(ValueError,"^A04_SEED_CATEGORY_BUDGET$"):g.run(FILMS[1],time=25.)
        self.assertEqual([],g.keys)
    def test_stuck_wrong_window_late_never_activates(self):
        for mode,code in (("stuck","DIRECTION_UNWITNESSED"),("changed","OWNER_CHANGED"),("late","DEADLINE")):
            with self.subTest(mode=mode):
                g=Guest();g.bad=mode
                with self.assertRaisesRegex(ValueError,"^A04_SEED_CATEGORY_"+code+"$"):
                    g.run(FILMS[1],time=32.)
                self.assertEqual(["DPAD_DOWN"],g.keys)
                self.assertNotIn("gate",list(x[0] for x in g.notes))

if __name__=="__main__":unittest.main(verbosity=2)
