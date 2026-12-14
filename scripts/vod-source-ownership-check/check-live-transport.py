# SPDX-License-Identifier: GPL-3.0-only
"""Real TV transport and service control flow, inert Binder / loopback / Go doubles.
The host JVM has no socket access. Use the three previously locked HTTP jars only.
"""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

here=Path(__file__).resolve().parent
root=here.parents[1]
tv=root/"app/src/leanback/java/com/fingmi593/tv"
policy=root/"tv-extension/src/main/java/com/fingmi593/policy"
http=Path(sys.argv[1]).resolve(strict=True)
java=shutil.which("java") if len(sys.argv)==2 else sys.argv[2]
lock=root/"scripts/media-source/app-dlna.lock"
jars=[]
for line in lock.read_text().splitlines():
    if line.startswith("#") or not line.strip(): continue
    digest,name,url=line.split()
    if name.startswith(("okhttp-jvm-","okio-jvm-","kotlin-stdlib-")):
        path=http/name
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest: raise ValueError(name)
        jars.append(str(path))
if len(jars)!=3: raise ValueError("HTTP runtime closure")


def area(text,begin,end=None):
    start=text.index(begin)
    return text[start:] if end is None else text[start:text.index(end,start)]


pipe=(tv/"TvPlaybackPipe.java").read_text()
service=(tv/"TvXrayService.java").read_text()
store=(tv/"TvXrayStore.java").read_text()
# Retain the complete service implementation, Store's real cross-thread epoch
# and the exact binder, installation and teardown path of the application.
projection="static "+area(pipe,"public final class TvPlaybackPipe","    public void clearManualSelection()")
projection+=area(pipe,"    public void open(","    @FunctionalInterface public interface PointerResult")
projection+=area(pipe,"    public void cancelHeldPointer()","    public void resolveHeldPointer(")
projection+=area(pipe,"    public void stop()")
projection+="\nstatic "+area(service,"public final class TvXrayService")
projection+="\nstatic final class TvXrayStore {\n"
projection+=area(store,"    private static final Object MEDIA_LOCK","    // The next edit")
projection+=area(store,"    enum State","    TvXrayStore(Context c)")
projection+="""
    TvXrayStore(Activity host) {}
    static Value value=new Value("inert","","","",true,false,false);
    Read read(){return new Read(State.READY,value);}
}
"""
src=(here/"TransportHandoff.java").read_text().replace("// Insert production methods here.",projection)
guard=root/"scripts/mpv-surface-probe/progressive-host-no-inet.py"
host=[sys.executable,"-I",guard,java]
with tempfile.TemporaryDirectory() as tmp:
    test=Path(tmp)/"TransportHandoff.java"
    test.write_text(src)
    cp=os.pathsep.join(jars)
    subprocess.run([*host,"-m","jdk.compiler/com.sun.tools.javac.Main","-proc:none","-source","17","-target","17","-Xlint:-options","-d",tmp,"-cp",cp,
                    policy/"PlaybackOwnership.java",policy/"TransportEpoch.java",policy/"RemoteMediaAddress.java",
                    tv/"ScopedHttpRequests.java",test],check=True)
    subprocess.run([*host,"-cp",tmp+os.pathsep+cp,"com.fingmi593.tv.TransportHandoff"],check=True)
