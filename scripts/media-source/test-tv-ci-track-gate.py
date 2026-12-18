"""Observe real runner first-boundary selection and only publish finite probe codes."""
from itertools import permutations
from pathlib import Path
import runpy
from types import SimpleNamespace

M=runpy.run_path(str(Path(__file__).with_name('tv-ci-media.py')))
parse=M['parse_control_output']
track=M['track_flow']

def signal(ok=False, marks=(), rc=0, tail=''):
    return SimpleNamespace(returncode=rc, stdout=''.join('INSTRUMENTATION_STATUS: probe='+m+'\r\nINSTRUMENTATION_STATUS_CODE: 1\r\n' for m in marks)
        +f'INSTRUMENTATION_RESULT: signal={"WITNESSED" if ok else "NO_MATCH"}\r\n'
        +f'INSTRUMENTATION_CODE: {-1 if ok else 0}\r\n'+tail)

checks=[('AUDIO',signal(True,('TRACK_CHIP_CLICKED',)),True,'VERIFIED'),
        ('TEXT',signal(False,('TRACK_PRESS_UNSAFE',)),False,'TRACK_PRESS_UNSAFE'),
        ('TEXT',signal(False,('TRACK_DEADLINE_WAIT',)),False,'TRACK_DEADLINE_WAIT'),
        ('TEXT',signal(False,('TRACK_STRIP_SCROLL_REFUSED',)),False,'TRACK_STRIP_SCROLL_REFUSED'),
        ('AUDIO',signal(False,('TRACK_SCROLL_UNCONFIRMED',)),False,'TRACK_SCROLL_UNCONFIRMED'),
        ('AUDIO',signal(False,('not-safe-https://synthetic.invalid/never-print',)),False,'PROTOCOL'),
        ('TEXT',signal(False,('TRACK_PRESS_UNSAFE','TRACK_NO_TARGET')),False,'PROTOCOL'),
        ('AUDIO',signal(True,('TRACK_PRESS_UNSAFE',)),False,'PROTOCOL'),
        ('TEXT',signal(False,('TRACK_CHIP_CLICKED',)),False,'PROTOCOL'),
        ('ASELECT',signal(),False,'NO_MATCH'),
        ('ASELECT',signal(True),True,'VERIFIED'),
        ('ACHECK',signal(True,rc=2),False,'COMMAND_FAILED'),
        ('TCHECK',signal(True,tail='INSTRUMENTATION_RESULT: signal=WITNESSED\n'),False,'PROTOCOL'),
        ('TCHECK',signal(True,tail='INSTRUMENTATION_CODE: -1\n'),False,'PROTOCOL'),
        ('TCHECK',signal(True,tail='X'*16385),False,'PROTOCOL'),
        ('FULL',signal(True,('TRACK_CHIP_CLICKED',)),False,'PROTOCOL')]
checks.extend([
    ('LNAV',signal(True,('LIVE_NAV_READY',)),True,'VERIFIED'),
    ('LNAV',signal(True),False,'PROTOCOL'),
    ('LNAV',signal(False,('LIVE_NAV_READY',)),False,'PROTOCOL'),
    ('LNAV',signal(False,('LIVE_NAV_KEY_REFUSED',)),False,'LIVE_NAV_KEY_REFUSED'),
    ('LNAV',signal(True,('TRACK_CHIP_CLICKED',)),False,'PROTOCOL'),
    ('CUEEMPTY',signal(True,('LIVE_NAV_READY',)),False,'PROTOCOL'),
])
for mode,raw,okay,reason in checks:
    got=parse(mode,raw); assert (bool(got),got.reason)==(okay,reason), (mode,reason,got)
print(f'TRACK_GATE_PROTOCOL {len(checks)}/{len(checks)}; unknown/multiple/unsafe and inconsistent status refused')

