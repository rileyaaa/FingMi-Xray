#!/usr/bin/env python3
"""Pixel and source-route guards only; not subtitle/Android acceptance."""
from pathlib import Path
import ast,runpy
p=Path(__file__).with_name('android-subtitle-resume-ui.py');s=runpy.run_path(str(p));a=bytes(1280*720*3)
b=bytearray(a);b[500*1280*3:500*1280*3+1500]=b'\xff'*1500
assert s['pixel_delta'](a,a)=={'top_bytes':0,'cue_bytes':0}
assert s['pixel_delta'](a,bytes(b))=={'top_bytes':0,'cue_bytes':1500}
b=bytearray(a);b[150*1280*3:150*1280*3+1500]=b'\xff'*1500
assert s['pixel_delta'](a,bytes(b))=={'top_bytes':1500,'cue_bytes':0}
for left,right in ((a,b''),(b'',a)):
 try:s['pixel_delta'](left,right)
 except AssertionError:pass
 else:raise AssertionError('dimension guard')
source=p.read_text();ast.parse(source)
assert "enabled,pos=capture" in source and source.index('enabled,pos=capture')<source.index("items=S['open_sheet']")
assert "pos+2000" in source and "'MEDIA_PLAY'" in source and "'MEDIA_PAUSE'" in source
assert 'jdwp' not in source and 'invokeMethod' not in source and 'setValue' not in source
driver=Path(__file__).with_name('MenuAutomation.java').read_text()
assert 'SystemClock.uptimeMillis()+2000' in driver and 'PRODUCT.contentEquals(n.getPackageName())' in driver
assert 'if(action()==null)' in driver and 'r.width()<600' in driver and 'r.height()<180' in driver
print('TV598_SHORT_CUE_DRIVER 10 guards PASS; not Android acceptance')
