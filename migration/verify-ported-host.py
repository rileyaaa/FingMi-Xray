#!/usr/bin/env python3
"""Run historical reviewed Live and #114 metadata regressions on the current port."""
import ast
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def fixed(root,path,expected):
    p=root/path
    if not p.is_file() or p.is_symlink() or blob(p.read_bytes())!=expected:
        raise RuntimeError('reviewed host input drift: '+path)
    return p

def main():
    if len(sys.argv)!=3:
        raise RuntimeError('usage: verify-ported-host.py <candidate> <scratch-parent>')
    src,scratch=[Path(x).resolve() for x in sys.argv[1:]]
    prefix='migration/host-regression/'
    live_test=fixed(src,prefix+'test-upstream-live-host.py','bb5803aea6e5e45efeb32baca4046fcc7a89f16e')
    helper=fixed(src,prefix+'metadata_114_jvm.py','6b68b17760a2111c49ece9e8b77507aa86aa1dc9')
    fixture_file=fixed(src,prefix+'patched-test.py','509c248336fa6ebc498d0fed10752751d85f53b9')
    subprocess.run([sys.executable,str(live_test),'--candidate',str(src)],check=True,timeout=180)
    base='app/src/main/java/com/fongmi/android/tv/'
    inputs={}
    for path,sha in {
        'api/LiveApi.java':'b22eb5e770fc36107d94c7b18400deea757c8792',
        'api/parser/EpgParser.java':'10da8a80d0baaa57cdaae3da70d8a32cf8f49726',
        'model/LiveViewModel.java':'6fc6cc0cc614165de8f8eeda2fce10b07bbd1c67',
        'playback/vod/VodPlaybackHost.java':'f38a1296bd9d8da196d5c27fce737385a7f7fae3',
        'playback/vod/VodPlaybackController.java':'28fb39ff54d2d1679a504a640b4b35df4b6a1c74',
        'playback/vod/VodPlaybackMedia.java':'833f774470b9ffc41991303abeca4ba7db659f51',
        'bean/Channel.java':'0359a173571ddd4a3784f06d35c6810ee67aa0b3',
        'bean/Epg.java':'d63ccb03bacb11aba7ef0817f6297d8f0f1494ca',
        'bean/EpgData.java':'57716b5bbf38da67cdeb0ee29155da5fade1b948',
    }.items():
        inputs[path]=fixed(src,base+path,sha).read_text(encoding='utf-8')
    # Read only the reviewed fixture literal; never execute its old launcher.
    nodes=[n.value for n in ast.parse(fixture_file.read_text(encoding='utf-8')).body
           if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FIXTURE' for t in n.targets)]
    if len(nodes)!=1:
        raise RuntimeError('reviewed metadata fixture identity')
    fixture=ast.literal_eval(nodes[0])
    if not isinstance(fixture,str) or blob(fixture.encode())!='544783845b4fd8925ea8923937f48301e7948c7e':
        raise RuntimeError('metadata fixture bytes drift')
    h=runpy.run_path(str(helper))
    java=h['render'](fixture,inputs['api/LiveApi.java'],inputs['api/parser/EpgParser.java'],
        inputs['model/LiveViewModel.java'],h['methods'](inputs['playback/vod/VodPlaybackMedia.java'],
         ('public static int searchDanmaku(OkHttpClient client','public static void searchDanmaku(Result result')),
        inputs['bean/Epg.java'],inputs['bean/EpgData.java'],
        h['methods'](inputs['bean/Channel.java'],h['CHANNEL_SIGS']))
    with tempfile.TemporaryDirectory(prefix='fingmi-reviewed-host-',dir=scratch) as tmp:
        h['run'](java,Path(tmp),True)
    print('PASS_CURRENT_PORT_LIVE_METADATA_VOD_JVM_ONLY_BOUNDARY_DOUBLES_NO_ANDROID_DEVICE',flush=True)

if __name__=='__main__':
    main()