# Android 11 raw Mode emits an ordered probe status pair before finish.
P="INSTRUMENTATION_STATUS: probe=TRACK_CHIP_CLICKED\n"
S="INSTRUMENTATION_STATUS_CODE: 1\n"
R="INSTRUMENTATION_RESULT: signal=WITNESSED\n"
C="INSTRUMENTATION_CODE: -1\n"
wire_checks=0
for mode in ("AUDIO","TEXT"):
    for order in permutations((P,S,R,C)):
        expected=order==(P,S,R,C)
        got=parse(mode,SimpleNamespace(returncode=0,stdout="".join(order)))
        assert (bool(got),got.reason)==(expected,"VERIFIED" if expected else "PROTOCOL"), (mode,order,got)
        wire_checks+=1
    for wire in (R+C,P+R+C,S+R+C,P+S.replace("1","0")+R+C,P+S+S+R+C,
                 P+S+P+S+R+C,P.replace("probe=","unknown=")+S+R+C,
                 P+S+R+C+"INSTRUMENTATION_STATUS: unrelated=true\n",
                 P+S+"INSTRUMENTATION_RESULT: shortMsg=Process crashed.\n"+R+C,
                 P+S+R+"INSTRUMENTATION_RESULT: stream=Something else\n"+C,
                 P+S+"INSTRUMENTATION_RESULT: shortMsg=Reported\r crash\n"+R+C,
                 P+S+R+C+"INSTRUMENTATION_FAILED: Unexpected termination\n",
                 P+S+R+C+"onError: commandError=false message=Instrumentation failed\n",
                 P+S+R.replace("WITNESSED","NO_MATCH")+C.replace("-1","0")):
        got=parse(mode,SimpleNamespace(returncode=0,stdout=wire))
        assert not got and got.reason=="PROTOCOL",(mode,wire,got)
        wire_checks+=1
for mode in ("FULL","ASELECT","ACHECK","TSELECT","TCHECK"):
    for wire,expected in ((R+C,True),("adb: harmless setup banner\n"+R+C,True),
                          (P+S+R+C,False),(R+"INSTRUMENTATION_RESULT: shortMsg=Process crashed.\n"+C,False),
                          (R+C+"onError: commandError=true message=Instrumentation failed\n",False)):
        got=parse(mode,SimpleNamespace(returncode=0,stdout=wire))
        assert (bool(got),got.reason)==(expected,"VERIFIED" if expected else "PROTOCOL"),(mode,got)
        wire_checks+=1
for mode in ("ACLOSE","TCLOSE"):
    refuse="TRACK_CLOSE_UNCONFIRMED"
    witness="TRACK_CLOSE_WITNESSED"
    for ok, marks, expected in ((True,(),"PROTOCOL"),(True,(witness,),"VERIFIED"),
                                (True,(refuse,),"PROTOCOL"),(False,(refuse,),refuse),
                                (False,(witness,),"PROTOCOL"),(False,("TRACK_CHIP_CLICKED",),"PROTOCOL"),
                                (False,("TRACK_CLOSE_PRIVATE_DATA",),"PROTOCOL")):
        got=parse(mode,signal(ok,marks))
        assert (bool(got),got.reason)==(expected=="VERIFIED",expected),(mode,got)
        wire_checks+=1
print(f'TRACK_WIRE_BOUNDARY {wire_checks}/{wire_checks}; only ordered Android status + finish counts for track opening')
owned_mode="OWNED_FULLSCREEN"
owned_ready="OWNED_FULLSCREEN_READY"
owned_wire=(
    (owned_mode,signal(True,(owned_ready,)),True,"VERIFIED"),
    (owned_mode,signal(True),False,"PROTOCOL"),
    (owned_mode,signal(False),False,"NO_MATCH"),
    (owned_mode,signal(False,(owned_ready,)),False,"PROTOCOL"),
    (owned_mode,signal(True,(owned_ready,owned_ready)),False,"PROTOCOL"),
    (owned_mode,signal(True,("LIVE_NAV_READY",)),False,"PROTOCOL"),
    ("FULL",signal(True,(owned_ready,)),False,"PROTOCOL"),
    (owned_mode,signal(True,(owned_ready,),tail="INSTRUMENTATION_RESULT: shortMsg=Process crashed.\n"),False,"PROTOCOL"),
    (owned_mode,signal(False,("OWNED_FULLSCREEN_CHANGED",)),False,"OWNED_FULLSCREEN_CHANGED"),
    (owned_mode,signal(False,("OWNED_FULLSCREEN_NOT_READY",)),False,"OWNED_FULLSCREEN_NOT_READY"),
    (owned_mode,signal(False,("OWNED_FULLSCREEN_UNAVAILABLE",)),False,"OWNED_FULLSCREEN_UNAVAILABLE"),
    (owned_mode,signal(False,("OWNED_FULLSCREEN_UNEXPECTED_DATA",)),False,"PROTOCOL"),
)
for mode,raw,okay,reason in owned_wire:
    got=parse(mode,raw)
    assert (bool(got),got.reason)==(okay,reason),(mode,got,reason)
