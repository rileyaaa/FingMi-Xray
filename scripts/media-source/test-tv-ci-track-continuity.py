# SPDX-License-Identifier: GPL-3.0-only
"""Host-only continuity contract: invoke the real scoped media workflow; no Android or network."""
import argparse
import os
from contextlib import contextmanager
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import patch

TITLE = "AtlasMKVProof"
OTHER = "SecondSyntheticVideo"
AUDIO = ("AUDIO","ASELECT","AUDIO","ACHECK","ACLOSE")
TEXT = ("TEXT","TSELECT","TEXT","TCHECK","TCLOSE")
ALL = ("FULL",) + AUDIO + TEXT

class Fake:
    def __init__(self, trigger, replacement):
        self.trigger=trigger
        self.replacement=replacement
        self.fired=False
        self.linked=False
        self.started=False
        self.time=10.0
        self.seq=0
        self.trace=[]
        self.controls=[]
        self.unowned=[]
        self.receipt={}
        self.lines=[]

    def shell(self,*cmd,**kw):
        self.trace.append(cmd)
        if cmd==("am","force-stop","com.fongmi.android.tv"):
            self.started=False
            return ""
        if cmd[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            assert cmd[5:]==("-d","http://127.0.0.1:4123/tracks.mkv","-t","video/x-matroska",
                            "--es","title",TITLE,"-n","com.fongmi.android.tv/.ui.activity.ExternalActivity"),cmd
            assert self.linked
            self.started=True
            return SimpleNamespace(returncode=0,stdout="Status: ok\n")
        assert cmd==("dumpsys","media_session"),cmd
        if not self.started:
            return ""
        self.seq+=1
        phase,title="3",TITLE
        if self.pending_replacement():
            self.fired=True
            phase,title=self.replacement
        definition="" if title is None else "  metadata: size=2, description="+title+", null\n"
        return (self.declaration() + "  ownerPid=34501, ownerUid=19876, userId=0\n  package=com.fongmi.android.tv\n  active=true\n"
                f"  state=PlaybackState {{state={phase}, position={self.seq*1350}, speed=1.0, updated={777+self.seq*1350}}}\n"
                + definition)

    def declaration(self):
        return "    SyntheticObserved com.fongmi.android.tv/SyntheticObserved (userId=0)\n"

    def pending_replacement(self):
        return (self.trigger and self.controls[:len(self.trigger)]==list(self.trigger)
                and not self.fired)

    def instrument(self, commands, mode):
        assert self.linked and self.started
        if self.pending_replacement():
            self.unowned.append(mode)
        self.controls.append(mode)
        opening=("INSTRUMENTATION_STATUS: probe=TRACK_CHIP_CLICKED\nINSTRUMENTATION_STATUS_CODE: 1\n"
                 if mode in ("AUDIO","TEXT") else "")
        if mode in ("ACLOSE","TCLOSE"):
            opening="INSTRUMENTATION_STATUS: probe=TRACK_CLOSE_WITNESSED\nINSTRUMENTATION_STATUS_CODE: 1\n"
        return commands["parse_control_output"](mode, SimpleNamespace(returncode=0,stdout=(
            opening+"INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")))

    def sleep(self,seconds):
        self.time += seconds

    def wait(self,check,label,seconds):
        value=check()
        assert value,label
        return value

    @contextmanager
    def server(self,_tv,files):
        assert set(files)=={"/tracks.mkv"}
        self.linked=True
        delivery=SimpleNamespace(eligible=lambda family:set(files) if self.started and family=="MKV" else set())
        try:
            yield SimpleNamespace(files=files,hits=set(),media_delivery=delivery),"http://127.0.0.1:4123"
        finally:
            self.linked=False

    def report(self,family,field,value):
        assert family=="MKV" and field not in self.receipt
        self.receipt[field]=value
        self.lines.append(field+" "+value)

def hold_transport(_tv, _snapshot, _sleep, _clock, _retire_owner):
    # Independent baseline suite checks the real transport. Isolate track flow here.
    return "VERIFIED","VERIFIED"

def run(G, narrow, trigger, replacement):
    f=Fake(trigger,replacement)
    env=dict(shell=f.shell,PKG="com.fongmi.android.tv",foreground=lambda:True,wait=f.wait)
    with patch.dict(G["one"].__globals__,mkv_transport=hold_transport):
        result=G["one"](env,"MKV",{"/tracks.mkv":b"synthetic"},f.server,lambda op:f.instrument(G,op),
                        f.report,f.sleep,lambda:f.time,tracks_only=narrow)
    assert not f.started and not f.linked and f.receipt["PLAYBACK"]=="VERIFIED"
    assert not trigger or f.fired, (trigger,f.controls)
    assert f.receipt["SUBTITLE_CUE"]=="NOT_RUN"
    assert all(OTHER not in s and "34501" not in s and "19876" not in s for s in f.lines)
    assert sum(cmd[:2]==("am","force-stop") for cmd in f.trace)==2
    assert sum(cmd[:2]==("am","start") for cmd in f.trace)==1
    return result,f

class Subtitle(Fake):
    def __init__(self, *, start_on=True, seconds=80, tag=True, retag=(), fail=""):
        super().__init__(None,None)
        self.on=start_on
        self.seconds=seconds
        self.tag=tag
        self.retag=retag
        self.fail=fail
        self.options=[]
        self.actions=[]
        self.visible=False
        self.text_readbacks=0

    def shell(self,*cmd,**kw):
        result=super().shell(*cmd,**kw)
        if cmd==("dumpsys","media_session") and result:
            self.options.append(kw.get("timeout"))
            tag=("Replacement" if self.retag and tuple(self.controls[:len(self.retag)])==self.retag
                 and len(self.controls)>=len(self.retag) else "SyntheticMKV")
            result=result.removeprefix(self.declaration())
            if self.tag:
                result=f"    {tag} com.fongmi.android.tv/{tag} (userId=0)\n"+result
        return result

    def control(self,G,mode,*,timeout=13):
        if mode not in {"TSELECT","TARM","TRESET","TOFF","TEXT","TCHECK","TCLOSE"}:
            return super().instrument(G,mode)
        self.controls.append(mode)
        if "TEXT" not in self.controls:
            return G["ControlEvidence"](True,"VERIFIED")  # audio cleanup
        if timeout<13:
            self.actions.append((mode,timeout))
        probe=None
        result=True
        if mode=="TEXT":
            self.visible=True
            probe="TRACK_CHIP_CLICKED"
        elif mode in ("TSELECT","TARM"):
            assert self.visible
            if self.on:
                result=False
                if mode=="TARM" and self.fail!="NO_MARKER":
                    probe="TRACK_SUBTITLE_PRESELECTED"
            elif self.fail=="ENABLE_REFUSED":
                result=False
            else:
                self.on=True
                self.visible=False
        elif mode=="TRESET":
            assert self.visible and self.on
            result=self.fail!="RESET_REFUSED"
            if result and self.fail!="RESET_NO_EFFECT":
                self.on=False
            if result:
                self.visible=False
        elif mode=="TOFF":
            assert self.visible
            self.text_readbacks+=1
            result=not self.on and self.fail!="OFF_REFUSED"
        elif mode=="TCHECK":
            assert self.visible
            result=self.on and self.fail!="READBACK_REFUSED"
        elif mode=="TCLOSE":
            result=self.visible
            self.visible=False
            if result:probe="TRACK_CLOSE_WITNESSED"
        marker=f"INSTRUMENTATION_STATUS: probe={probe}\nINSTRUMENTATION_STATUS_CODE: 1\n" if probe else ""
        raw=marker+f'INSTRUMENTATION_RESULT: signal={"WITNESSED" if result else "NO_MATCH"}\n'
        raw+=f"INSTRUMENTATION_CODE: {-1 if result else 0}\n"
        return G["parse_control_output"](mode,SimpleNamespace(returncode=0,stdout=raw))

    def exercise(self,G,narrow):
        env=dict(shell=self.shell,PKG="com.fongmi.android.tv",foreground=lambda:True,
                 wait=self.wait,remaining=lambda:self.seconds)
        with patch.dict(G["one"].__globals__,mkv_transport=hold_transport):
            result=G["one"](env,"MKV",{"/tracks.mkv":b"synthetic"},self.server,
                         lambda op,**kw:self.control(G,op,**kw),self.report,self.sleep,lambda:self.time,
                         tracks_only=narrow)
        assert not self.started and not self.linked and self.receipt["PLAYBACK"]=="VERIFIED"
        assert self.receipt["SUBTITLE_CUE"]=="NOT_RUN"
        assert all("SyntheticMKV" not in s and "Replacement" not in s for s in self.lines)
        return result,self.receipt

def subtitle_matrix(G):
    pre=("TEXT","TARM")
    reset=("TRESET","TEXT","TOFF")
    on=("TARM","TEXT","TCHECK","TCLOSE")
    tests=[
        ("OFF_NORMAL",True,dict(start_on=False),True,pre+on[1:],("VERIFIED","VERIFIED")),
        ("ON_NEEDS_OBSERVED_OFF_THEN_ON",True,{},True,pre+reset+on,("VERIFIED","VERIFIED")),
        ("BROAD_UNCHANGED_ON",False,{},False,("TEXT","TSELECT","TCLOSE"),(None,None)),
        ("LOW_BUDGET_NO_RESET_OR_BACK",True,dict(seconds=79.99),False,pre,("NOT_RUN","NOT_RUN")),
        ("RETAG_BEFORE_RESET",True,dict(retag=("FULL",)+AUDIO+pre),False,pre,("NOT_RUN","NOT_RUN")),
        ("RETAG_AFTER_RESET_NO_MORE_KEYS",True,dict(retag=("FULL",)+AUDIO+pre+reset[:1]),
                 False,pre+reset[:1],("NOT_RUN","NOT_RUN")),
        ("RESET_REFUSED",True,dict(fail="RESET_REFUSED"),False,pre+("TRESET","TCLOSE"),("NOT_RUN","NOT_RUN")),
        ("RESET_ACK_WITHOUT_OFF",True,dict(fail="RESET_NO_EFFECT"),False,pre+reset+("TCLOSE",),("NOT_RUN","NOT_RUN")),
        ("OFF_READBACK_REFUSED",True,dict(fail="OFF_REFUSED"),False,pre+reset+("TCLOSE",),("NOT_RUN","NOT_RUN")),
        ("ENABLE_REFUSED_NO_RETRY",True,dict(fail="ENABLE_REFUSED"),False,pre+reset+("TARM","TCLOSE"),
                 ("ASSERTION_NOT_MET","NOT_RUN")),
        ("NO_PRESELECT_MARKER",True,dict(fail="NO_MARKER"),False,pre+("TCLOSE",),("ASSERTION_NOT_MET","NOT_RUN")),
        ("NO_READBACK_AFTER_SELECT",True,dict(fail="READBACK_REFUSED"),False,pre+reset+on,
                 ("VERIFIED","ASSERTION_NOT_MET")),
    ]
    count=0
    for label,narrow,kwargs,expected,wanted_ops,text_receipt in tests:
        fake=Subtitle(**kwargs)
        result,row=fake.exercise(G,narrow)
        actual=tuple(fake.controls[1+len(AUDIO):])
        ok=(result==expected and actual==wanted_ops and
            (row.get("TEXT_SELECT"),row.get("TEXT_READBACK"))==text_receipt and
            (not fake.actions or (all(n==6 for _,n in fake.actions) and fake.options.count(5)>=len(fake.actions))))
        count+=ok
        print("PASS" if ok else "FAIL",label,",".join(actual),row.get("TEXT_SELECT","-"),
              row.get("TEXT_READBACK","-"),"CUE="+row["SUBTITLE_CUE"],"FAST_ACTIONS="+str(len(fake.actions)))
    for mode,success in (("TARM",True),("TRESET",False),("TOFF",False),("TSELECT",False)):
        raw=("INSTRUMENTATION_STATUS: probe=TRACK_SUBTITLE_PRESELECTED\nINSTRUMENTATION_STATUS_CODE: 1\n"
             f'INSTRUMENTATION_RESULT: signal={"WITNESSED" if success else "NO_MATCH"}\n'
             f"INSTRUMENTATION_CODE: {-1 if success else 0}\n")
        refused=G["parse_control_output"](mode,SimpleNamespace(returncode=0,stdout=raw))
        assert not refused and refused.reason=="PROTOCOL"
    print(f"SCOPED_SUBTITLE_INITIAL_STATE {count}/{len(tests)}; FAKE_ADB_ONLY; CUE_NOT_RUN")
    if count!=len(tests):
        raise SystemExit(3)

def record_matrix(G):
    """Exercise the production one()/parse()/track controls at real call boundaries."""
    class SameOwner(Fake):
        def __init__(self, family, event):
            super().__init__(None,None)
            self.family=family
            self.event=event
            self.surfaces=[]
            self.ever_changed=False

        def declaration(self):
            if self.event=="NO_INITIAL_RECORD" and self.seq==1:
                self.ever_changed=True
                return ""
            if self.event=="LOST_DURING_START" and self.seq==2:
                self.ever_changed=True
                return ""
            replacement=(self.event=="NEW_BEFORE_ANCHOR" and self.seq>=2
                         or self.event=="OLD_RETURNS_BEFORE_SECOND_ADVANCE" and self.seq==2
                         or self.event=="ONLY_AFTER_WITNESSED_PLAYBACK" and self.seq==4
                         or self.event=="BEFORE_TRACK_SELECT" and self.controls==["FULL","AUDIO"]
                            and not self.ever_changed)
            if replacement:
                self.ever_changed=True
                return "    SyntheticNewRecord com.fongmi.android.tv/SyntheticNewRecord (userId=0)\n"
            return super().declaration()

        def shell(self,*cmd,**kw):
            if cmd[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
                assert cmd[5:] == ("-d","http://127.0.0.1:4123"+G["FORMATS"][self.family][1],
                                   "-t",G["FORMATS"][self.family][2],
                                   "--es","title",G["FORMATS"][self.family][0],
                                   "-n","com.fongmi.android.tv/.ui.activity.ExternalActivity")
                self.trace.append(cmd)
                self.started=True
                return SimpleNamespace(returncode=0,stdout="Status: ok\n")
            out=super().shell(*cmd,**kw)
            if isinstance(out,str):
                out=out.replace(TITLE,G["FORMATS"][self.family][0])
            return out

        @contextmanager
        def server(self,_tv,files):
            self.linked=True
            delivery=SimpleNamespace(eligible=lambda family:set(files) if self.started else set())
            try:
                yield SimpleNamespace(files=files,hits=set(),media_delivery=delivery),"http://127.0.0.1:4123"
            finally:
                self.linked=False

        def report(self,family,field,value):
            assert family==self.family and field not in self.receipt
            self.receipt[field]=value
            self.lines.append(field+" "+value)

        def ctl(self, G, op):
            if self.ever_changed:
                self.surfaces.append(op)
            return self.instrument(G,op)

    cases=(
        ("HLS","SAME_RECORD",True,None,()),
        ("DASH","SAME_RECORD",True,None,()),
        ("MKV","SAME_RECORD",True,None,("FULL",)+AUDIO+TEXT),
        ("HLS","NO_INITIAL_RECORD",False,"RECORD_UNAVAILABLE",()),
        ("HLS","NEW_BEFORE_ANCHOR",False,"RECORD_CHANGED",()),
        ("HLS","OLD_RETURNS_BEFORE_SECOND_ADVANCE",False,"RECORD_CHANGED",()),
        ("DASH","LOST_DURING_START",False,"RECORD_UNAVAILABLE",()),
        ("DASH","NEW_BEFORE_ANCHOR",False,"RECORD_CHANGED",()),
        ("MKV","NEW_BEFORE_ANCHOR",False,"RECORD_CHANGED",()),
        ("MKV","ONLY_AFTER_WITNESSED_PLAYBACK",True,"RECORD_CHANGED",()),
        ("MKV","BEFORE_TRACK_SELECT",True,"RECORD_CHANGED",("FULL","AUDIO")),
    )
    good=0
    for family, event, playback, reason, commands in cases:
        f=SameOwner(family,event)
        source={"HLS":{"/index.m3u8","/s00.ts","/s01.ts"},
                "DASH":{"/manifest.mpd","/i0.m4s","/i1.m4s","/m0-01.m4s","/m1-01.m4s"},
                "MKV":{"/tracks.mkv"}}[family]
        env=dict(shell=f.shell,PKG="com.fongmi.android.tv",foreground=lambda:True,wait=f.wait)
        try:
            result=G["one"](env,family,dict.fromkeys(source,b"synthetic"),f.server,
                             lambda op:f.ctl(G,op),f.report,f.sleep,lambda:f.time,tracks_only=family=="MKV")
        except ValueError as exc:
            assert str(exc)=="EXACT_PLAY_ADVANCE_NOT_WITNESSED",str(exc)
            result=False
        if family=="MKV" and event=="SAME_RECORD":
            commands=tuple("TARM" if op=="TSELECT" else op for op in commands)
        r=f.receipt
        eligible=(r.get("PLAYBACK")=="VERIFIED")
        ok=(eligible==playback and r.get("SESSION_CONTINUITY")==reason and
            (bool(result)==(event=="SAME_RECORD")) and
            tuple(f.controls)==commands and not f.surfaces and
            r["REQUESTS"]=="VERIFIED" and r.get("SUBTITLE_CUE")!="VERIFIED")
        assert not f.started and not f.linked
        assert sum(cmd[:2]==("am","force-stop") for cmd in f.trace)==2
        assert all("34501" not in line and "19876" not in line and "SyntheticNewRecord" not in line for line in f.lines)
        good+=ok
        print("PASS" if ok else "FAIL",family,event,"PLAYBACK="+str(eligible),
              "REASON="+r.get("SESSION_CONTINUITY","-"),"GUEST_OPS="+str(len(f.controls)),
              "AFTER_RETIRE="+str(len(f.surfaces)))
    print(f"SCOPED_MEDIA_RECORD_CONTINUITY {good}/{len(cases)}; FAKE_ADB_ONLY")
    if good!=len(cases):
        raise SystemExit(3)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[2])
    args=p.parse_args()
    G=runpy.run_path(str(args.project/"scripts/media-source/tv-ci-media.py"))
    if os.environ.get("RECORD_MATRIX_ONLY"):
        record_matrix(G)
        return
    if os.environ.get("BASELINE_SUBTITLE_ONLY"):
        subtitle_matrix(G)
        return
    cases=[
        ("NOMINAL",(),None,ALL,None,("VERIFIED","VERIFIED")),
        ("NEXT_TITLE_BEFORE_SELECT",("FULL","AUDIO"),("3",OTHER),("FULL","AUDIO"),"TITLE_CHANGED",
         ("ASSERTION_NOT_MET","NOT_RUN")),
        ("NEW_SAME_TITLE_AFTER_STOP",("FULL","AUDIO","ASELECT","AUDIO"),("1",TITLE),
         ("FULL","AUDIO","ASELECT","AUDIO"),"TERMINAL",("ASSERTION_NOT_MET","NOT_RUN")),
        ("TITLE_UNAVAILABLE_WINDOW",("FULL","AUDIO"),("3",None),("FULL","AUDIO"),"TITLE_UNAVAILABLE",
         ("ASSERTION_NOT_MET","NOT_RUN")),
        ("ERROR_AFTER_TEXT_READBACK",ALL[:-1],("7",TITLE),ALL[:-1],"TERMINAL",("VERIFIED","ASSERTION_NOT_MET")),
        ("STOPPED_BEFORE_FIRST_TRACK",("FULL",),("1",TITLE),("FULL",),"TERMINAL",("NOT_RUN","NOT_RUN")),
        ("TEMPORARY_BUFFERING",("FULL","AUDIO"),("6",TITLE),("FULL","AUDIO","ACLOSE")+TEXT,None,
         ("ASSERTION_NOT_MET","VERIFIED")),
        ("TEMPORARY_PAUSE",("FULL","AUDIO"),("2",TITLE),("FULL","AUDIO","ACLOSE")+TEXT,None,
         ("ASSERTION_NOT_MET","VERIFIED")),
    ]
    failed=[]
    for narrow in (False,True):
        for name,trigger,replacement,ops,reason,outcomes in cases:
            if narrow and not os.environ.get("BASELINE_SUBTITLE_ONLY"):
                trigger=tuple("TARM" if op=="TSELECT" else op for op in trigger)
                ops=tuple("TARM" if op=="TSELECT" else op for op in ops)
            result,f=run(G,narrow,trigger,replacement); r=f.receipt
            target = (True if narrow else None) if name=="NOMINAL" else False
            extra = ("AUDIO_SELECT","AUDIO_READBACK","TEXT_SELECT","TEXT_READBACK")
            per_step={
                "NOMINAL":("VERIFIED",)*4,
                "NEW_SAME_TITLE_AFTER_STOP":("VERIFIED","NOT_RUN","NOT_RUN","NOT_RUN"),
                "ERROR_AFTER_TEXT_READBACK":("VERIFIED",)*4,
                "TEMPORARY_BUFFERING":("NOT_RUN","NOT_RUN","VERIFIED","VERIFIED"),
                "TEMPORARY_PAUSE":("NOT_RUN","NOT_RUN","VERIFIED","VERIFIED"),
            }.get(name,("NOT_RUN",)*4)
            actual=(result,tuple(f.controls),r.get("SESSION_CONTINUITY"),(r["AUDIO"],r["TEXT"]),
                    tuple(r.get(k) for k in extra))
            want=(target,ops,reason,outcomes,per_step if narrow else (None,)*4)
            label="TRACK_ONLY" if narrow else "BROAD"
            equal=actual==want and not f.unowned
            if not equal:
                failed.append((label,name))
            print(label,name,"PASS" if equal else "FAIL",",".join(f.controls),
                  r.get("SESSION_CONTINUITY","-"),r["AUDIO"],r["TEXT"],r["SUBTITLE_CUE"],
                  "BEFORE_FRESH_READ="+(",".join(f.unowned) or "-"))
    print(f"REAL_SCOPED_MEDIA_CONTROL_CONTINUITY {16-len(failed)}/16; FAKE_ADB_ONLY")
    if failed:
        raise SystemExit(1)
    subtitle_matrix(G)
    record_matrix(G)

if __name__=="__main__":
    main()
