# SPDX-License-Identifier: GPL-3.0-only
"""Real TV transport and service control flow, inert Binder / loopback / Go doubles.
The host JVM has no socket access. Use the three previously locked HTTP jars only.
"""
from pathlib import Path
import hashlib
import os
import re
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
projection+=area(pipe,"    public void park(","    // Main-thread production seam")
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
def method(code,name):
    text = re.search(r"(?ms)^    (?=\S)(?:(?:public|protected|private) )?[^\n]+? " + name + r"\(.*?^    \}",code)
    if not text: raise ValueError(name)
    return text.group(0)

base=root/"app/src/main/java/com/fongmi/android/tv"
ui=root/"app/src/leanback/java/com/fongmi/android/tv/ui/activity"
timeshift=(base/"player/TimeshiftPlayback.java").read_text()
projection+="\nstatic class Shift extends FakeShift {\n"
for k in ("park","restoreParked","cancel","onSourceRestart"):
    projection+=method(timeshift,k)+"\n"
projection+="\n}"
player=(base/"player/PlayerManager.java").read_text()
activity=(base/"ui/activity/PlaybackActivity.java").read_text()
projection+="\nstatic final class Manager extends FakeManager {\n"+method(player,"parkScopedMedia")+"\n}"
projection+="\nclass Screen extends FakeScreen {\n"
projection+=area(activity,"    private record PlaybackResume(","    private void releaseController()")
projection+="PlaybackResume pendingResume;\n"
for k in ("pausePlayback","canResume","parkScopedPlayback","isNativePlaybackCurrent","isPlaybackCurrent","shouldPausePlayback","onStop"):
    projection+=method(activity,k)+"\n"
projection+="\n}"
for name in ("Live","Video"):
    code=(ui/(name+"Activity.java")).read_text()
    projection+="\nclass "+name+" extends Screen {\n"
    for k in ("onStart","onStop","parkBackgroundPipe","canResumeScopedPlayback"):
        projection+=method(code,k)+"\n"
    projection+="}\n"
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