print(f"OWNED_FULLSCREEN_WIRE {len(owned_wire)}/{len(owned_wire)}; absent/malformed witness is never success")


exit_ready="LIVE_EXIT_READY"
exit_signal="LIVE_EXIT_CLEAR"
exit_cases=(
    (signal(True,(exit_signal,)),True,"VERIFIED"),
    (signal(True,(exit_signal,exit_signal)),False,"PROTOCOL"),
    (signal(True),False,"PROTOCOL"),
    (signal(True,(owned_ready,)),False,"PROTOCOL"),
    (signal(False,("LIVE_EXIT_NOT_READY",)),False,"LIVE_EXIT_NOT_READY"),
    (signal(False,("LIVE_EXIT_UNAVAILABLE",)),False,"LIVE_EXIT_UNAVAILABLE"),
    (signal(False,("LIVE_EXIT_PRIVATE_DATA",)),False,"PROTOCOL"),
)
for raw,ok,reason in exit_cases:
    got=parse(exit_ready,raw)
    assert (bool(got),got.reason)==(ok,reason),(exit_ready,ok,reason,got)
print(f"LIVE_EXIT_WIRE {len(exit_cases)}/{len(exit_cases)}; fixed no-input witness only")

# New VOD readback returns one fixed attestation, never arbitrary UI or old
# receipt fields. Check canonical mapped values and reject structural forgeries.
vod="VOD_DETAIL"
shape="430,25,780,75/0,400,1920,450/0,470,1920,520/20,479,110,511/135,479,180,511/20,408,255,439/270,408,505,439/520,408,755,439"
head="VOD_DETAIL_READY;17;123;R;"
good=head+"video,O,20,25,410,244;"+shape
vod_wire=0
for focus,expected in (
    ("video,O,20,25,410,244",("video","",(20,25,410,244))),
    ("N",None),
    ("flag,O,20,352,130,377",("flag","",(20,352,130,377))),
    ("quality,O,20,352,130,377",("quality","",(20,352,130,377))),
    ("part,O,20,540,130,577",("part","",(20,540,130,577))),
    ("quick,O,20,540,130,577",("quick","",(20,540,130,577))),
    ("episode,E2,270,408,505,439",("episode","Atlas Episode Two",(270,408,505,439))),
    ("array,R,135,479,180,511",("array","→",(135,479,180,511))),
    ("array,S,20,479,110,511",("array","倒序",(20,479,110,511))),
    ("array,G,210,479,270,511",("array","1-3",(210,479,270,511))),
):
    got=parse(vod,signal(True,(head+focus+";"+shape,)))
    assert got and got.reason=="VERIFIED" and got.detail.focus==expected and got.detail.window==17
    assert got.detail.order==M["DETAIL_EPISODES"] and got.detail.direction=="→" and len(got.detail.shape)==8
    vod_wire+=1
reverse=head.replace("123;R","321;L")+"episode,E3,20,408,255,439;"+shape
got=parse(vod,signal(True,(reverse,)))
assert got and got.detail.order==tuple(reversed(M["DETAIL_EPISODES"])) and got.detail.direction=="←"
assert got.detail.focus==("episode","Atlas Episode Three",(20,408,255,439))
vod_wire+=1
for reason in M["DETAIL_REFUSALS"]:
    got=parse(vod,signal(False,(reason,)))
    assert not got and got.detail is None and got.reason==reason
    vod_wire+=1
