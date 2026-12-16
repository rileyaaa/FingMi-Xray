"""Observe real runner first-boundary selection and only publish finite probe codes."""
from pathlib import Path
import runpy
from types import SimpleNamespace

M=runpy.run_path(str(Path(__file__).with_name('tv-ci-media.py')))
parse=M['parse_control_output']
track=M['track_flow']

def signal(ok=False, marks=(), rc=0, tail=''):
    return SimpleNamespace(returncode=rc, stdout=''.join('INSTRUMENTATION_STATUS: probe='+m+'\r\n' for m in marks)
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
for mode,raw,okay,reason in checks:
    got=parse(mode,raw); assert (bool(got),got.reason)==(okay,reason), (mode,reason,got)
print(f'TRACK_GATE_PROTOCOL {len(checks)}/{len(checks)}; unknown/multiple/unsafe and inconsistent status refused')

for label in ('AUDIO','TEXT'):
    sel, check = ('ASELECT','ACHECK') if label=='AUDIO' else ('TSELECT','TCHECK')
    full=[label,sel,label,check,'CLOSE']
    for fail_idx, expected_calls, expected in [
            (-1,full,('COMPLETE','VERIFIED')),
            (0,[label],('OPEN','TRACK_NO_TARGET')),
            (1,[label,sel,'CLOSE'],('SELECT','NO_MATCH')),
            (2,[label,sel,label,'CLOSE'],('REOPEN','TRACK_NO_TARGET')),
            (3,full,('READBACK','NO_MATCH')),
            (4,full,('CLOSE','NO_MATCH')),
            (5,full[:-1],('CLOSE','TARGET_CHANGED')),
            (6,[label,sel],('SELECT','NO_MATCH'))]:
        calls=[]; curr=[]
        def controls(mode):
            i=len(calls);calls.append(mode)
            fail=i==fail_idx or (i==1 and fail_idx==6)
            probes=('TRACK_NO_TARGET',) if fail and mode==label else ()
            return parse(mode,signal(not fail,probes))
        def current():
            curr.append(True);return fail_idx not in (5,6)
        ok, boundary=track(controls,current,label)
        assert ok==(fail_idx==-1) and boundary==expected and calls==expected_calls, (label,fail_idx,ok,boundary,calls)
        assert len(curr)==(0 if fail_idx==0 else 1), (label,fail_idx,curr)
print('TRACK_GATE_FLOW 16/16; preserves action order, first failure, title and existing close gate; no real ADB')
