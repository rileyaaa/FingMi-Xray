#!/usr/bin/env python3
"""Exact current scoped HTTP/STRM/admission code with inherited no-socket tests.

Only checksum-locked public test dependencies are fetched. The Java contracts
use inert Call/Chain objects and synthetic locators; no media endpoint is opened.
"""
from pathlib import Path
import hashlib,os,subprocess,tempfile,urllib.request

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'tv/overrides'
classes=['com.fingmi593.tv.ScopedHttpRequestsContract','com.fingmi593.tv.ProtectedStrmContract',
         'com.fingmi593.tv.ProtectedStrmLoaderContract','com.fongmi.android.tv.playback.live.LiveSourceAdmissionContract']
paths=['app/src/leanback/java/com/fingmi593/tv/'+x+'.java' for x in ['ScopedHttpRequests','ProtectedStrmReader','ProtectedStrmLoader']]
paths+=['app/src/main/java/com/fongmi/android/tv/playback/live/LiveSourceAdmission.java',
        'tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java']
paths+=['tv-extension/src/test/java/'+x.replace('.','/')+'.java' for x in classes]
with tempfile.TemporaryDirectory(prefix='tv598-scoped-source-') as temp:
    folder=Path(temp);jars=[]
    for line in (ROOT/'scripts/tv598/epg-jars.lock').read_text().splitlines():
        pin,size,origin,path=line.split()
        if '/gson/' in path:continue
        assert origin=='central' and '..' not in path and not path.startswith('/')
        raw=urllib.request.urlopen('https://repo.maven.apache.org/maven2/'+path,timeout=30).read(int(size)+1)
        assert len(raw)==int(size) and hashlib.sha256(raw).hexdigest()==pin
        dest=folder/Path(path).name;dest.write_bytes(raw);jars.append(str(dest))
    cp=os.pathsep.join(jars);out=folder/'classes';out.mkdir()
    subprocess.run(['javac','--release','17','-proc:none','-encoding','UTF-8','-cp',cp,'-d',str(out),*[str(SOURCE/p) for p in paths]],check=True,timeout=40)
    for name in classes:
        subprocess.run(['java','-cp',str(out)+os.pathsep+cp,name],check=True,timeout=30)
print('TV598_SCOPED_SOURCES_HOST_ONLY_NO_MEDIA_SOCKETS')