for mark in (good.replace("17;","0;"),good.replace("17;","017;"),good.replace("17;","2147483648;"),
             good.replace("123;","112;"),good.replace("123;","1230;"),good.replace(";R;",";RIGHT;"),
             good.replace("video,O,","unknown,O,"),good.replace("video,O,","video,S,"),
             good.replace("410,244","410,401"),good.replace("410,244","4097,244"),
             good.replace("410,244","-1,244"),good.replace("video,O,20","video,O,020"),
             good.replace("video,O,20,25,410,244","episode,E1,270,408,505,439"),
             good.replace("video,O,20,25,410,244","array,L,135,479,180,511"),
             good.replace("video,O,20,25,410,244","array,S,135,479,180,511"),
             good.replace("video,O,20,25,410,244","array,O,135,420,180,451"),
             good.replace("135,479,180,511","50,479,180,511"),
             good.replace("270,408,505,439","200,408,505,439"),
             good.replace("270,408,505,439","270,488,505,510"),
             good.replace("/520,408,755,439",""),good+"/0,0,100,100",good+";",
             good.replace("video,O","video,https://private.fixture.invalid/token"),
             good.replace("video,O","video,O\nINSTRUMENTATION_STATUS: probe=OTHER")):
    got=parse(vod,signal(True,(mark,)))
    assert not got and got.reason=="PROTOCOL" and got.detail is None
    vod_wire+=1
for mode,wire in [
    (vod,signal(True)),(vod,signal(False)),(vod,signal(False,(good,))),
    (vod,signal(True,("VOD_DETAIL_NOT_READY",))),(vod,signal(True,(good,good))),
    (vod,signal(True,(good,),tail="INSTRUMENTATION_RESULT: shortMsg=Process crashed.\n")),
    (vod,signal(True,(good,),tail="unparsed runtime data\n")),
    (vod,signal(True,(good,),tail="X"*1025)),("FULL",signal(True,(good,))),
]:
    got=parse(mode,wire)
    assert not got and got.reason=="PROTOCOL" and getattr(got,"detail",None) is None
    vod_wire+=1
assert parse(vod,signal(True,(good,),rc=1)).reason=="COMMAND_FAILED"
vod_wire+=1
print(f"VOD_DETAIL_WIRE {vod_wire}/{vod_wire}; only fixed verdicts, known rows/order, exact geometry and owner")


flow_checks=0
for detailed in (False,True):
    for label in ('AUDIO','TEXT'):
        sel, check = ('ASELECT','ACHECK') if label=='AUDIO' else ('TSELECT','TCHECK')
        close='ACLOSE' if label=='AUDIO' else 'TCLOSE'
        full=[label,sel,label,check,close]
        for fail_idx, expected_calls, reads, expected in [
                (-1,full,5,('COMPLETE','VERIFIED')),
                (0,[label],1,('OPEN','TRACK_NO_TARGET')),
                (1,[label,sel,close],3,('SELECT','NO_MATCH')),
                (2,[label,sel,label,close],4,('REOPEN','TRACK_NO_TARGET')),
                (3,full,5,('READBACK','NO_MATCH')),
                (4,full,5,('CLOSE','NO_MATCH')),
                (5,full[:-1],5,('CLOSE','TARGET_CHANGED')),
                (6,[label,sel],3,('SELECT','NO_MATCH')),
                (7,[],1,('OPEN','TARGET_CHANGED')),
                (8,[label,sel,label],5,('READBACK','TARGET_CHANGED'))]:
            calls=[]; curr=[]
            def controls(mode):
                i=len(calls);calls.append(mode)
                fail=i==fail_idx or (i==1 and fail_idx==6)
                probes=(('TRACK_NO_TARGET' if fail else 'TRACK_CHIP_CLICKED'),) if mode==label else ()
                if mode==close and not fail:probes=('TRACK_CLOSE_WITNESSED',)
                return parse(mode,signal(not fail,probes))
            def current():
                curr.append(True)
                return not (fail_idx==7 or (fail_idx==5 and len(calls)==4)
                            or (fail_idx==6 and len(calls)==2) or (fail_idx==8 and len(calls)==3))
            steps={} if detailed else None
            ok, boundary=track(controls,current,label,observed=steps)
            assert ok==(fail_idx==-1) and boundary==expected and calls==expected_calls, (label,fail_idx,ok,boundary,calls)
            assert len(curr)==reads, (label,fail_idx,curr)
            if fail_idx==8 and detailed:
                assert steps=={"SELECT":"VERIFIED"},steps
            flow_checks+=1
print(f'TRACK_GATE_FLOW {flow_checks}/{flow_checks}; both receipt scopes need fresh target, preserve first refusal and safe close')
