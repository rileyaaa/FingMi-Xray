"""Normal keys on exact synthetic owned geometry plus adversarial no-action checks."""
from types import SimpleNamespace
from pathlib import Path
import runpy
import unittest
C=runpy.run_path(str(Path(__file__).with_name("case.py")))
R=C["R"];P=C["PHASES"];Stop=R["Stop"]
PRIMARY=("481","aa45")
SECOND=("481","aa67")
SELECT=("481","bb46")
SHEET=("481","cc45")

class Tree:
    def __init__(self):self.rows=[]
    def add(self,id,rect,flag=1,tag="_",parent=0):
        self.rows.append(",".join(map(str,(parent,id,*rect,flag,tag))))
        return len(self.rows)
    def raw(self):return R["UI"]+";"+";".join(self.rows)

class TV:
    def __init__(self,fault="",first=PRIMARY):
        self.first=first;self.mode="FULL";self.focus="";self.tab="tabAppearance";self.density=0;self.top=True
        self.short=[];self.at=0.;self.fault=fault;self.owner_reads=0
    def window(self):
        self.owner_reads+=1
        a={"FULL":self.first,"RAIL":self.first,"SELECT":SELECT,"SET":SHEET}[self.mode]
        if self.fault=="foreign" and self.owner_reads>2:return ("482",a[1])
        return a
    def packet(self):
        f=Tree()
        if self.mode in ("FULL","RAIL"):
            l=f.add("progressLayout",(0,0,1000,600))
            v=f.add("video",(0,0,1000,600),11 if self.mode=="FULL" else 3,parent=l)
            if self.mode=="RAIL":
                c=f.add("control",(0,444,1000,600),parent=v)
                row=f.add("action",(80,500,920,570),parent=c)
                for i,k in enumerate(("player","reset","replay","speed","scale","text","audio","danmaku","opening","ending")):
                    f.add(k,(85+i*82,510,153+i*82,559),15 if self.focus==k else 7,parent=row)
            if self.fault=="wrong_root":f.add("recycler",(1,1,20,20))
        if self.mode=="SELECT":
            f.add("title",(70,300,330,340),tag="SELECT")
            for i,k in enumerate(("content","search","choose","setting")):
                f.add(k,(570+i*80,316,630+i*80,368),15 if self.focus==k else 7,tag="GEAR" if k=="setting" else "_")
            p=f.add("recycler",(20,389,980,592))
            if self.focus=="item":f.add("item",(25,410,978,480),15,parent=p)
        if self.mode=="SET":
            f.add("heading",(410,30,650,75),tag="SETTINGS")
            f.add("reset",(800,28,920,72),15 if self.focus=="reset" else 7)
            g=f.add("tabGroup",(500,100,991,154))
            for i,k in enumerate(R["TABS"]):
                offset=114*i
                if self.fault=="bad_tabs" and i==3:offset-=20
                f.add(k,(503+offset,104,620+offset,150),23+(8 if self.focus==k else 0)+(32 if self.tab==k else 0),parent=g)
            if self.tab=="tabDensity":
                idx=R["DENS"].index(self.focus) if self.focus in R["DENS"] else 0
                # At first the lower sliders are not in the viewport. A real
                # NestedScrollView reveals them with each normal move.
                first=max(0,min(idx-2,3))
                for i,k in enumerate(R["DENS"][first:first+4]):
                    f.add(k,(530,205+i*80,952,250+i*80),3+(8 if self.focus==k else 0))
                    if k=="maxTopLinesSlider":
                        f.add("maxTopLinesValue",(911,171+i*80,950,201+i*80),
                              tag="AUTO" if self.density==0 else "ONE")
            if self.tab=="tabDisplay":
                for i,k in enumerate(R["SHOW"][:3]):
                    f.add(k,(810,202+i*64,870,244+i*64),
                          23+(8 if self.focus==k else 0)+(32 if k!="showTopSwitch" or self.top else 0))
        return f.raw()
    def wait(self,p,label,seconds):
        for _ in range(4):
            s=p()
            if s:return s
            self.at+=.15
        raise Stop(label)
    def send(self,key):
        self.short.append((self.mode,self.focus,key))
        if self.mode=="FULL" and key=="MENU":self.mode="RAIL";self.focus="player";return
        if self.mode=="RAIL":
            ids=("player","reset","replay","speed","scale","text","audio","danmaku","opening","ending")
            if key in ("DPAD_RIGHT","DPAD_LEFT"):
                self.focus=ids[ids.index(self.focus)+(1 if key=="DPAD_RIGHT" else -1)];return
            assert key=="DPAD_CENTER" and self.focus=="danmaku";self.mode="SELECT";self.focus="item";return
        if self.mode=="SELECT":
            if key=="DPAD_UP" and self.focus=="item":self.focus="choose";return
            if key in ("DPAD_RIGHT","DPAD_LEFT"):
                ids=("content","search","choose","setting")
                self.focus=ids[ids.index(self.focus)+(1 if key=="DPAD_RIGHT" else -1)];return
            assert key=="DPAD_CENTER" and self.focus=="setting";self.mode="SET";self.focus="reset";self.tab="tabAppearance";return
        assert self.mode=="SET"
        if key=="BACK":
            self.mode="FULL";self.focus="";return
        if self.focus=="reset":
            assert key=="DPAD_DOWN";self.focus=self.tab;return
        if self.focus in R["TABS"]:
            if key in ("DPAD_RIGHT","DPAD_LEFT"):
                a=R["TABS"];self.focus=self.tab=a[a.index(self.focus)+(1 if key=="DPAD_RIGHT" else -1)];return
            assert key=="DPAD_DOWN"
            self.focus=(R["DENS"] if self.tab=="tabDensity" else R["SHOW"])[0];return
        if key=="DPAD_DOWN":
            x=R["DENS"] if self.tab=="tabDensity" else R["SHOW"]
            self.focus=x[x.index(self.focus)+1];return
        if self.focus=="maxTopLinesSlider":
            assert key in ("DPAD_RIGHT","DPAD_LEFT")
            if self.fault!="no_slider_effect":self.density=1 if key=="DPAD_RIGHT" else 0
        else:
            assert key=="DPAD_CENTER" and self.focus=="showTopSwitch"
            if self.fault!="no_switch_effect":self.top=not self.top
    def remote(self,deadline=700.):
        return R["Remote"](self.window,self.packet,self.send,lambda:self.mode=="FULL",self.wait,
                           deadline=deadline,clock=lambda:self.at)

