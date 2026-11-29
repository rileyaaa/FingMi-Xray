# SPDX-License-Identifier: GPL-3.0-only
"""Compile actual projected sources against isolated host API fixtures."""
import hashlib
from pathlib import Path
import os
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MPV = 'androidx/media3/mpvplayer/'
FILES = {
    MPV+'nativebridge/MpvClient.java': (0,'300fd2868a5741adacc51b67054e64cc8a2f9ccc'),
    MPV+'nativebridge/MpvFileEventOwner.java': (0,'ca148ee3456ae13fe6ce3a3369b5446d70f65582'),
    MPV+'nativebridge/MpvCommandDispatcher.java': (0,'f54d51d8a7091ec1014ee08ca3b1add2d86dbb30'),
    MPV+'media/MpvMediaLoader.java': (0,'067fb324cd8812a9b53b50152a6461950576d8bf'),
    MPV+'media/MpvDiscStream.java': (0,'f4a681bf2a2e02ea74cd5a1af52305b8bab4640b'),
    'androidx/media3/datasource/ProgressiveIsoCache.java': (1,'41db45a9b1b0a675d227d42f1f6c52a54f02e01f'),
    'androidx/media3/common/VideoGeometry.java': (2,'56db257a2ae4753ffab2676c6729f3a9cf382383'),
}
CURSOR = MPV+'media/MpvDiscStream.java'
CLIENT = MPV+'nativebridge/MpvClient.java'
MUTANTS = [
    ('namespace', CURSOR, 'return ProgressiveIsoCache.createSectorDataSource(factory, source);', 'return factory.createDataSource();', 'length probe uses isolated ISO namespace'),
    ('unregister', CURSOR, 'MPVLib.unregisterStream(key);', '// omit unregister', 'old registration removed on same URL replacement'),
    ('retire-cursors', CURSOR, 'for (Cursor cursor : cursors) cursor.cancel();', '// omit cancellation', 'retired live cursors unusable'),
    ('false-eof', CURSOR, 'windowStart = -1;\n        windowLength = 0;\n        return -1;', 'windowStart = -1;\n        windowLength = 0;\n        return 0;', 'premature EOF is error'),
    ('terminal', CLIENT, 'if (fileEvents.isCurrentRequest(requestId) && !fileEvents.hasActiveRequest()) {\n      retireDiscStream();', 'if (fileEvents.isCurrentRequest(requestId) && !fileEvents.hasActiveRequest()) {', 'terminal current END retires lease'),
    ('late-open', CURSOR, 'return !cancelled && length > 0;', 'return length > 0;', 'late open revoked and closed'),
    ('reentrant', CLIENT, 'if (fileEvents.isCurrentRequest(requestId) && !fileEvents.hasActiveRequest()) {', 'if (!fileEvents.isCurrentRequest(requestId) || !fileEvents.hasActiveRequest()) {', 'reentrant terminal callback cannot revoke successor'),
]

def require(ok, message):
    if not ok: raise RuntimeError(message)

def run(roots):
    sources = {}
    for name,(index,oid) in FILES.items():
        data=(roots[index]/name).read_bytes()
        require(hashlib.sha1(b'blob %d\0'%len(data)+data).hexdigest()==oid,'source drift: '+name)
        sources[name]=data.decode('utf-8')
    stubs=runpy.run_path(str(HERE/'fixture.py'))['stubs'](HERE)
    require(not set(stubs)&set(sources),'fixture overlaps production')
    env=dict(os.environ,LC_ALL='C.UTF-8')
    for k in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS','CLASSPATH'): env.pop(k,None)
    with tempfile.TemporaryDirectory(prefix='mpv-disc-contract-') as tmp:
        root=Path(tmp)
        for case in [None]+MUTANTS:
            name=case[0] if case else 'baseline'
            tree=root/name/'src'; classes=root/name/'classes'; classes.mkdir(parents=True)
            values={**stubs,**sources}
            if case:
                _,path,old,new,_=case
                require(values[path].count(old)==1,'mutant anchor: '+name)
                values[path]=values[path].replace(old,new,1)
            for path,value in values.items():
                p=tree/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value,encoding='utf-8')
            subprocess.run(['javac','--release','8','-encoding','UTF-8','-Xlint:all,-options','-Werror','-d',str(classes),*map(str,sorted(tree.rglob('*.java'))),str(HERE/'DiscStreamContract.java')],env=env,check=True,timeout=45)
            result=subprocess.run(['java','-cp',str(classes),MPV.replace('/','.')+'nativebridge.DiscStreamContract'],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
            if case:
                require(result.returncode!=0 and 'java.lang.AssertionError: '+case[-1] in result.stdout,'unexpected negative '+name+'\n'+result.stdout)
                print('PASS_MPV_DISC_NEGATIVE '+name+' : '+case[-1],flush=True)
            else:
                require(result.returncode==0 and result.stdout.strip()=='PASS_MPV_DISC_STREAM checks=83',result.stdout)
                print(result.stdout.strip(),flush=True)
                family=classes/MPV/'media'
                require({p.name for p in family.glob('MpvDiscStream*.class')}=={'MpvDiscStream.class','MpvDiscStream$Cursor.class','MpvDiscStream$1.class'},'cursor family inventory')
    print('PASS_MPV_DISC_CONTRACT_END_TO_END 83 7',flush=True)

if __name__=='__main__':
    require(len(sys.argv)==4,'usage: local-contract.py MPV_JAVA DATASOURCE_JAVA COMMON_JAVA')
    run([Path(p).resolve(strict=True) for p in sys.argv[1:]])
