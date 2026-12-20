"""Host checks: actual P10 code, actual MediaSession parser, and an offline fake Android."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
if len(sys.argv)<2:raise ValueError("provide directory with exact existing media proof")
exact=Path(sys.argv.pop(1))
proof=runpy.run_path(str(exact/"tv-ci-media-proof.py"))
authentic_vod=runpy.run_path(str(exact/"tv-ci-vod.py"))
s=runpy.run_path(str(HERE/"tv-ci-external-player.py"))
build=runpy.run_path(str(HERE/"build.py"))

JAVA=r'''
package org.fingmi593.p10atlas;
class Check {
    static int passed;
    static void ok(boolean b){if(!b)throw new AssertionError(passed);passed++;}
    static boolean accepted(String caller,String url,String type,boolean result,String title,String[] h) {
        return Contract.admit(caller,"android.intent.action.VIEW",url,type,result,title,h);
    }
    public static void main(String[] args) {
        String tv=Contract.TV, uri="http://127.0.0.1:37113/atlas-ep01.mp4", type="video/*", label=Contract.TITLE;
        String[] none={};
        ok(accepted(tv,uri,type,true,label,none));
        ok(!accepted(null,uri,type,true,label,none));
        ok(!accepted("android",uri,type,true,label,none));
        ok(!accepted(tv,uri,"video/mp4",true,label,none));
        ok(!accepted(tv,uri,type,true,"Other",none));
        ok(!accepted(tv,uri,type,false,label,none));
        ok(!accepted(tv,uri,type,true,label,null));
        ok(!accepted(tv,uri,type,true,label,new String[]{"fixture header disallowed"}));
        ok(!accepted(tv,uri+"?x",type,true,label,none));
        ok(!accepted(tv,uri+"#fragment",type,true,label,none));
        ok(!accepted(tv,uri.replace("37113","99999"),type,true,label,none));
        ok(!accepted(tv,uri.replace("127.0.0.1","localhost"),type,true,label,none));
        ok(Contract.position(Contract.Choice.KEEP)==null);
        ok(Contract.position(Contract.Choice.ZERO) instanceof Integer z&&z==0);
        ok(Contract.position(Contract.Choice.MARK) instanceof Long p&&p==6200);
        System.out.println("P10 exact helper result types and intent admissions "+passed+"/15");
    }
}
'''
def test_projection():
    with TemporaryDirectory(prefix="p10-contract-") as tmp:
        p=Path(tmp); source=p/"Check.java";source.write_text(JAVA)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(p),
            str(HERE/"Contract.java"),str(source)],check=True,timeout=12)
        subprocess.run(["java","-cp",str(p),"org.fingmi593.p10atlas.Check"],check=True,timeout=12)

def sample(position,stamp):
    return proof["Read"]("TITLE_MATCH","PLAYING",position,1.0,stamp,(42,10071,0),True,False,"Atlas")

def window_state(component,*,token="a3",tag="Open with",uid=None,record="aa",task=42,
                 window_display=0,top_display=0,focus=None,activity_suffix="",anr=""):
    pkg=component.split("/")[0]
    if uid is None:uid=1000 if pkg=="android" else 10112
    window=f"Window{{{token} u0 {tag}}}"
    block=(f"  Window #0 {window}:\n"
           f"    mDisplayId={window_display} rootTaskId=12 mSession=Session{{fixture}} mClient=fixture\n"
           f"    mOwnerUid={uid} showForAllUsers=false package={pkg} appop=NONE\n"
           f"    mActivityRecord=ActivityRecord{{{record} u0 {component} t{task}{activity_suffix}}}\n")
    return (f"WINDOW MANAGER LAST ANR (dumpsys window lastanr)\n{anr}\n"
            "WINDOW MANAGER POLICY STATE (dumpsys window policy)\n"
            "WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n"
            f"  mCurrentFocus={window if focus is None else focus}\n"
            "WINDOW MANAGER TOKENS (dumpsys window tokens)\n"
            "WINDOW MANAGER WINDOWS (dumpsys window windows)\n"+block+
            f"\n  mTopFocusedDisplayId={top_display}\n"
            "WINDOW MANAGER TRACE (dumpsys window trace)\n")

class Fake:
    pid="42"
    def __init__(self,issue=""):
        self.state="FULL";self.focus="";self.trace=[];self.tick=90.0;self.pos=15000;self.u=1000
        self.pk=False;self.ran=False;self.issue=issue;self.result=None;self.xml={}
        self.sha="b"*64;self.product="a"*64;self.route=False;self.film_started=False
    def monotonic(self):self.tick+=.008;return self.tick
    def component(self):
        return {"FULL":"a1 "+s["TV"]+"/.ui.activity.VideoActivity",
                "DETAIL":"a1 "+s["TV"]+"/.ui.activity.VideoActivity",
                "START":"a1 "+s["TV"]+"/.ui.activity.VideoActivity",
                "HOME":"a5 "+s["TV"]+"/.ui.activity.HomeActivity",
                "STRIP":"a1 "+s["TV"]+"/.ui.activity.VideoActivity",
                "ENGINE":"a2 "+s["TV"]+"/.ui.activity.VideoActivity",
                "CHOOSER":"a3 "+s["CHOOSER"],
                "HELPER":"a4 "+s["HELPER"]+"/.PlayerActivity",
                "WRONG":"a7 android/com.android.internal.app.ResolverActivity"}[self.state]
    def action(self,key):
        self.trace.append((self.state,self.focus,key))
        if (self.state,key)==("FULL","MENU"):self.state="STRIP";self.focus="next";return
        if (self.state,key)==("STRIP","MENU"):self.state="FULL";self.focus="";return
        if (self.state,key)==("FULL","BACK"):self.state="DETAIL";return
        if (self.state,key)==("DETAIL","BACK"):self.state="HOME";return
        if (self.state,key)==("CHOOSER","BACK"):self.state="FULL";self.result="CANCEL";return
        rows={"STRIP":("next","prev","player"),"ENGINE":("exo","mpv","other"),
              "CHOOSER":(s["TARGET"],s["DECOY"]),"HELPER":("P10 Keep position","P10 Return zero","P10 Return marker")}
        if self.state not in rows:raise AssertionError((self.state,key))
        if key in ("DPAD_LEFT","DPAD_RIGHT","DPAD_UP","DPAD_DOWN"):
            row=rows[self.state]
            if not self.focus:self.focus=row[0];return
            if self.state=="CHOOSER" and self.focus=="title":
                assert key=="DPAD_DOWN"
                if self.issue not in ("CHOOSER_TITLE_STUCK","CHOOSER_TITLE_MOVES_WINDOW"):
                    self.focus=s["TARGET"]
                if self.issue=="CHOOSER_TITLE_GRID_CHANGED":self.moved_grid=True
                if self.issue=="CHOOSER_TITLE_MOVES_WINDOW":self.moved_window=True
                return
            delta=1 if key in ("DPAD_RIGHT","DPAD_DOWN") else -1
            self.focus=row[row.index(self.focus)+delta]
        elif key=="DPAD_CENTER":
            if self.state=="STRIP" and self.focus=="player":self.state="ENGINE";self.focus="exo"
            elif self.state=="ENGINE" and self.focus=="other":
                self.state="WRONG" if self.issue=="FOREIGN_CHOOSER" else "CHOOSER"
                self.focus="" if self.issue=="NO_CHOOSER_FOCUS" else (
                    "title" if self.issue.startswith("CHOOSER_TITLE_") else s["DECOY"])
                if self.issue=="CHOOSER_TITLE_TRANSIENT":self.titles_read=0
            elif self.state=="CHOOSER" and self.focus==s["TARGET"]:
                self.state="HELPER";self.focus="P10 Keep position";self.ran=True
            elif self.state=="HELPER":
                self.result=self.focus
                if self.focus=="P10 Return zero" or self.issue=="NO_TIME_FAKES_ZERO":self.pos=0
                if self.focus=="P10 Return marker":self.pos=6200
                self.state="FULL";self.focus=""
            else:raise AssertionError("unapproved center")
        else:raise AssertionError(key)
    def tree(self):
        h=ET.Element("hierarchy")
        def add(parent,pkg,key,label,b,focus=False,action=True):
            return ET.SubElement(parent,"node",{"package":pkg,"resource-id":pkg+":id/"+key,"text":label,
                "bounds":b,"enabled":"true","focusable":str(action).lower(),"clickable":str(action).lower(),
                "focused":str(focus).lower()})
        rect=lambda x,y:f"[{x},{y}][{x+80},{y+40}]"
        pkg=s["TV"];state=self.state
        if state=="STRIP":
            p=add(h,pkg,"control","","[0,400][640,600]",action=False)
            q=add(p,pkg,"action","","[0,410][640,590]",action=False)
            for i,k in enumerate(("next","prev","player")):add(q,pkg,k,k,rect(20+100*i,420),self.focus==k)
        elif state=="ENGINE":
            add(h,pkg,"title","Engine",rect(20,100),action=False)
            for i,k in enumerate(("exo","mpv","other")):
                add(h,pkg,k,(k.upper() if i<2 else "Other"),rect(20+100*i,180),self.focus==k)
        elif state=="CHOOSER":
            root=add(h,"android","decor","","[0,0][640,480]",action=False)
            if self.issue=="CHOOSER_BAD_HIERARCHY":return "<hierarchy>"
            if self.issue=="CHOOSER_TITLE_TRANSIENT":
                count=getattr(self,"titles_read",0)
                if count==1 and self.focus=="title":self.focus=s["DECOY"]
                self.titles_read=count+1
            if self.issue.startswith("CHOOSER_TITLE_"):
                header=add(root,"android","chooser_header","","[0,105][640,170]",action=False)
                header.set("class","android.widget.RelativeLayout")
                title=add(header,"android","title","Open with","[82,115][210,160]",self.focus=="title",action=False)
                title.set("class","android.widget.TextView")
                title.set("focusable","true")
                if self.issue=="CHOOSER_TITLE_WRONG_PARENT":header.set("resource-id","android:id/unrelated")
                if self.issue=="CHOOSER_TITLE_CLICKABLE":title.set("clickable","true")
                if self.issue=="CHOOSER_TITLE_TOO_LOW":header.set("bounds","[0,105][640,205]")
                if self.issue=="CHOOSER_TITLE_DUPLICATE":
                    add(root,"android","title","Other","[350,115][500,170]",action=False)
            for i,k in enumerate((s["TARGET"],s["DECOY"])):
                if self.issue=="DUPLICATE" and i==1:k=s["TARGET"]
                if self.issue=="CHOOSER_LABELS_OTHER" and i==1:k="Other visible target"
                if self.issue=="CHOOSER_COLLAPSED":
                    if i==0:add(root,"android","text1",s["CHOOSER_APP"],rect(20,180),action=False)
                    continue
                x=20+100*i+(5 if getattr(self,"moved_grid",False) and i==0 else 0)
                row=add(root,"android","target","",rect(x,180),self.focus==k)
                row.set("class","android.widget.LinearLayout")
                if i==0 and self.issue=="CHOOSER_WRONG_CELL":row.set("class","android.widget.FrameLayout")
                if i==0 and self.issue=="CHOOSER_DISABLED_CELL":row.set("clickable","false")
                if self.issue=="CHOOSER_SHAPE_OTHER":
                    add(row,"android","title",k,rect(20+100*i,180),action=False)
                    continue
                primary=add(row,"android","text1","Another app" if self.issue=="CHOOSER_WRONG_APP_LABEL" else
                            s["CHOOSER_APP"],rect(x,180),action=False)
                label=add(row,"android","text2",k,rect(x,180),action=False)
                if i==0 and self.issue=="CHOOSER_CLIPPED_ROLE":label.set("bounds",rect(x,190))
                for child in (primary,label):child.set("class","android.widget.TextView")
            if self.issue=="CHOOSER_FOREIGN_FOCUS":
                add(root,"fixture.other","foreign","Other",rect(20,280),True)
            elif self.issue=="CHOOSER_NEW_ROOT":
                add(h,"android","unexpected-root","",rect(20,280),False)
            elif self.issue=="CHOOSER_WRONG_FOCUS":
                add(root,"android","another-control","Other",rect(20,280),True)
        elif state=="HELPER":
            add(h,s["HELPER"],"state","P10 Waiting for fixture" if self.issue=="NO_PLAYBACK" else "P10 Fixture playing",rect(20,100),action=False)
            for i,k in enumerate(("P10 Keep position","P10 Return zero","P10 Return marker")):
                add(h,s["HELPER"],"button",k,rect(20,180+50*i),k==self.focus)
        return ET.tostring(h,encoding="unicode")
    def shell(self,*a,**opts):
        if a==("dumpsys","window","-a"):
            token,cl=self.component().split(" ")
            tag="Open with" if self.state=="CHOOSER" else cl
            if self.state=="CHOOSER":
                self.chooser_reads=getattr(self,"chooser_reads",0)+1
                if self.issue=="CHOOSER_TITLE_MOVES_WINDOW" and getattr(self,"moved_window",False):
                    # An unexpected live owner is observed once; fail now,
                    # not after allowing the old chooser to reappear.
                    self.moved_window=False
                    self.move_observed=True
                    return window_state(s["TV"]+"/.ui.activity.VideoActivity",token="b2",tag="Another focused activity")
                if self.issue=="CHOOSER_STALE_ANR":
                    prior=(f"  Window #0 Window{{a3 u0 Open with}}:\n"
                           "    mOwnerUid=1000 showForAllUsers=false package=android appop=NONE\n"
                           f"    mActivityRecord=ActivityRecord{{aa u0 {s['CHOOSER']} t42}}\n"
                           "Last ANR continued\nWINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n"
                           "  mCurrentFocus=Window{a3 u0 Open with}\n")
                    return window_state(s["TV"]+"/.ui.activity.VideoActivity",token="a1",focus="null",anr=prior)
                if self.issue=="CHOOSER_RECORD_CHANGED":
                    return window_state(cl,token=token,tag=tag,record="ab" if self.chooser_reads%2==0 else "aa")
            return window_state(cl,token=token,tag=tag,uid=10112 if self.issue=="CHOOSER_WINDOW_WRONG_UID" else None)
        if a==("dumpsys","window"):
            tok,component=self.component().split(" ")
            return f"  mCurrentFocus=Window{{{tok} u0 {component}}}\n"
        if a[0]=="uiautomator":
            if self.issue=="PLAYING_DUMP_IDLE" and self.state in ("STRIP","FULL"):
                return SimpleNamespace(returncode=0,stdout="ERROR: could not get idle state.\n")
            self.xml[a[-1]]=self.tree()
            return SimpleNamespace(returncode=0,stdout="UI hierchary dumped to: "+a[-1]+"\n")
        if a==("cat","/proc/uptime"):return f"{(self.u+20)/1000:.2f} 123.00\n"
        if a[0]=="cat":return self.xml.get(a[1],"")
        if a[0]=="rm":self.xml.pop(a[-1],None);return ""
        if a[0]=="input":self.action(a[-1].removeprefix("KEYCODE_"));return ""
        if a[0]=="getprop":return {"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.product.cpu.abi":"x86_64"}[a[1]]
        if a[0]=="pm":return "package:/data/app/~fixture/"+a[2]+"-sample/base.apk\n" if a[2]==s["TV"] or self.pk else ""
        if a[0]=="sha256sum":return (self.product if s["TV"] in a[1] else self.sha)+"  "+a[1]
        if a[0]=="pidof":return "42" if a[1]==s["TV"] else "71" if self.ran else ""
        if a==("dumpsys","media_session"):
            self.u+=600
            if self.state=="HOME":return "MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:\n"
            p=self.pos;self.pos+=0 if self.issue=="NATURAL_FROZEN" else 560
            return ("MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:\n"
                    f"    Atlas {s['TV']}/Atlas (userId=0)\n      ownerPid=42, ownerUid=10071, userId=0\n"
                    f"      package={s['TV']}\n      active=true\n"
                    "      metadata: size=2, description=Atlas Series 593, Atlas Episode One\n"
                    f"      state=PlaybackState {{state=3, position={p}, speed=1.0, updated={self.u}}}\n")
        raise AssertionError(a)
    def adb(self,*a,**opts):
        if a[0]=="reverse":return "port" if self.route else ""
        if a[0]=="install":self.pk=True;return "Success"
        if a[0]=="uninstall":self.pk=False;return "Success"
        raise AssertionError(a)
    def controls(self,mode,**_opts):
        if mode!="P10_OPEN_ENGINE":return self.state=="FULL"
        if self.issue=="ACTIVE_PICKER_REFUSED":return False
        if self.state=="FULL":self.action("MENU")
        if self.state!="STRIP":return False
        while self.focus!="player":self.action("DPAD_RIGHT")
        self.action("DPAD_CENTER")
        return True
    def wait(self,predicate,label,seconds):
        for _ in range(55):
            got=predicate();self.tick+=.20
            if got:return got
        raise s["Rejected"](label)
    def prepare(self,*_,before_catalog=None):
        self.state="START"
        if before_catalog:before_catalog()
        if self.issue in ("NATURAL_OK","NATURAL_NO_NEW","NATURAL_FROZEN"):
            self.film_started=True
        return self
    def detail(self,*_):
        def key(name):
            if name=="DPAD_CENTER":
                self.trace.append((self.state,"exact-episode",name))
                if not self.film_started:self.film_started=True
                else:self.state="FULL"
            elif name=="BACK":self.action("BACK")
            else:raise AssertionError(name)
        return lambda: object() if self.state in ("DETAIL","START") else None,key
    @contextmanager
    def catalog(self,*_):
        self.route=True
        try:
            def untouched(_):
                if self.film_started:raise ValueError("VOD_MEDIA_ALREADY_REQUESTED")
                return 10
            yield "http://127.0.0.1:37113",SimpleNamespace(untouched_media_gate=untouched,
                    full_file_after=lambda *_:self.film_started and self.issue!="NATURAL_NO_NEW")
        finally:self.route=False
    def execute(self,emit,progress=None,*,optical=False,recover=False,returns_only=False):
        with TemporaryDirectory(prefix="p10-fake-adb-") as tmp:
            apk=Path(tmp)/"companion.apk";apk.write_bytes(b"this synthetic mock is not an apk")
            self.sha=hashlib.sha256(apk.read_bytes()).hexdigest()
            scope=s["Scope"](self.product,self.sha,"arm64-v8a",30,True,True,True,"P10_EXTERNAL")
            tv={"shell":self.shell,"wait":self.wait,"adb":self.adb}
            vod={"EPISODES":("Atlas Episode One",),"SHOW":"Atlas Series 593","catalog_server":self.catalog,
                 "show_catalog":self.prepare,"direct_detail":self.detail,"prime_detail":lambda *_:None,
                 "choose_dpad":lambda *_:None,
                 "observed_episode":authentic_vod["observed_episode"]}
            with patch.object(s["socket"],"if_nameindex",lambda:[(1,"lo")]),patch.object(s["time"],"monotonic",self.monotonic):
                s["run"](tv,vod,proof,self.controls,scope,apk,emit,deadline=self.tick+230.,progress=progress,fast_picker=True,optical_progress=optical,recover_missing_focus=recover,returns_only=returns_only)

class CancelClockFake(Fake):
    """Exact same Fake transport with a delayed normal chooser and a paused player."""
    def __init__(self,variant):
        super().__init__()
        self.variant=variant
        self.paused_wire=None
        self.return_wire=None

    def action(self,key):
        enter=(self.state,self.focus,key)==("ENGINE","other","DPAD_CENTER") and self.result is None
        leave=(self.state,key)==("CHOOSER","BACK")
        super().action(key)
        if enter:
            # It took >12 seconds to enter a native chooser via the normal
            # TV UI. Advance actual position on the same guest elapsed clock.
            self.tick+=14.5
            self.pos+=14500
            self.u+=14500
        if leave and self.variant=="seeked":
            self.pos+=6200

    def shell(self,*a,**opts):
        if a!=("dumpsys","media_session"):return super().shell(*a,**opts)
        if self.state=="CHOOSER" and self.result is None and self.variant!="running":
            if self.paused_wire is None:
                self.paused_wire=super().shell(*a,**opts).replace("state=3,","state=2,").replace("speed=1.0","speed=0.0")
                self.pos-=560
                if self.variant=="wrong_anchor":self.paused_wire=self.paused_wire.replace("ownerPid=42","ownerPid=53")
            return self.paused_wire
        if self.state=="FULL" and self.result=="CANCEL":
            if self.variant=="paused":return self.paused_wire
            if self.variant=="stale":
                return self.paused_wire.replace("state=2,","state=3,").replace("speed=0.0","speed=1.0")
            if self.variant=="one_publication":
                if self.return_wire is None:self.return_wire=super().shell(*a,**opts)
                self.u+=600
                return self.return_wire
            if self.variant=="replaced":return super().shell(*a,**opts).replace("/Atlas (","/Different record (")
        return super().shell(*a,**opts)


class OpticalFake(Fake):
    """One actual media-state publication after returning, then a packed video-clock witness."""
    def __init__(self,issue=""):
        super().__init__(issue)
        self.single=None
        self.watch=False
        self.frozen_start=None
        self.clock_reads=0

    def action(self,key):
        replace_state=(self.state,key) in (("CHOOSER","BACK"),("HELPER","DPAD_CENTER"))
        super().action(key)
        if replace_state and self.state=="FULL":
            self.watch=True;self.single=None

    def shell(self,*args,**opts):
        if args==("dumpsys","media_session") and self.watch and self.state=="FULL":
            if self.single is None:
                self.frozen_start=self.pos
                self.single=super().shell(*args,**opts)
                self.frozen_tick=self.u
            return self.single
        return super().shell(*args,**opts)

    def controls(self,mode,**opts):
        if mode=="P10_OPEN_ENGINE":
            self.watch=False
        if mode!="P10_CLOCK":return super().controls(mode,**opts)
        assert self.watch and self.single and self.state=="FULL" and opts["timeout"]==7
        self.clock_reads+=1
        if self.issue=="CLOCK_UNAVAILABLE":return None
        if self.issue=="CLOCK_CHANGED_WINDOW":self.state="WRONG"
        frames=[]
        for elapsed in range(250,1770,250):
            row=self.frozen_tick+elapsed
            pos_ms=self.frozen_start if self.issue=="CLOCK_FROZEN" else self.frozen_start+elapsed
            frames.append((row,row+14,pos_ms//250))
        self.pos=self.frozen_start+1900
        self.u+=1900
        self.tick+=1.9
        return tuple(frames)


class KeepClockFake(Fake):
    def __init__(self,reset=False):
        super().__init__("NO_TIME_FAKES_ZERO" if reset else "")
        self.paused_wire=None

    def action(self,key):
        confirm_keep_path=(self.state,self.focus,key)==("ENGINE","other","DPAD_CENTER") and self.result=="CANCEL"
        super().action(key)
        if confirm_keep_path:
            self.tick+=14.5
            self.pos+=14500
            self.u+=14500

    def shell(self,*a,**opts):
        if a==("dumpsys","media_session") and self.state=="HELPER" and self.result=="CANCEL":
            if self.paused_wire is None:
                self.paused_wire=super().shell(*a,**opts).replace("state=3,","state=2,").replace("speed=1.0","speed=0.0")
                self.pos-=560
            return self.paused_wire
        return super().shell(*a,**opts)


class LandscapeFake(Fake):
    """API30 chooser_grid + chooser_list_per_profile + start-aligned chooser_row.
    Eight measured landscape columns; only two non-SEND targets are visible.
    The normal fixed centered title has no horizontal beam to either cell."""
    def __init__(self,shape="normal"):
        self.shape=shape
        super().__init__({"stuck":"CHOOSER_TITLE_STUCK","post_move":"CHOOSER_TITLE_GRID_CHANGED",
                          "post_owner":"CHOOSER_TITLE_MOVES_WINDOW"}.get(shape,"CHOOSER_TITLE_INITIAL"))

    def action(self,key):
        start=self.state=="CHOOSER" and self.focus=="title" and key=="DPAD_DOWN"
        super().action(key)
        if start and self.focus==s["TARGET"]:
            # In the source-derived fixture the right cell is nearer to
            # the centered title. Neither cell is in its horizontal beam.
            self.focus=s["DECOY"]

    def tree(self):
        if self.state!="CHOOSER":return super().tree()
        h=ET.Element("hierarchy",rotation="0")
        def n(parent,ident,typ,rect,*,label="",focus=False,can=False,click=False,pkg="android"):
            return ET.SubElement(parent,"node",{
                "package":pkg,"resource-id":("android:id/"+ident if ident else ""),
                "class":"android.widget."+typ,"bounds":rect,"text":label,"enabled":"true",
                "focused":str(focus).lower(),"focusable":str(can).lower(),"clickable":str(click).lower()})
        variant=self.shape
        root=n(h,"decor","FrameLayout","[0,0][1280,720]")
        drawer=n(root,"contentPanel","FrameLayout","[320,0][960,720]")
        header=n(drawer,"chooser_header","RelativeLayout",
                 "[320,500][960,590]" if variant=="header_order" else "[320,500][960,570]")
        n(header,"title","TextView","[575,487][705,553]" if variant=="header_box" else
                "[575,524][705,553]",label="Open with",focus=self.focus=="title" and variant!="no_focus",can=True)
        host=n(drawer,"profile_tabhost","TabHost","[320,570][960,720]")
        grid=n(host,"wrong_list" if variant in ("no_grid","extra_wrong_grid") else "resolver_list","RecyclerView",
               "[320,570][960,720]",pkg="other" if variant=="wrong_grid" else "android")
        row_bounds="[320,570][960,666]" if variant=="post_move" and getattr(self,"moved_grid",False) else "[320,570][960,674]"
        row=n(grid,"","LinearLayout",row_bounds)
        for i,label in enumerate((s["TARGET"],s["DECOY"])):
            x=(320+80*i) if variant!="cells_overlap" else (320+60*i)
            dst=n(row if i==0 or variant!="split_row" else grid,"","LinearLayout",
                  f"[{x},570][{x+80},{721 if i==0 and variant=='cell_box' else 665}]",
                  focus=self.focus==label,can=True,click=True)
            n(dst,"text1","TextView",f"[{x+3},610][{x+77},629]" if i!=0 or variant!="primary_box"
              else "[310,610][397,629]",label=s["CHOOSER_APP"])
            n(dst,"text2","TextView",f"[{x+5},632][{x+75},654]" if i!=0 or variant!="secondary_box"
              else "[325,632][395,667]",label=label)
        if variant.startswith("extra") or variant=="post_extra" and self.focus!="title":
            n(row,"more","Button","[490,570][555,665]",can=True,click=True,
              pkg="fixture.foreign" if variant=="extra_foreign" else "android")
        return ET.tostring(h,encoding="unicode")


class OpticalSystemExtras(OpticalFake,LandscapeFake):
    def __init__(self,shape="extra",miss=False):
        LandscapeFake.__init__(self,shape)
        self.single=None;self.watch=False;self.frozen_start=None;self.clock_reads=0
        self.miss=miss

    def action(self,key):
        header=(self.state,key,self.focus)==("CHOOSER","DPAD_DOWN","title")
        super().action(key)
        if header and self.miss:self.focus="more"

    def tree(self):
        raw=super().tree()
        if self.state=="CHOOSER" and self.focus=="more":
            r=ET.fromstring(raw)
            for node in r.iter("node"):
                if node.get("resource-id")=="android:id/more":node.set("focused","true")
            return ET.tostring(r,encoding="unicode")
        return raw


class MissingChooserFocus(OpticalFake,LandscapeFake):
    """Keep first normal cancellation unchanged; only the next chooser has no focused cell."""
    def __init__(self,case="normal",*,all_choices=False):
        LandscapeFake.__init__(self,"extra" if case=="competes" else "normal")
        self.all_choices=all_choices
        self.missing=case;self.single=None;self.watch=False;self.frozen_start=None;self.clock_reads=0
        self.tab_count=0

    def action(self,key):
        entering=(self.state,self.focus,key)==("ENGINE","other","DPAD_CENTER") and (self.all_choices or self.result is not None)
        if key=="TAB":
            assert self.state=="CHOOSER" and self.focus=="not-visible"
            self.trace.append((self.state,self.focus,key));self.tab_count+=1
            if self.missing=="stuck":return
            if self.missing=="header":self.focus="title";return
            if self.missing=="changed":self.state="FULL";return
            self.focus=s["DECOY"]
            return
        super().action(key)
        if entering:self.focus="not-visible"

    def tree(self):
        original=super().tree()
        if self.state!="CHOOSER" or self.focus!="not-visible" or self.missing not in ("foreign","many","unknown"):return original
        root=ET.fromstring(original);host=next(root.iter("node"))
        node=ET.SubElement(host,"node",{"package":"fixture.foreign" if self.missing=="foreign" else "android",
                          "resource-id":"android:id/unknown_test_row","class":"android.widget.TextView","text":"",
                          "bounds":"[520,0][700,50]","enabled":"true","focused":"true","focusable":"true","clickable":"false"})
        if self.missing=="many":
            for v in root.iter("node"):
                if v.get("resource-id")=="android:id/title":v.set("focused","true")
        return ET.tostring(root,encoding="unicode")


class GridChooserFocus(MissingChooserFocus):
    """Exact platform RecyclerView's accessibility class/role, not arbitrary focus."""
    def __init__(self,variant="normal"):
        super().__init__(variant if variant in ("stuck","header","changed") else "normal",all_choices=True)
        self.variant=variant

    def tree(self):
        raw=super().tree()
        if self.state!="CHOOSER":return raw
        root=ET.fromstring(raw)
        active=next(n for n in root.iter("node") if n.get("resource-id")=="android:id/resolver_list")
        active.set("class","com.android.internal.widget.RecyclerView")
        if self.focus=="not-visible":
            active.set("focused","true")
            active.set("focusable","true")
            if self.variant=="unknown_class":active.set("class","android.widget.TextView")
            if self.variant=="actionable":active.set("clickable","true")
            if self.variant=="unknown_id":active.set("resource-id","android:id/other_list")
        if self.variant=="other_action" or (self.variant=="post_action" and self.tab_count):
            host=next(root.iter("node"))
            ET.SubElement(host,"node",{"package":"android","resource-id":"android:id/synthetic_extra",
                "class":"android.widget.Button","bounds":"[330,430][510,480]","text":"",
                "enabled":"true","focused":"false","focusable":"true","clickable":"true"})
        return ET.tostring(root,encoding="unicode")


