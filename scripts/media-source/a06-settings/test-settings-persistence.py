"""Executable synthetic setting UI and cold-restart negative controls. Not Android."""
from pathlib import Path
import runpy
from types import SimpleNamespace as NS
import unittest
import xml.etree.ElementTree as ET

M=runpy.run_path(str(Path(__file__).resolve().with_name("settings-persistence.py")))
P=M["PKG"]
class Fake:
    def __init__(self,issue="",locale=0):
        self.pid="420";self.app=True;self.page="HomeActivity";self.w=0
        self.val=[False,2];self.locale=locale;self.stop=0;self.restarts=0;self.sent=[]
        self.issue=issue; self.tv={"start":self.start}
    def window(self):return (str(self.w),P,"toy."+self.page)
    def owns(self,pk,c):return self.window() if self.app and pk==P and self.page==c else None
    def screen(self,c):
        got=self.owns(P,c)
        if got is None:raise ValueError("WRONG_SURFACE")
        return got
    def settings(self):
        assert self.page=="HomeActivity";self.w+=1;self.page="SettingActivity"
        if self.issue=="WARM_PID" and self.w==2:self.pid="990"
        return self.window()
    def back(self,owner):
        assert owner==self.window();self.page="HomeActivity"
    def snapshot(self,pk,activity):
        if self.page!=activity:return None
        labels,lens=M["LOCALES"][self.locale]
        shelf=ET.Element("board"); nodes=[]
        for i,(tag,value) in enumerate((("incognito",labels[self.val[0]]),("size",lens[self.val[1]]))):
            y=81+i*70
            row=ET.SubElement(shelf,"node",dict(package=P,**{"resource-id":P+":id/"+tag},bounds=f"[20,{y}][550,{y+55}]",
                                          enabled="true",focusable="true",clickable="true"))
            leaf=ET.SubElement(row,"node",dict(package=P,**{"resource-id":P+":id/"+tag+"Text"},bounds=f"[340,{y+10}][540,{y+50}]",text=value))
            if i==1 and self.issue=="LABEL":leaf.set("text","unrecognized")
            if i==1 and self.issue=="DUP":ET.SubElement(shelf,"node",row.attrib)
            if i==1 and self.issue=="OUTSIDE":leaf.set("bounds","[600,220][700,260]")
        win=(str(self.w),"fixture.other","toy.SettingActivity") if self.issue=="FOREIGN" else self.window()
        return NS(owner=win,nodes=tuple(shelf.iter("node")))
    def wait(self,fn,reason,_timeout):
        for _ in range(4):
            x=fn()
            if x:return x
        raise ValueError(reason)
    def click(self,sel,cls,anchor):
        assert anchor==self.window()
        hit=[n for n in self.snapshot(P,cls).nodes if sel(n)]
        assert len(hit)==1
        name=hit[0].get("resource-id").split("/")[-1];self.sent.append(name)
        if name=="incognito":
            self.val[0]=not self.val[0]
            if self.issue=="COUPLED":self.val[1]=0
        elif name=="size":self.val[1]=(self.val[1]+1)%4
        else:raise AssertionError(name)
    def sh(self,*a,**kw):
        if a==("am","force-stop",P):
            self.stop+=1;self.app=False
            return NS(returncode=0,stdout="")
        if a==("pidof",P):
            return NS(returncode=127 if self.issue=="PID_STATUS_UNKNOWN" else 1,stdout="")
        raise AssertionError(a)
    def check(self):pass
    def launch(self):return self.start()
    def start(self):
        self.restarts+=1;self.app=True
        if self.issue=="LOST_COLD" and self.restarts==1:self.val=list(M["DEFAULT"])
        if self.issue=="LOST_RESET" and self.restarts==2:self.val=[False,3]
        if self.issue=="SAME_PID":return self.pid
        return str(421+self.restarts)