class Stock:
    def __init__(self,dev,fault=""):
        self.dev=dev;self.fault=fault;self.round=0;self.probes=[];self.exits=[];self.calls=[]
    def arm(self):self.round+=1;return self.round
    def passed(self,gate):return gate==self.round and (self.fault!="no_reopen_wire" or gate==1)
    def start(self,g):
        self.calls.append(("start",g));self.dev.first=PRIMARY if g==1 or self.fault=="old_window" else SECOND
        if self.fault=="lost_prefs" and g==2:self.dev.top=True
        return self.dev.first
    def see(self,a,kind):
        self.probes.append(kind)
        actual="FULL" if self.dev.top and self.dev.density==0 else "ONE" if self.dev.top else "TOP_OFF"
        if kind=="CLEAR":actual="CLEAR"
        if kind!=actual:raise Stop("FAKE_OPTICAL_NOT_WITNESSED")
    def exit(self,a):
        self.exits.append(a)
        if self.fault=="never_release":raise Stop("FAKE_SERVICE_ACTIVE")

class Checks(unittest.TestCase):
    def test_two_entries_and_exact_regular_adjustments(self):
        d=TV();s=Stock(d);p=[]
        self.assertTrue(C["stages"](s,d.remote(),s.arm,s,p.append))
        self.assertEqual(p,list(P));self.assertEqual(s.exits,[PRIMARY,SECOND])
        self.assertEqual(s.probes,["CLEAR","FULL","ONE","TOP_OFF","TOP_OFF","ONE","FULL"])
        self.assertEqual([k for mode,at,k in d.short if at=="maxTopLinesSlider"],["DPAD_RIGHT","BACK","BACK","DPAD_LEFT","BACK"])
        self.assertEqual([k for mode,at,k in d.short if at=="showTopSwitch"],["DPAD_CENTER","BACK","BACK","DPAD_CENTER","BACK"])
        self.assertEqual((d.density,d.top),(0,True))
    def test_owned_visible_rail_never_toggles_menu(self):
        d=TV();d.mode="RAIL";d.focus="audio"
        d.remote().top(PRIMARY,True,False)
        self.assertNotIn(("RAIL","audio","MENU"),d.short)
        self.assertEqual(d.short[0],("RAIL","audio","DPAD_RIGHT"))
    def test_stale_owner_bad_geometry_and_deadline_do_not_mutate(self):
        for fault,deadline in (("foreign",700.),("wrong_root",700.),("bad_tabs",700.),("",3.)):
            d=TV(fault);s=Stock(d);seen=[]
            with self.subTest(fault=fault),self.assertRaises(Stop):
                C["stages"](s,d.remote(deadline),s.arm,s,seen.append)
            self.assertNotIn(("SET","maxTopLinesSlider","DPAD_RIGHT"),d.short)
            if fault!="bad_tabs":self.assertEqual(d.short,[])
            self.assertEqual(seen,list(P[:1]))
    def test_readback_not_retry_and_no_false_phase(self):
        for f,n in (("no_slider_effect",1),("no_switch_effect",2)):
            d=TV(f);s=Stock(d);out=[]
            with self.subTest(f=f),self.assertRaisesRegex(Stop,"AFTER"):
                C["stages"](s,d.remote(),s.arm,s,out.append)
            self.assertEqual(out,list(P[:n]))
            self.assertEqual(sum(k in [("SET","maxTopLinesSlider","DPAD_RIGHT"),
                                       ("SET","showTopSwitch","DPAD_CENTER")] for k in d.short),n)
    def test_new_activity_and_release_and_actual_off_image_required(self):
        for f,emitted in (("no_reopen_wire",3),("old_window",3),("lost_prefs",3),("never_release",3)):
            d=TV();s=Stock(d,f);out=[]
            with self.subTest(f=f),self.assertRaises(Stop):
                C["stages"](s,d.remote(),s.arm,s,out.append)
            self.assertEqual(out,list(P[:emitted]))
    def test_no_raw_payload_or_false_status(self):
        d=TV()
        def packet(x):
            return SimpleNamespace(returncode=0,stdout="INSTRUMENTATION_STATUS: probe="+x+"\n"+
                "INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
        self.assertEqual(C["packet"](R["UI"],packet(d.packet())),d.packet())
        for wrong in (packet(d.packet()+"\nprivate"),packet(d.packet()+",url"),packet(d.packet().replace("video","private"))):
            self.assertEqual(C["packet"](R["UI"],wrong),"")
        self.assertEqual(C["packet"](R["PIXEL"],packet("P09_MGMT_PIXEL_6_TOP_OFF")),"P09_MGMT_PIXEL_6_TOP_OFF")
        self.assertEqual(C["packet"](R["PIXEL"],packet("P09_MGMT_PIXEL_6_ANY")),"")
    def test_both_same_frame_epoch_and_actual_advancing(self):
        def sample(pos,updated,tag="record",pid=481):
            return SimpleNamespace(position=pos,updated=updated,owner=(pid,0,0),record_tag=tag)
        codec={"scope":lambda s,p:s is not None and s.owner[0]==p,
               "same":lambda x,y:(x.owner,x.record_tag)==(y.owner,y.record_tag)}
        raw=C["visible_kind"]
        a=raw("P09_MGMT_PIXEL_6_ONE",sample(6050,10000),sample(6300,10250),10020,10400,PRIMARY,"ONE",codec)
        b=raw("P09_MGMT_PIXEL_7_ONE",sample(7050,11000),sample(7270,11220),11020,11400,PRIMARY,"ONE",codec)
        self.assertTrue(C["two"](a,b));self.assertFalse(C["two"](a,a))
        for mode,after,end,scope in (
          ("P09_MGMT_PIXEL_5_ONE",sample(6300,10250),10400,PRIMARY),
          ("P09_MGMT_PIXEL_6_ONE",sample(6300,10250,"other"),10400,PRIMARY),
          ("P09_MGMT_PIXEL_6_ONE",sample(6300,10250),13000,PRIMARY),
          ("P09_MGMT_PIXEL_6_TOP_OFF",sample(6300,10250),10400,PRIMARY)):
            self.assertIsNone(raw(mode,sample(6050,10000),after,10020,end,scope,"ONE",codec))
        self.assertIsNone(raw("P09_MGMT_PIXEL_6_ONE",sample(6050,10000),sample(6240,10210),10020,10400,("482","aa45"),"ONE",codec))

if __name__=="__main__":unittest.main(verbosity=2)
