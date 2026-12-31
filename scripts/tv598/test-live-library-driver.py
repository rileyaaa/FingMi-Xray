#!/usr/bin/env python3
from pathlib import Path
import runpy,xml.etree.ElementTree as E
D=runpy.run_path(str(Path(__file__).with_name('android-live-library-ui.py')));P='test.package';count=0
base=f'<node package="{P}" resource-id="{P}:id/channel"><node package="{P}" clickable="true" focusable="true" enabled="true" bounds="[100,100][400,160]"><node resource-id="{P}:id/number" text="202"/></node></node>'
def yes(x):
 global count
 assert x;count+=1
n=E.fromstring(base);r=D['rows'](list(n.iter()),P,'channel');yes(len(r)==1 and r[0]['name']=='' and r[0]['number']=='202')
for k,v in [('enabled','false'),('clickable','false'),('focusable','false'),('package','other'),('bounds','[100,100][400,800]')]:
 m=E.fromstring(base);m[0].set(k,v);yes(D['rows'](list(m.iter()),P,'channel')==[])
yes(D['rows'](list(n.iter()),P,'group') is None)
yes(D['rows']([n,n],P,'channel') is None)
f=D['fixture']('http://127.0.0.1:1234',b'owned test picture/tone');text=f['/live.m3u'].decode();yes(text.count('#EXTINF:')==5 and text.count('group-title="Keep"')==1);yes(all('tvg-chno="'+str(x)+'"' in text for x in range(200,205)));yes(text.count('group-title="Anonymous"')==2 and '/anon2.mp4' in f and '/anon3.mp4' in f)
source=Path(__file__).with_name('android-live-library-ui.py').read_text();yes("org.fingmi.tv598liveautomation/.LiveLibraryAutomation" in source);yes("INSTRUMENTATION_CODE: 0" in source)
java=Path(__file__).with_name('LiveLibraryAutomation.java').read_text()
yes('extends Instrumentation' in java and 'getRootInActiveWindow' in java and 'injectInputEvent' in java)
yes('1200' in java and 'NOT_WITNESSED' in java and 'isFocused()' in java)
yes('Class.forName' not in java and 'setAccessible' not in java and 'Socket' not in java)
build=Path(__file__).with_name('build-live-library-automation.py').read_text()
yes('android:targetPackage="org.fingmi.tv598liveautomation"' in build and '<uses-permission' not in build)
runner=Path(__file__).with_name('android-vod-playback.py').read_text()
yes('LIVE_DRIVER_IDENTITY' in runner and 'live_driver_cleanup' in runner)
print('TV598_LIVE_LIBRARY_DRIVER',count,'UI/fixture guards only, not Android acceptance')