class Test(unittest.TestCase):
    def try_it(self,issue="",local=0):
        d=Fake(issue,local);r=[]
        self.assertTrue(M["trial"](d,r.append))
        self.assertEqual(r,list(M["PHASES"]))
        self.assertEqual(d.sent,["incognito","size","incognito","size","size","size"])
        self.assertEqual(d.val,[False,2]);self.assertEqual(d.stop,2);self.assertEqual(d.restarts,2);self.assertEqual(d.page,"HomeActivity")
    def test_clean_english_tw_and_cn_each_do_two_cold_readbacks(self):
        for i in range(3):
            with self.subTest(locale=i):self.try_it(local=i)
    def test_unknown_duplicate_foreign_or_clipped_label_never_sends_key(self):
        for issue in ("LABEL","DUP","OUTSIDE","FOREIGN"):
            with self.subTest(issue=issue):
                d=Fake(issue);r=[]
                with self.assertRaisesRegex(ValueError,"A06_PREFERENCE_READBACK_UNWITNESSED"):M["trial"](d,r.append)
                self.assertEqual((r,d.sent,d.stop),([],[],0))
    def test_changing_other_value_at_first_click_never_awards_warm(self):
        d=Fake("COUPLED");r=[]
        with self.assertRaisesRegex(ValueError,"A06_PREFERENCE_READBACK_UNWITNESSED"):M["trial"](d,r.append)
        self.assertEqual((r,d.sent,d.stop),([M["PHASES"][0]],["incognito"],0))
    def test_new_process_in_warm_check_is_not_persistence(self):
        d=Fake("WARM_PID");r=[]
        with self.assertRaisesRegex(ValueError,"A06_WARM_OWNER"):M["trial"](d,r.append)
        self.assertEqual(r,[M["PHASES"][0]])
    def test_no_proof_of_termination_does_not_launch(self):
        d=Fake("PID_STATUS_UNKNOWN");r=[]
        with self.assertRaisesRegex(ValueError,"A06_OLD_PID_STILL_PRESENT"):M["trial"](d,r.append)
        self.assertEqual((r,d.restarts), (list(M["PHASES"][:2]),0))
    def test_same_pid_after_relaunch_cannot_claim_cold_result(self):
        d=Fake("SAME_PID");r=[]
        with self.assertRaisesRegex(ValueError,"A06_NEW_PID_UNWITNESSED"):M["trial"](d,r.append)
        self.assertEqual(r,list(M["PHASES"][:2]))
    def test_lost_cold_setting_is_not_backfilled_from_warm_ui(self):
        d=Fake("LOST_COLD");r=[]
        with self.assertRaisesRegex(ValueError,"A06_PREFERENCE_READBACK_UNWITNESSED"):M["trial"](d,r.append)
        self.assertEqual(r,list(M["PHASES"][:2]))
    def test_reset_must_survive_a_second_cold_launch(self):
        d=Fake("LOST_RESET");r=[]
        with self.assertRaisesRegex(ValueError,"A06_PREFERENCE_READBACK_UNWITNESSED"):M["trial"](d,r.append)
        self.assertEqual((r,d.restarts),(list(M["PHASES"][:3]),2))


    def test_unattested_family_abisecond_android_or_mixed_interface_never_enters_guest(self):
        from unittest.mock import patch
        import time
        calls=[]
        shell=lambda *a,**_:calls.append(a)
        target=("A06_PREFS","arm64-v8a",30,"1",True,True)
        g=M["run"].__globals__
        with patch.dict(g,socket=NS(if_nameindex=lambda:[(1,"lo")])):
            for scope in (("A07",*target[1:]),(target[0],"armeabi-v7a",*target[2:]),
                          (*target[:2],28,*target[3:]),(*target[:3],"2",*target[4:]),
                          (*target[:4],1,True)):
                with self.assertRaisesRegex(ValueError,"A06_PREFERENCE_SCOPE_NOT_RUN"):
                    M["run"]({"shell":shell},{},scope,lambda *_:None,deadline=time.monotonic()+490.)
        with patch.dict(g,socket=NS(if_nameindex=lambda:[(1,"lo"),(2,"eth0")])):
            with self.assertRaisesRegex(ValueError,"A06_PREFERENCE_SCOPE_NOT_RUN"):
                M["run"]({"shell":shell},{},target,lambda *_:None,deadline=time.monotonic()+490.)
        self.assertEqual(calls,[])

    def test_remote_device_api_and_pid_read_before_using_exact_different_scope(self):
        from unittest.mock import patch
        import time
        log=[]
        d=Fake()
        def sh(*args,**kwargs):
            log.append(args)
            return {("getprop","ro.kernel.qemu"):"1",("getprop","ro.build.version.sdk"):"30",
                    ("pidof",P):"420"}[args]
        def driver(storage,tv,cut):
            self.assertLess(cut,time.monotonic()+460)
            return d
        with patch.dict(M["run"].__globals__,socket=NS(if_nameindex=lambda:[(1,"lo")]),settings_reader=driver):
            r=[]
            self.assertTrue(M["run"]({"shell":sh},{"Driver":driver},("A06_PREFS","arm64-v8a",30,"1",True,True),
                                     r.append,deadline=time.monotonic()+500.))
            self.assertEqual(r,list(M["PHASES"]))
        self.assertEqual(log,[("getprop","ro.kernel.qemu"),("getprop","ro.build.version.sdk"),("pidof",P)])

    def test_api30_idle_and_cross_window_are_distinct_and_remove_only_own_xml(self):
        import time
        class Base:
            def __init__(self,tv,until):
                self.sh=tv["shell"];self.until=until;self.watch=tv["watch"];self.reads=0
            def check(self):pass
            def owns(self,pkg,cls):
                self.reads+=1
                return ("aa" if self.reads==1 or self.watch!="WINDOW" else "bb",pkg,"toy."+cls)
        for state in ("OK","IDLE","WINDOW","PREFLIGHT_TOO_SHORT"):
            calls=[]
            def shell(*parts,timeout,check=False):
                calls.append((parts,timeout))
                if parts[0]=="uiautomator":
                    msg="ERROR: could not get idle state." if state=="IDLE" else "UI hierchary dumped to: "+parts[-1]
                    return NS(returncode=0,stdout=msg)
                if parts[0]=="cat":return NS(returncode=0,stdout=f'<hierarchy><node package="{P}"/></hierarchy>')
                if parts[:2]==("rm","-f"):return NS(returncode=0,stdout="")
                raise AssertionError(parts)
            ct={"Driver":Base,"clean_nodes":lambda text,pkg:[text],"Surface":lambda owner,nodes:(owner,nodes)}
            reader=M["settings_reader"](ct,dict(shell=shell,watch=state),
                    time.monotonic()+(15 if state=="PREFLIGHT_TOO_SHORT" else 35))
            with self.subTest(state=state):
                if state in ("IDLE","PREFLIGHT_TOO_SHORT"):
                    with self.assertRaisesRegex(ValueError,"IDLE" if state=="IDLE" else "BUDGET"):
                        reader.snapshot(P,"SettingActivity")
                else:
                    v=reader.snapshot(P,"SettingActivity")
                    self.assertIsNone(v) if state=="WINDOW" else self.assertEqual(v,(("aa",P,"toy.SettingActivity"),[f'<hierarchy><node package="{P}"/></hierarchy>']))
                if state=="PREFLIGHT_TOO_SHORT":self.assertEqual(calls,[])
                else:
                    self.assertEqual(calls[0][1],12)
                    self.assertEqual(calls[0][0][-1],calls[-1][0][-1])
                    self.assertEqual(calls[-1][0][:2],("rm","-f"))
                    self.assertRegex(calls[0][0][-1],r"^/data/local/tmp/atlas593-a06-[0-9]+[.]xml$")
                    if state=="IDLE":self.assertEqual(len(calls),2)

if __name__=="__main__":unittest.main(verbosity=2)
