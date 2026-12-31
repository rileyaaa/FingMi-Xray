#!/usr/bin/env python3
"""Synthetic owned-log formatting only; no device or native startup proof."""
import ast,re,runpy
from pathlib import Path
root=Path(__file__).resolve().parents[2]
reference=root.parent/'reference593'
# CI uses the checkout already present for the host fixtures.
import sys
if len(sys.argv)>1:reference=Path(sys.argv[1])
fmt=runpy.run_path(str(reference/'scripts/xray-android-repro/native-crash-summary.py'))
package='org.fingmi.tv598bridgecontrol';fmt['classify'].__globals__['PACKAGE']=package
p=Path(__file__).with_name('android-bridge-control.py');node=next(n for n in ast.parse(p.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='crash_details')
scope={'re':re,'package':package,'crash_formatter':fmt}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(p),'exec'),scope)
def record(name=package,reason='unsupported syscall: 123'):
 lines=[fmt['BEGIN'],"ABI: 'x86'",'pid: 1234, tid: 1235, name: probe >>> '+name+' <<<','signal 6 (SIGABRT), code -6 (SI_TKILL), fault addr --------',"Abort message: '"+reason+"'",'#00 pc 00012345 /system/lib/libndk_translation.so']
 return ''.join('12-30 10:42:00.123 1234 1235 F DEBUG   : '+v+'\n' for v in lines)
check=scope['crash_details'];raw=record();prior='old log\n'
assert check('',raw)['abort_reason']=='unsupported syscall: 123'
assert check(prior,prior+raw)['native'][0]=='NATIVE_OWNED SIGABRT SI_TKILL'
assert 'native' not in check(None,raw)
assert 'native' not in check(prior,raw)
assert 'native' not in check('',record('other.app'))
assert 'native' not in check('',raw+raw)
assert 'abort_reason' not in check('',record(reason='http://private@example.invalid'))
assert 'abort_reason' not in check('',record(reason='x'*601))
assert 'abort_reason' not in check('',record(reason='line\nbreak'))
print('TV598_CONTROL_CRASH_FORMAT 9 PASS SYNTHETIC_ONLY')
