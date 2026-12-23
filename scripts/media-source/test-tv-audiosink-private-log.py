"""Execute only the exact TV audio-sink diagnostic callback; no live source/device."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from hashlib import sha1
import re,runpy
P=Path(__file__).resolve().parent
ROOT=P.parents[1]
def exact(path,blob):
    b=path.read_bytes()
    assert sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==blob
    return b.decode()
def callback(value):
    return re.search(r"(?ms)^    public void onAudioSinkError\(.*?^    }",value)[0]
source=exact(ROOT/"app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerEngine.java",
             "f66083b1703ca8ab56214f63ace9e04edbd9b705")
generated=runpy.run_path(str(P/"tv-source.py"))["engine"](source)
a,b=callback(source),callback(generated)
assert a!=b and "AudioSink.WriteException" in b and "AudioSink.InitializationException" in b
assert a.count("eventLogger == null")==b.count("eventLogger == null")==1
assert "error.getMessage()" in a and "error.getMessage()" not in b and b.count("Log.e(")==1
print("N02_AUDIO_SINK_STAGE 3/3: exact upstream source and real TV generator, opt-in unchanged")
template=r"""
class AudioDiagnosticFixture {
    @interface NonNull {}
    static class EventTime {
        long realtimeMs=17, currentPlaybackPositionMs=31;
    }
    static class AudioAttributes {int usage=2,flags=8;}
    static class Player {int calls; AudioAttributes getAudioAttributes(){calls++;return new AudioAttributes();}
        int getAudioSessionId(){return 27;}}
    static class Navigation {private final Object view=new Object(); Object getPlayer(){return view;}}
    static class OutputSetting {static boolean isTunnelingEnabled(){return false;}}
    static class AudioSink {
        static class InitializationException extends Exception {
            final int audioTrackState;final boolean isRecoverable;
            InitializationException(int x, boolean recoverable, String text) {
                super(text);audioTrackState=x;isRecoverable=recoverable;
            }
        }
        static class WriteException extends Exception {
            final int errorCode;final boolean isRecoverable;
            WriteException(int x, boolean recoverable, String text) {
                super(text);errorCode=x;isRecoverable=recoverable;
            }
        }
    }
    static class Log {
        static String got;static int writes;
        static void e(String logTag,String message) {
            if (!logTag.equals("TV-Playback")) throw new AssertionError();
            got=message;writes++;
        }
    }
    static class Poison extends Exception {
        static int reads;
        @Override public String getMessage(){reads++; throw new IllegalStateException();}
    }
    final Player player=new Player(); final Navigation navigation=new Navigation(); Object eventLogger;
    CALLBACK
    static final String MARK="https://atlas-clips.example.invalid/ordinary-error?fixture=local-lab\nATLAS-FIXTURE";
    static int checks;
    static void ok(boolean result) {if (!result) throw new AssertionError("case "+(checks+1));checks++;}
    static void attempt(AudioDiagnosticFixture t,Exception e,boolean quiet) {
        Log.got=null;Log.writes=0;
        try{t.onAudioSinkError(new EventTime(),e);}
        catch(IllegalStateException x){if(!quiet || !(e instanceof Poison)) throw x;}
    }
    public static void main(String[] ignored) {
        AudioDiagnosticFixture t=new AudioDiagnosticFixture();
        attempt(t,new Poison(),false);
        ok(Poison.reads==0&&Log.writes==0&&t.player.calls==0);
        t.eventLogger=new Object();
        attempt(t,new AudioSink.InitializationException(-3,true,MARK),false);
        ok(Log.writes==1);
        ok(Log.got.contains("event=audioSinkError")&&Log.got.contains(" elapsedRealtimeMs=17 positionMs=31"));
        ok(Log.got.contains(" playerAudioSessionId=27 tunnelingSettingEnabled=false playerAudioUsage=2 playerAudioFlags=8"));
        ok(CANDIDATE ? !Log.got.contains(MARK)&&Log.got.endsWith("diagnostic=init state=-3 recoverable=true")
                     : Log.got.endsWith(MARK));
        attempt(t,new AudioSink.WriteException(-7,false,MARK),false);
        ok(Log.writes==1);
        ok(CANDIDATE ? !Log.got.contains(MARK)&&Log.got.endsWith("diagnostic=write code=-7 recoverable=false")
                     : Log.got.endsWith(MARK));
        attempt(t,new IllegalArgumentException(MARK),false);
        ok(Log.writes==1);
        ok(CANDIDATE ? !Log.got.contains(MARK)&&Log.got.endsWith("diagnostic=other")
                     : Log.got.endsWith(MARK));
        attempt(t,new Exception("a".repeat(1200)+MARK),false);
        ok(CANDIDATE ? Log.got.length()<300&&!Log.got.contains("truncated")
                     : Log.got.length()>1000&&Log.got.endsWith(" [truncated]"));
        attempt(t,new Poison(),true);
        ok(CANDIDATE ? Poison.reads==0&&Log.writes==1&&Log.got.endsWith("diagnostic=other")
                     : Poison.reads==1&&Log.writes==0);
        t.eventLogger=null;int playerCalls=t.player.calls;
        attempt(t,new Exception(MARK),false);
        ok(Log.writes==0&&t.player.calls==playerCalls);
        System.out.println("N02_AUDIO_SINK "+"MODE_LABEL"+" "+checks+"/12");
    }
}
"""
with TemporaryDirectory(prefix="593-audio-sink-projection-") as work:
    for i,method in enumerate((a,b)):
        out=Path(work)/"AudioDiagnosticFixture.java"
        out.write_text(template.replace("CALLBACK",method).replace("CANDIDATE","true" if i else "false")
            .replace("MODE_LABEL","CANDIDATE" if i else "BASELINE"))
        compiler=run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                      "-Xlint:-options","-d",work,str(out)],capture_output=True,timeout=35,text=True)
        assert compiler.returncode==0,(compiler.stdout,compiler.stderr)
        z=run(["java","-cp",work,"AudioDiagnosticFixture"],capture_output=True,timeout=10,text=True)
        assert z.returncode==0,(z.stdout,z.stderr)
        print(z.stdout,end="")
print("Host JVM only; no Android, no real data, no broader Media3/EventLogger claim.")