class P10(unittest.TestCase):
    def test_contract(self):test_projection()
    def test_naturally_playing_real_owner_not_sent_extra_episode_key(self):
        f=Fake("NATURAL_OK");marks=[];f.execute(marks.append)
        self.assertEqual(marks,[{"case":"P10_EXTERNAL","diagnostic":"P10_OWNED_CHOOSER_RETURN_VERIFIED","phases":list(s["PHASES"])}])
        self.assertEqual([a for a in f.trace if a[1]=="exact-episode"],[ ("START","exact-episode","DPAD_CENTER") ])
        for issue,code in (("NATURAL_NO_NEW","P10_NATURAL_FIRST_MEDIA_UNWITNESSED"),
                           ("NATURAL_FROZEN","P10_NATURAL_FIRST_CLOCK_UNWITNESSED")):
            f=Fake(issue);marks=[]
            with self.assertRaisesRegex(s["Rejected"],code):f.execute(marks.append)
            self.assertFalse(marks);self.assertFalse(f.pk);self.assertFalse(f.route)
            self.assertFalse(any(t[1]=="exact-episode" for t in f.trace))
    def test_explicit_active_only_path_never_falls_back_to_busy_dump(self):
        old=Fake("PLAYING_DUMP_IDLE");old.state="FULL"
        remote=s["Remote"]({"shell":old.shell},10**12)
        with self.assertRaisesRegex(s["Rejected"],"^P10_STRIP_DUMP_IDLE_UNWITNESSED$"):
            remote.choose(remote.read_win(),"CANCEL",lambda:True,playback_guard=lambda:True)
        self.assertEqual(old.trace,[])
        new=Fake("PLAYING_DUMP_IDLE");new.state="FULL"
        remote=s["Remote"]({"shell":new.shell},10**12)
        remote.choose(remote.read_win(),"CANCEL",lambda:False,playback_guard=lambda:True,
                      open_engine=lambda:new.controls("P10_OPEN_ENGINE"))
        self.assertEqual(new.result,"CANCEL")
        self.assertEqual(sum(a[2]=="MENU" for a in new.trace),1)
        for mode in ("FALSE","MOVED"):
            f=Fake("PLAYING_DUMP_IDLE");f.state="FULL"
            remote=s["Remote"]({"shell":f.shell},10**12)
            def fail():
                if mode=="MOVED":f.state="WRONG";return True
                return False
            with self.assertRaisesRegex(s["Rejected"],"^P10_ACTIVE_(?:ENGINE_UNWITNESSED|PICKER_OWNER)$"):
                remote.choose(remote.read_win(),"CANCEL",lambda:True,playback_guard=lambda:True,open_engine=fail)
            self.assertEqual(f.trace,[])
        d=Fake("PLAYING_DUMP_IDLE");read=[];d.execute(read.append)
        self.assertEqual(read[0]["phases"],list(s["PHASES"]))

    def test_readonly_system_owner_ignores_title_alias_and_refuses_other_block_or_uid(self):
        frame=window_state
        good=frame(s["CHOOSER"])
        self.assertEqual(s["chooser_owner"](good)[0],("a3",s["CHOOSER"],"aa","42"))
        self.assertEqual(s["chooser_owner"](frame(s["CHOOSER"],tag="使用下列應用程式開啟"))[0],
                         ("a3",s["CHOOSER"],"aa","42"))
        self.assertEqual(s["chooser_owner"](good.replace("WINDOW MANAGER TOKENS",
            "  mCurrentFocus=Window{a4 u0 Other}\nWINDOW MANAGER TOKENS")),(None,s["CH_FOCUS_UNSEEN"]))
        for bad in (frame(s["CHOOSER"],uid=10111),good.replace("package=android","package=fixture.fake"),
                    good.replace("Window #0 Window{a3","Window #0 Window{a4"),
                    frame(s["CHOOSER"],tag="Open with EXITING"),
                    good.replace("  mTopFocusedDisplayId=", "  Window #1 Window{a3 u0 Open with}:\n  mTopFocusedDisplayId="),
                    good.replace("mActivityRecord=","otherRecord="),frame(s["CHOOSER"],activity_suffix=" f} isExiting"),
                    frame(s["CHOOSER"],top_display=1),frame(s["CHOOSER"],window_display=1)):
            with self.subTest(negative=bad[-170:]):
                self.assertIsNone(s["chooser_owner"](bad)[0])
        for phase,wanted in ((s["TV"]+"/.ui.activity.VideoActivity",s["CH_NO_TRANSITION"]),
                   (s["HELPER"]+"/.PlayerActivity",s["CH_COMPANION_DIRECT"]),
                   ("android/com.android.internal.app.ResolverActivity",s["CH_RESOLVER"])):
            self.assertEqual(s["chooser_owner"](frame(phase)),(None,wanted))

    def test_known_targets_but_wrong_system_owner_or_labels_never_send_chooser_key(self):
        for issue,reason in (("CHOOSER_WINDOW_WRONG_UID",s["CH_OWNER_UNSEEN"]),
                             ("CHOOSER_LABELS_OTHER",s["CH_TARGET_LABELS"]),
                             ("CHOOSER_SHAPE_OTHER",s["CH_ROLE"])):
            f=Fake(issue);f.state="FULL"
            remote=s["Remote"]({"shell":f.shell},10**12)
            with self.subTest(issue=issue),self.assertRaisesRegex(s["Rejected"],"^"+reason+"$"):
                remote.choose(remote.read_win(),"CANCEL",lambda:False,playback_guard=lambda:True,
                              open_engine=lambda:f.controls("P10_OPEN_ENGINE"))
            self.assertFalse(any(a[0]=="CHOOSER" for a in f.trace))

    def test_aosp11_chooser_rows_and_live_owner_whole_flow(self):
        manifest=ET.parse(HERE/"AndroidManifest.xml").getroot()
        ns="{http://schemas.android.com/apk/res/android}"
        app=manifest.find("application")
        self.assertEqual(app.get(ns+"label"),s["CHOOSER_APP"])
        self.assertEqual({x.get(ns+"label") for x in app.findall("activity")},{s["TARGET"],s["DECOY"]})
        d=Fake();final=[];d.execute(final.append)
        self.assertEqual(final[0]["phases"],list(s["PHASES"]))
        self.assertEqual([k for state,_focus,k in d.trace if state=="CHOOSER" and
                          k in ("BACK","DPAD_CENTER")],["BACK","DPAD_CENTER","DPAD_CENTER","DPAD_CENTER"])
        self.assertFalse(d.pk or d.xml or d.route)
        for issue,reason in (("CHOOSER_STALE_ANR",s["CH_FOCUS_UNSEEN"]),
                             ("CHOOSER_RECORD_CHANGED",s["CH_WINDOW_CHANGED"]),
                             ("CHOOSER_WRONG_APP_LABEL",s["CH_ROLE"]),
                             ("CHOOSER_FOREIGN_FOCUS",s["CH_INPUT_FOCUS"]),
                             ("CHOOSER_NEW_ROOT",s["CH_DECOR"]),
                             ("CHOOSER_WRONG_FOCUS",s["CH_INPUT_FOCUS"]),
                             ("CHOOSER_COLLAPSED",s["CH_TARGET_LABELS"])):
            d=Fake(issue);marks=[];final=[]
            with self.subTest(issue=issue),self.assertRaisesRegex(s["Rejected"],"^"+reason+"$"):
                d.execute(final.append,marks.append)
            self.assertEqual(marks,list(s["PHASES"][:2]))
            self.assertFalse(final or d.pk or d.xml or d.route)
            self.assertEqual([e for e in d.trace if e[0] in ("CHOOSER","HELPER")],[])
            self.assertEqual(sum(e==("ENGINE","other","DPAD_CENTER") for e in d.trace),1)

    def test_api30_exact_title_focus_then_only_verified_dpad_handoff(self):
        f=Fake("CHOOSER_TITLE_INITIAL");final=[];f.execute(final.append)
        self.assertEqual(final[0]["phases"],list(s["PHASES"]))
        from_title=[key for part,focus,key in f.trace if part=="CHOOSER" and focus=="title"]
        self.assertEqual(from_title,["BACK","DPAD_DOWN","DPAD_DOWN","DPAD_DOWN"])
        self.assertEqual([focus for part,focus,key in f.trace if part=="CHOOSER" and key=="DPAD_CENTER"],
                         [s["TARGET"]]*3)
        self.assertFalse(f.pk or f.route or f.xml)
        t=Fake("CHOOSER_TITLE_TRANSIENT");done=[];t.execute(done.append)
        self.assertEqual(done[0]["phases"],list(s["PHASES"]))
        self.assertFalse(any(part=="CHOOSER" and focus=="title" for part,focus,_key in t.trace))

    def test_each_chooser_boundary_is_finite_and_never_activates_an_ambiguous_target(self):
        cases=(
            ("BAD_HIERARCHY","CH_XML",None,0),("NEW_ROOT","CH_DECOR",None,0),
            ("WRONG_APP_LABEL","CH_ROLE",None,0),("WRONG_CELL","CH_CELL",None,0),
            ("DISABLED_CELL","CH_ACTION",None,0),("CLIPPED_ROLE","CH_SECONDARY_BOX",None,0),
            ("FOREIGN_FOCUS","CH_INPUT_FOCUS",None,0),("WRONG_FOCUS","CH_INPUT_FOCUS",None,0),
            ("TITLE_WRONG_PARENT","CH_INPUT_FOCUS",None,0),("TITLE_CLICKABLE","CH_INPUT_FOCUS",None,0),
            ("TITLE_DUPLICATE","CH_INPUT_FOCUS",None,0),("TITLE_TOO_LOW","CH_HEADER_ORDER",None,0),
            ("RECORD_CHANGED","CH_WINDOW_CHANGED",None,0),
            ("TITLE_STUCK","CH_TITLE_MOVE","title",1),
            ("TITLE_GRID_CHANGED","CH_TITLE_MOVE","title",1),
            ("TITLE_MOVES_WINDOW","CH_NO_TRANSITION","title",1))
        for issue,reason,pre,keys in cases:
            f=Fake("CHOOSER_"+issue);final=[];phases=[]
            with self.subTest(issue=issue),self.assertRaisesRegex(s["Rejected"],"^"+s[reason]+"$"):
                f.execute(final.append,phases.append)
            got=[key for part,focus,key in f.trace if part=="CHOOSER" and (pre is None or focus==pre)]
            self.assertEqual(got,[] if keys==0 else ["BACK","DPAD_DOWN"])
            self.assertFalse(final or f.pk or f.route or f.xml)
            self.assertEqual(phases,list(s["PHASES"][:2 if keys==0 else 3]))
            self.assertFalse(any(part=="HELPER" for part,_,_ in f.trace))

    def test_api30_landscape_off_beam_whole_journey(self):
        d=LandscapeFake();final=[];phases=[]
        d.execute(final.append,phases.append)
        self.assertEqual(phases,list(s["PHASES"]))
        self.assertEqual(final[0]["diagnostic"],"P10_OWNED_CHOOSER_RETURN_VERIFIED")
        self.assertEqual([k for part,focus,k in d.trace if part=="CHOOSER" and focus=="title"],
                         ["BACK","DPAD_DOWN","DPAD_DOWN","DPAD_DOWN"])
        self.assertEqual([focus for part,focus,key in d.trace if part=="CHOOSER" and key=="DPAD_CENTER"],
                         [s["TARGET"]]*3)
        self.assertEqual([key for part,focus,key in d.trace if part=="CHOOSER" and focus==s["DECOY"]],
                         ["DPAD_LEFT"]*3)
        self.assertFalse(d.pk or d.xml or d.route)

    def test_off_beam_requires_real_two_cell_rail_and_zero_keys_on_ambiguous_shape(self):
        cases=(("cell_box","CH_CELL_BOX"),("primary_box","CH_PRIMARY_BOX"),("secondary_box","CH_SECONDARY_BOX"),
               ("cells_overlap","CH_CELL_OVERLAP"),("header_box","CH_HEADER_BOX"),("header_order","CH_HEADER_ORDER"),
               ("no_grid","CH_HEADER_RAIL"),("wrong_grid","CH_HEADER_COMPETITION"),("split_row","CH_HEADER_RAIL"),
               ("extra_foreign","CH_HEADER_COMPETITION"),("extra_wrong_grid","CH_HEADER_COMPETITION"),
               ("no_focus","CH_INPUT_FOCUS"))
        for issue,code in cases:
            d=LandscapeFake(issue);final=[];phases=[]
            with self.subTest(issue=issue),self.assertRaisesRegex(s["Rejected"],"^"+s[code]+"$"):
                d.execute(final.append,phases.append)
            self.assertEqual(phases,list(s["PHASES"][:2]))
            self.assertFalse(d.pk or d.xml or d.route or final)
            self.assertEqual([a for a in d.trace if a[0] in ("CHOOSER","HELPER")],[])

    def test_same_positive_fixture_reproduces_old_stop_or_completes_when_opted_in(self):
        bound=MissingChooserFocus();receipts=[];phases=[]
        with self.assertRaisesRegex(s["Rejected"],"^P10_CHOOSER_INPUT_FOCUS_UNWITNESSED$"):
            bound.execute(receipts.append,phases.append,optical=True)
        self.assertEqual(phases,list(s["PHASES"][:3]))
        self.assertFalse(receipts or bound.tab_count or bound.pk or bound.xml)
        ep=MissingChooserFocus();receipts=[];phases=[]
        ep.execute(receipts.append,phases.append,optical=True,recover=True)
        self.assertEqual(phases,list(s["PHASES"]))
        self.assertEqual(receipts[0]["phases"],list(s["PHASES"]))
        self.assertEqual(ep.tab_count,3)
        self.assertEqual([n for p,n,k in ep.trace if p=="CHOOSER" and k=="DPAD_CENTER"],[s["TARGET"]]*3)
        self.assertEqual([k for p,n,k in ep.trace if p=="CHOOSER" and n=="not-visible"],["TAB"]*3)
        self.assertFalse(ep.pk or ep.route or ep.xml)

    def test_only_remaining_three_returns_never_repeat_verified_cancellation(self):
        d=MissingChooserFocus(all_choices=True); proofs=[];partial=[]
        d.execute(proofs.append,partial.append,optical=True,recover=True,returns_only=True)
        expected=list(s["PHASES"][:2]+s["PHASES"][3:])
        self.assertEqual(partial,expected);self.assertEqual(proofs[0]["phases"],expected)
        self.assertEqual(proofs[0]["diagnostic"],"P10_OWNED_EXTERNAL_RESULTS_VERIFIED")
        self.assertNotIn("CHOOSER_CANCEL_CONTINUED",partial)
        self.assertEqual(d.tab_count,3)
        self.assertNotIn("BACK",[key for part,_,key in d.trace if part=="CHOOSER"])
        self.assertFalse(d.pk or d.route or d.xml)

    def test_unknown_focus_or_another_actionable_branch_is_not_no_focus(self):
        cases={"foreign":"CH_INPUT_OUTSIDE","many":"CH_INPUT_MULTI","unknown":"CH_INPUT_NONCANONICAL",
               "competes":"CH_INPUT_NO_ANCHOR"}
        for flaw, reason in cases.items():
            d=MissingChooserFocus(flaw);receipts=[];phases=[]
            with self.subTest(flaw=flaw),self.assertRaisesRegex(s["Rejected"],"^"+s[reason]+"$"):
                d.execute(receipts.append,phases.append,optical=True,recover=True)
            self.assertEqual(phases,list(s["PHASES"][:3]))
            self.assertEqual([k for p,n,k in d.trace if p=="CHOOSER"],["BACK"])
            self.assertFalse(receipts or d.pk or d.route or d.xml or d.tab_count)

    def test_tab_stuck_wrong_landing_and_replaced_window_do_not_retry_or_activate(self):
        for flaw,reason in (("stuck","CH_INPUT_RECOVERY"),("header","CH_INPUT_RECOVERY"),("changed","CH_NO_TRANSITION")):
            d=MissingChooserFocus(flaw);receipts=[];phases=[]
            with self.subTest(flaw=flaw),self.assertRaisesRegex(s["Rejected"],"^"+s[reason]+"$"):
                d.execute(receipts.append,phases.append,optical=True,recover=True)
            self.assertEqual(phases,list(s["PHASES"][:3]))
            self.assertEqual([k for p,n,k in d.trace if p=="CHOOSER"],["BACK","TAB"])
            self.assertFalse(receipts or d.pk or d.route or d.xml)

    def test_missing_focus_witness_never_authorizes_a_click_or_nonstandard_key(self):
        d=MissingChooserFocus();d.state="CHOOSER";d.focus="not-visible"
        r=s["Remote"]({"shell":d.shell},10**12);r.owned_chooser=True
        r.focus_probe=True;r.recover_missing_focus=True
        row=r.read("CHOOSER")
        self.assertEqual(row.focus,s["FOCUS_GAP"])
        self.assertTrue(row.focus_only)
        for k in ("DPAD_CENTER","DPAD_DOWN","DPAD_LEFT","BACK"):
            with self.assertRaisesRegex(s["Rejected"],"^P10_CHOOSER_FOCUS_ONLY$"):
                r.key("CHOOSER",row,k)
        self.assertEqual(d.trace,[])
        self.assertIsNone(r.read("CHOOSER",back_only=True))
        with self.assertRaisesRegex(s["Rejected"],"^P10_REMOTE_SCOPE$"):
            r.press("TAB")

    def test_verified_recycler_list_navigates_without_activating_structural_focus(self):
        d=GridChooserFocus();out=[];phases=[]
        d.execute(out.append,phases.append,optical=True,recover=True,returns_only=True)
        self.assertEqual(phases,list(s["PHASES"][:2]+s["PHASES"][3:]))
        self.assertEqual(d.tab_count,3)
        self.assertEqual([k for p,f,k in d.trace if p=="CHOOSER" and f=="not-visible"],["TAB"]*3)
        self.assertEqual([f for p,f,k in d.trace if p=="CHOOSER" and k=="DPAD_CENTER"],[s["TARGET"]]*3)
        self.assertTrue(out);self.assertFalse(d.pk or d.route or d.xml)

    def test_recycler_tab_requires_exact_focused_nonactionable_ancestor_and_exclusive_cell_landing(self):
        cases=(("unknown_class","CH_INPUT_NONCANONICAL",[]),("unknown_id","CH_INPUT_NONCANONICAL",[]),
               ("actionable","CH_INPUT_NONCANONICAL",[]),("other_action","CH_INPUT_NO_ANCHOR",[]),
               ("post_action","CH_INPUT_RECOVERY",["TAB"]),("stuck","CH_INPUT_RECOVERY",["TAB"]),
               ("header","CH_INPUT_RECOVERY",["TAB"]),("changed","CH_NO_TRANSITION",["TAB"]))
        for mode,reason,keys in cases:
            with self.subTest(mode=mode):
                d=GridChooserFocus(mode);out=[];phases=[]
                with self.assertRaisesRegex(s["Rejected"],"^"+s[reason]+"$"):
                    d.execute(out.append,phases.append,optical=True,recover=True,returns_only=True)
                self.assertEqual(phases,list(s["PHASES"][:2]))
                self.assertEqual([k for p,_,k in d.trace if p=="CHOOSER"],keys)
                self.assertFalse(out or d.pk or d.route or d.xml)

    def test_actual_cancel_is_independent_of_choice_navigation(self):
        d=LandscapeFake("extra");final=[];phases=[]
        with self.assertRaisesRegex(s["Rejected"],"^"+s["CH_HEADER_COMPETITION"]+"$"):
            d.execute(final.append,phases.append)
        self.assertEqual(phases,list(s["PHASES"][:3]))
        self.assertEqual([(p,k) for p,_,k in d.trace if p in ("CHOOSER","HELPER")],
                         [("CHOOSER","BACK")])
        self.assertFalse(final or d.pk or d.route or d.xml)

    def test_canonical_system_extra_only_arms_one_navigation_probe_then_verifies_own_focus(self):
        d=OpticalSystemExtras();final=[];d.execute(final.append,optical=True)
        self.assertEqual(final[0]["phases"],list(s["PHASES"]))
        self.assertEqual([k for part,focus,k in d.trace if part=="CHOOSER" and focus=="title"],
                         ["BACK","DPAD_DOWN","DPAD_DOWN","DPAD_DOWN"])
        self.assertEqual([focus for part,focus,k in d.trace if part=="CHOOSER" and k=="DPAD_CENTER"],
                         [s["TARGET"]]*3)
        self.assertEqual(d.clock_reads,4)
        self.assertFalse(d.pk or d.route or d.xml)

    def test_focus_only_does_not_activate_unknown_landing_or_foreign_hierarchy(self):
        d=OpticalSystemExtras(miss=True);marks=[];final=[]
        with self.assertRaisesRegex(s["Rejected"],"P10_CHOOSER_INPUT_FOCUS_UNWITNESSED"):
            d.execute(final.append,marks.append,optical=True)
        self.assertEqual(marks,list(s["PHASES"][:3]))
        self.assertEqual([(p,k) for p,_,k in d.trace if p in ("CHOOSER","HELPER")],
                         [("CHOOSER","BACK"),("CHOOSER","DPAD_DOWN")])
        self.assertFalse(final or d.pk or d.route or d.xml)
        d=OpticalSystemExtras("extra_foreign")
        d.state="CHOOSER";d.focus="title"
        r=s["Remote"]({"shell":d.shell},10**12);r.owned_chooser=True;r.focus_probe=True
        self.assertIsNone(r.read("CHOOSER"))
        self.assertEqual(d.trace,[])
        d=OpticalSystemExtras()
        d.state="CHOOSER";d.focus="title"
        r=s["Remote"]({"shell":d.shell},10**12);r.owned_chooser=True;r.focus_probe=True
        verified=r.read("CHOOSER")
        self.assertTrue(verified.focus_only)
        for key in ("DPAD_CENTER","DPAD_UP","DPAD_LEFT"):
            with self.assertRaisesRegex(s["Rejected"],"^P10_CHOOSER_FOCUS_ONLY$"):
                r.key("CHOOSER",verified,key)
        self.assertEqual(d.trace,[])

    def test_back_only_sample_may_not_open_or_steer(self):
        d=LandscapeFake("extra");d.state="CHOOSER";d.focus="title"
        r=s["Remote"]({"shell":d.shell},10**12);r.owned_chooser=True
        row=r.read("CHOOSER",back_only=True)
        self.assertTrue(row.back_only);self.assertIsNone(r.read("CHOOSER"))
        for key in ("DPAD_CENTER","DPAD_DOWN","DPAD_LEFT"):
            with self.assertRaisesRegex(s["Rejected"],"^P10_CHOOSER_BACK_ONLY$"):
                r.key("CHOOSER",row,key)
        self.assertFalse(d.trace or d.xml)

    def test_cancel_rechecks_system_window_after_clock_and_does_not_fake_return(self):
        d=LandscapeFake("extra");d.state="CHOOSER";d.focus="title"
        r=s["Remote"]({"shell":d.shell},10**12);r.owned_chooser=True
        row=r.read("CHOOSER",back_only=True)
        before_tick=r.tick
        def switch_at_key_tick():
            tick=before_tick()
            d.state="WRONG"
            return tick
        r.tick=switch_at_key_tick
        with self.assertRaisesRegex(s["Rejected"],"^"+s["CH_WINDOW_CHANGED"]+"$"):
            r.key("CHOOSER",row,"BACK",timed=True)
        self.assertFalse(d.trace or d.xml)

        d=LandscapeFake("extra");real=d.action;final=[];phases=[]
        def wrong_return(key):
            closing=d.state=="CHOOSER" and key=="BACK"
            real(key)
            if closing:d.state="WRONG"
        d.action=wrong_return
        with self.assertRaisesRegex(s["Rejected"],"^P10_CANCEL_RETURN_WINDOW_UNWITNESSED$"):
            d.execute(final.append,phases.append)
        self.assertEqual(phases,list(s["PHASES"][:2]))
        self.assertFalse(final or d.pk or d.route or d.xml)

    def test_off_beam_requires_same_rail_and_focus_after_only_one_down(self):
        for issue,code in (("stuck","CH_TITLE_MOVE"),("post_move","CH_TITLE_MOVE"),
                           ("post_extra","CH_TITLE_MOVE"),("post_owner","CH_NO_TRANSITION")):
            d=LandscapeFake(issue);final=[];phases=[]
            with self.subTest(issue=issue),self.assertRaisesRegex(s["Rejected"],"^"+s[code]+"$"):
                d.execute(final.append,phases.append)
            self.assertEqual(phases,list(s["PHASES"][:3]))
            self.assertFalse(d.pk or d.xml or d.route or final)
            self.assertEqual([(p,k) for p,_,k in d.trace if p in ("CHOOSER","HELPER")],
                             [("CHOOSER","BACK"),("CHOOSER","DPAD_DOWN")])

    def test_visible_owned_strip_never_toggles_it_closed(self):
        d=Fake();d.state="STRIP";d.focus="next"
        remote=s["Remote"]({"shell":d.shell},10**12)
        remote.choose(remote.read_win(),"CANCEL",lambda:False,playback_guard=lambda:True)
        self.assertEqual(d.result,"CANCEL");self.assertFalse(any(t[2]=="MENU" for t in d.trace))
        for given in (False,None):
            d=Fake();d.state="STRIP";d.focus="next"
            remote=s["Remote"]({"shell":d.shell},10**12)
            with self.assertRaisesRegex(s["Rejected"],"P10_VISIBLE_STRIP_OWNER"):
                remote.choose(remote.read_win(),"CANCEL",lambda:False,
                              playback_guard=(lambda:given) if given is not None else None)
            self.assertFalse(d.trace)

    def test_asset(self):
        self.assertEqual(s["film"](),build["verify_inputs"]())
    def test_cancel_captures_real_clock_before_back_not_before_menu(self):
        for variant in ("normal","running"):
            with self.subTest(variant=variant):
                d=CancelClockFake(variant);phases=[];final=[]
                d.execute(final.append,phases.append)
                self.assertEqual(phases,list(s["PHASES"]))
                self.assertEqual(final[0]["phases"],phases)
                self.assertEqual([k for part,_,k in d.trace if part=="CHOOSER"][:1],["BACK"])
                self.assertFalse(d.pk or d.route or d.xml)

    def test_cancel_cannot_count_wrong_owner_stale_or_unmoving_after_back(self):
        cases=(("wrong_anchor","ANCHOR"),("paused","PLAYING_OWNER"),("replaced","PLAYING_OWNER"),
               ("stale","NEW_PUBLICATION"),("seeked","RETURN_POSITION"),("one_publication","FORWARD_PROGRESS"))
        for variant,stage in cases:
            with self.subTest(variant=variant):
                d=CancelClockFake(variant);phases=[];final=[]
                with self.assertRaisesRegex(s["Rejected"],"^P10_CANCEL_"+stage+"_UNWITNESSED$"):
                    d.execute(final.append,phases.append)
                self.assertEqual(phases,list(s["PHASES"][:2]))
                self.assertEqual([(part,k) for part,_,k in d.trace if part in ("CHOOSER","HELPER")],[("CHOOSER","BACK")])
                self.assertFalse(final or d.pk or d.route or d.xml)

    def test_keep_returns_original_clock_even_after_slow_chooser(self):
        d=KeepClockFake();phases=[];final=[]
        d.execute(final.append,phases.append)
        self.assertEqual(phases,list(s["PHASES"]))
        self.assertEqual(final[0]["phases"],phases)
        self.assertFalse(d.pk or d.route or d.xml)

    def test_keep_after_slow_chooser_cannot_masquerade_as_zero_seek(self):
        d=KeepClockFake(reset=True);phases=[];final=[]
        with self.assertRaisesRegex(s["Rejected"],"^P10_NO_TIME_RETURN_POSITION_UNWITNESSED$"):
            d.execute(final.append,phases.append)
        self.assertEqual(phases,list(s["PHASES"][:3]))
        self.assertEqual([focus for part,focus,key in d.trace if part=="HELPER" and key=="DPAD_CENTER"],
                         [s["BACK_MARKS"][0]])
        self.assertFalse(final or d.pk or d.route or d.xml)

    def test_public_helper_private_numeric_packet_only(self):
        m=runpy.run_path(str(exact/"tv-ci-media.py"))
        prefix="INSTRUMENTATION_STATUS: probe=P10_CLOCK_PRIVATE;"
        state="/".join(str(i)+","+str(i+9)+","+str(i//250) for i in range(10000,11500,250))
        positive=prefix+state+"\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
        packet=SimpleNamespace(returncode=0,stdout=positive)
        self.assertEqual(len(m["parse_control_output"]("P10_CLOCK",packet)),6)
        for bad in (positive.replace("P10_CLOCK_PRIVATE","SPEED_CLOCK_PRIVATE"),positive+"unrelated payload",
                    positive.replace("CODE: 1","CODE: 0")):
            self.assertIsNone(m["parse_control_output"]("P10_CLOCK",SimpleNamespace(returncode=0,stdout=bad)))
        self.assertIsNone(m["parse_control_output"]("P10_CLOCK",SimpleNamespace(returncode=1,stdout=positive)))

    def test_actual_return_mode_does_not_infer_progress_from_single_publication(self):
        unchanged=OpticalFake();phases=[];done=[]
        with self.assertRaisesRegex(s["Rejected"],"^P10_CANCEL_FORWARD_PROGRESS_UNWITNESSED$"):
            unchanged.execute(done.append,phases.append)
        self.assertEqual(phases,list(s["PHASES"][:2]))
        self.assertFalse(done);self.assertEqual(unchanged.clock_reads,0)
        candidate=OpticalFake();candidate.execute(done.append,optical=True)
        self.assertEqual(done[0]["phases"],list(s["PHASES"]))
        self.assertEqual(candidate.clock_reads,4)
        self.assertFalse(candidate.pk or candidate.route or candidate.xml)

    def test_optical_packet_cannot_mask_frozen_video_or_unowned_screen(self):
        for variant,reason in (("CLOCK_UNAVAILABLE","PICTURE_UNWITNESSED"),
                               ("CLOCK_FROZEN","FORWARD_UNWITNESSED"),
                               ("CLOCK_CHANGED_WINDOW","AFTER_OWNER")):
            with self.subTest(variant=variant):
                d=OpticalFake(variant);phases=[];done=[]
                with self.assertRaisesRegex(s["Rejected"],"^P10_CANCEL_CLOCK_"+reason+"$"):
                    d.execute(done.append,phases.append,optical=True)
                self.assertEqual(phases,list(s["PHASES"][:2]))
                self.assertEqual(d.clock_reads,1)
                self.assertEqual([(a,k) for a,_,k in d.trace if a in ("CHOOSER","HELPER")],[("CHOOSER","BACK")])
                self.assertFalse(d.pk or d.route or d.xml or done)

    def test_four_genuine_return_comparisons(self):
        for mode,a in zip(s["MODE"],(16000,15500,6400,400),strict=True):
            self.assertTrue(s["resumed"](mode,sample(14800,100),sample(a,200),sample(a+500,801),42,700,120,220,831))
    def test_missing_time_cannot_masquerade_as_explicit_zero(self):
        self.assertFalse(s["resumed"]("NO_TIME",sample(14800,100),sample(200,200),sample(700,801),42,700,120,220,831))
    def test_nonzero_mutated_to_zero_and_zero_mutated_to_nonzero(self):
        for mode,a in (("NONZERO",400),("ZERO",6400)):
            self.assertFalse(s["resumed"](mode,sample(14800,100),sample(a,200),sample(a+500,801),42,700,120,220,831))
    def test_frozen_wrong_owner_record_time_and_replaced_media(self):
        good=(sample(14800,100),sample(200,200),sample(700,801))
        changes=(replace(good[1],owner=(999,10071,0)),replace(good[1],record_tag="new"),
                 replace(good[1],updated=100),replace(good[1],title="TITLE_OTHER"),
                 replace(good[1],status="PAUSED"),replace(good[2],position=200))
        for item in changes:
            if item is changes[-1]:
                self.assertFalse(s["resumed"]("ZERO",good[0],good[1],item,42,300,120,220,831))
            else:self.assertFalse(s["resumed"]("ZERO",good[0],item,good[2],42,300,120,220,831))
    def test_shadowed_chooser_target_and_unknown_window(self):
        dev=Fake("DUPLICATE");dev.state="CHOOSER";dev.focus=s["TARGET"]
        self.assertIsNone(s["panel"](dev.tree(),("a3",s["CHOOSER"]),"CHOOSER"))
        d=Fake("FOREIGN_CHOOSER");r=s["Remote"]({"shell":d.shell},10**12)
        with self.assertRaisesRegex(s["Rejected"],"CHOOSER_UI_UNWITNESSED"):
            r.choose(r.read_win(),"CANCEL",lambda:True)
        self.assertFalse(any(x[0] in ("WRONG","HELPER") for x in d.trace))
    def test_no_existing_focus_one_normal_navigation_key(self):
        d=Fake("NO_CHOOSER_FOCUS");r=s["Remote"]({"shell":d.shell},10**12)
        r.choose(r.read_win(),"NO_TIME",lambda:True)
        keys=[x for x in d.trace if x[0]=="CHOOSER"]
        self.assertEqual([x[2] for x in keys],["DPAD_DOWN","DPAD_CENTER"])
        self.assertEqual(keys[-1][1],s["TARGET"])
    def test_helper_cannot_return_before_actual_video_playing_ui(self):
        d=Fake("NO_PLAYBACK");r=s["Remote"]({"shell":d.shell},10**12)
        with self.assertRaisesRegex(s["Rejected"],"HELPER_UI_UNWITNESSED"):
            r.choose(r.read_win(),"NONZERO",lambda:True)
        self.assertFalse(any(x[0]=="HELPER" for x in d.trace))
        self.assertFalse(d.xml)
    def test_complete_fake_device_trace(self):
        d=Fake();wire=[];d.execute(wire.append)
        self.assertEqual(wire,[{"case":"P10_EXTERNAL","diagnostic":"P10_OWNED_CHOOSER_RETURN_VERIFIED","phases":list(s["PHASES"])}])
        self.assertEqual([k for p,_f,k in d.trace if p=="CHOOSER" and k in ("BACK","DPAD_CENTER")],
                         ["BACK","DPAD_CENTER","DPAD_CENTER","DPAD_CENTER"])
        self.assertEqual([f for p,f,k in d.trace if p=="HELPER" and k=="DPAD_CENTER"],list(s["BACK_MARKS"]))
        self.assertFalse(d.pk or d.route or d.xml)
    def test_fixed_prefix_for_failure_and_strictly_separate_final_result(self):
        f=Fake("NO_TIME_FAKES_ZERO");phases=[];final=[]
        with self.assertRaisesRegex(s["Rejected"],"NO_TIME_RETURN_POSITION_UNWITNESSED"):
            f.execute(final.append,phases.append)
        self.assertEqual(phases,list(s["PHASES"][:3]))
        self.assertFalse(final or f.pk or f.route or f.xml)
        f=Fake();last=[]
        def checkpoint(code):
            self.assertFalse(final)
            last.append(code)
        f.execute(final.append,checkpoint)
        self.assertEqual(last,list(s["PHASES"]))
        self.assertEqual(final[0]["phases"],last)
    def test_checkpoint_failure_cleans_without_final_result_or_extra_keys(self):
        f=Fake();final=[];phases=[]
        def broken(code):
            phases.append(code)
            if code==s["PHASES"][1]:raise OSError("mock closed output")
        with self.assertRaises(OSError):f.execute(final.append,broken)
        self.assertEqual(phases,list(s["PHASES"][:2]))
        self.assertFalse(final or f.pk or f.route or f.xml)
        self.assertFalse(any(p in ("CHOOSER","HELPER") for p,_,_ in f.trace))
    def test_wrong_position_cleans_and_does_not_report_partial_success(self):
        d=Fake("NO_TIME_FAKES_ZERO");wire=[]
        with self.assertRaisesRegex(s["Rejected"],"NO_TIME_RETURN_POSITION_UNWITNESSED"):
            d.execute(wire.append)
        self.assertFalse(wire or d.pk or d.route or d.xml)
    def test_actual_adb_command_timeout_applies_before_side_effect(self):
        trace=[]
        remote=s["Remote"]({"shell":lambda *a,**k:trace.append(a) or "done"},104.0)
        with patch.object(s["time"],"monotonic",lambda:100.5):
            with self.assertRaisesRegex(s["Rejected"],"P10_DEADLINE"):
                remote.shell("uiautomator","dump",timeout=4)
            self.assertFalse(trace)
            self.assertEqual(remote.shell("dumpsys","window",timeout=3),"done")
    def test_api30_busy_player_window_has_enough_time_for_one_observation(self):
        class ShellStop(RuntimeError):pass
        f=Fake();f.state="STRIP";f.focus="next"; calls=[]
        def transport(*a,**opts):
            if a[0]=="uiautomator":
                calls.append(opts["timeout"])
                # UI has legitimate events for four seconds, then is quiet for one.
                if opts["timeout"]<5:raise ShellStop("ADB_SHELL_TIMEOUT")
                f.tick+=5
            return f.shell(*a,**opts)
        with patch.object(s["time"],"monotonic",f.monotonic):
            got=s["Remote"]({"shell":transport,"Stop":ShellStop},115.).read("STRIP")
        self.assertEqual(got.kind,"STRIP");self.assertEqual(calls,[s["DUMP_SECONDS"]])
        self.assertFalse(f.trace or f.xml)

    def test_idle_ack_and_host_timeout_are_distinct_and_never_issue_keys(self):
        class ShellStop(RuntimeError):pass
        for mode,want in (("idle","DUMP_IDLE_UNWITNESSED"),("host","DUMP_ADB_TIMEOUT"),
                          ("exit","DUMP_EXIT"),("bad_ack","DUMP_UNWITNESSED")):
            with self.subTest(mode=mode):
                f=Fake();f.state="STRIP";f.focus="next";calls=[]
                def transport(*a,**opts):
                    if a[0]=="uiautomator":
                        calls.append("dump")
                        if mode=="host":raise ShellStop("ADB_SHELL_TIMEOUT")
                        return SimpleNamespace(returncode=int(mode=="exit"),stdout=(
                               "ERROR: could not get idle state.\n" if mode=="idle" else "unexpected"))
                    if a[0]=="rm":calls.append("cleanup")
                    return f.shell(*a,**opts)
                with patch.object(s["time"],"monotonic",f.monotonic):
                    with self.assertRaisesRegex(s["Rejected"],"^P10_STRIP_"+want+"$"):
                        s["Remote"]({"shell":transport,"Stop":ShellStop},115.).read("STRIP")
                self.assertEqual(calls,["dump","cleanup"]);self.assertFalse(f.trace or f.xml)

    def test_abandoned_or_late_read_cannot_be_a_witness(self):
        f=Fake();f.state="STRIP";f.focus="next";calls=[]
        def transport(*a,**opts):
            if a[0]=="uiautomator":calls.append("dump");f.tick=200
            if a[0]=="rm":calls.append("cleanup")
            return f.shell(*a,**opts)
        with patch.object(s["time"],"monotonic",f.monotonic):
            for cut in (96.,115.):
                with self.assertRaisesRegex(s["Rejected"],"P10_DEADLINE"):
                    s["Remote"]({"shell":transport},cut).read("STRIP")
                if cut==96.:self.assertFalse(calls)
        self.assertEqual(calls,["dump","cleanup"]);self.assertFalse(f.trace or f.xml)

    def test_late_guest_return_is_not_a_new_witness(self):
        ticks=iter((100.5,105.0))
        remote=s["Remote"]({"shell":lambda *_a,**_k:"late"},104.0)
        with patch.object(s["time"],"monotonic",lambda:next(ticks)):
            with self.assertRaisesRegex(s["Rejected"],"P10_DEADLINE"):
                remote.shell("dumpsys","window",timeout=3)
    def test_active_deadline_reserves_cleanup_and_never_claims_phases(self):
        d=Fake()
        action=d.action
        def pressure(key):
            action(key)
            if d.state=="CHOOSER":d.tick=300.0
        d.action=pressure;reported=[]
        with self.assertRaisesRegex(s["Rejected"],"P10_DEADLINE"):
            d.execute(reported.append)
        self.assertFalse(reported or d.pk or d.route or d.xml)
    def test_incomplete_scope_is_not_device_execution(self):
        b=s["Scope"]("a"*64,"b"*64,"arm64-v8a",30,True,True,True,"P10_EXTERNAL")
        self.assertTrue(s["valid_scope"](b))
        for vals in ({"abi":"armeabi-v7a"},{"expected_sdk":28},{"helper_verified":False},{"stock_verified":1},
                     {"disposable_guest":False},{"case":"P01"},{"helper_sha":"unverified"}):
            self.assertFalse(s["valid_scope"](replace(b,**vals)))

if __name__=="__main__":unittest.main(verbosity=2)
