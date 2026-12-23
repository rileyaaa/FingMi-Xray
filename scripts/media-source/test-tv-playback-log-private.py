"""Exercise the checkout's actual snapshot methods with synthetic JVM objects; no Android or network."""
import argparse
import ast
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLAYER=ROOT/"app/src/main/java/com/fongmi/android/tv/player"

def method(source,name):
    start=re.search(rf"(?:public|private) static [A-Za-z]+ {name}[(]",source)
    assert start is not None,name
    lo=source.index("{",start.start())
    depth=1
    for i,ch in enumerate(source[lo+1:],lo+1):
        depth+=(ch=="{")-(ch=="}")
        if depth==0:return source[start.start():i+1]
    raise ValueError(name)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-control",action="store_true")
    opt=parser.parse_args()
    src=(PLAYER/"PlaybackLog.java").read_text()
    overlay=HERE/"tv-source.py"
    tree=ast.parse(overlay.read_text())
    stage=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="stage")
    fn="private_playback_error_fields"
    mapping=[ast.unparse(k) for n in ast.walk(stage) if isinstance(n,ast.Dict)
             for k,v in zip(n.keys,n.values) if isinstance(v,ast.Name) and v.id==fn]
    assert mapping==["EXO.parent / 'PlaybackLog.java'"]
    redact=runpy.run_path(str(overlay))[fn]
    out=src if opt.original_control else redact(src)
    funcs=["addUrl","describeCause","addFormat","addText","recordError","getLastError","limited"]
    if not opt.original_control:
        funcs += ["technicalMime","technicalCodecs","technicalLanguage"]
        for changed in (src.replace("String text = Format.toLogString(format);","String text = format.toString();"),
                        src+"\n    "+method(src,"addText")):
            try:redact(changed)
            except ValueError:continue
            raise AssertionError("unverified TV source shape accepted")
    with TemporaryDirectory(prefix="tv-playback-log-private-") as tmp:
        target=Path(tmp)/"PrivacyProof.java"
        target.write_text(HEADER+"\n".join(method(out,n) for n in funcs)+BODY)
        subprocess.run(["java",str(target),"original" if opt.original_control else "fixed"],timeout=30,check=True)
    if not opt.original_control:
        print("TV_PLAYBACK_LOG_STAGE_2_DRIFT_NEGATIVES; one TV overlay route, no Android")

HEADER=r"""
import java.util.*;
import java.util.function.Function;
public class PrivacyProof {
 static final int MAX_URL_LENGTH=16384,MAX_TEXT_LENGTH=1024,MAX_CAUSES=8;
 static JsonObject lastError;
 @interface Nullable {}
 static final class JsonObject {
    final Map<String,Object> x=new LinkedHashMap<>();
    void addProperty(String key,Object value){x.put(key,value);}
    void add(String key,JsonArray value){x.put(key,value);}
    JsonObject deepCopy(){var copy=new JsonObject();copy.x.putAll(x);return copy;}
    @Override public String toString(){return x.toString();}
 }
 static final class JsonArray extends ArrayList<JsonObject>{}
 static class PlaybackException extends Exception {
    final int errorCode=2001; final long timestampMs=711;
    PlaybackException(String message,Throwable cause){super(message,cause);}
    String getErrorCodeName(){return "ERROR_CODE_IO_UNSPECIFIED";}
 }
 static class AudioSink {
    static class InitializationException extends RuntimeException {
      final int audioTrackState=3;final Format format;final boolean isRecoverable=true;
      InitializationException(String message,Format f){super(message);format=f;}
    }
 }
 static class Format {
    record Label(String language,String value){}
    static final int NO_VALUE=-1;
    String id,sampleMimeType,primaryTrackGroupId,codecs,language,customData;
    int bitrate=10000,width=240,height=144,frameRate=12,channelCount=2,sampleRate=48000;
    List<Label> labels=List.of();
    // JVM stand-in with the same free-text categories, not an Android class.
    static String toLogString(Format f){
        return f.id+" "+f.primaryTrackGroupId+" "+f.labels+" "+f.customData;
    }
 }
"""
BODY=r"""
 static int checks;
 static void want(boolean ok,String name){checks++;if(!ok)throw new AssertionError(name);}
 public static void main(String[] args){
    boolean fixed="fixed".equals(args[0]);
    String provider="https://synthetic-source.invalid/atlas?q=sample";
    String track="https://synthetic-track.invalid/name";
    String label="https://synthetic-label.invalid/item";
    String group="https://synthetic-group.invalid/live";
    String extras="https://synthetic-extra.invalid/r";
    String exception="ordinary source failure "+provider;
    var f=new Format();f.id=track;f.primaryTrackGroupId=group;f.customData=extras;
    f.labels=List.of(new Format.Label("eng",label));
    f.sampleMimeType="audio/mp4a-latm";f.codecs="mp4a.40.2";f.language="zh-Hant-TW";
    var row=new JsonObject();addUrl(row,provider);addFormat(row,f);
    var cause=new AudioSink.InitializationException(exception,f);
    recordError(row,new PlaybackException(exception,cause));
    var shot=getLastError();
    String snap=shot.toString();
    want(snap.contains(provider)!=fixed,"direct URL and causes");
    for(String metadata:List.of(track,label,group,extras)){
       want(Format.toLogString(f).contains(metadata),"representative format free text");
       want(snap.contains(metadata)!=fixed,"metadata confinement");
    }
    want(shot.x.get("errorCode").equals(2001),"error code");
    want(shot.x.get("errorElapsedRealtimeMs").equals(711L),"timing");
    want(shot.x.get("sampleMimeType").equals("audio/mp4a-latm"),"technical MIME");
    want(shot.x.get("codecs").equals(fixed?"mp4a":"mp4a.40.2"),"ordinary AAC");
    want(shot.x.get("language").equals(fixed?"zh":"zh-Hant-TW"),"ordinary language");
    want(shot.x.get("channelCount").equals(2)&&shot.x.get("sampleRate").equals(48000)&&shot.x.get("bitrate").equals(10000),"numeric descriptors");
    var causes=(JsonArray)shot.x.get("causes");
    want(causes.size()==2&&causes.get(1).x.get("audioTrackState").equals(3)&&
          causes.get(1).x.get("recoverable").equals(true),"typed audio error details");
    var unknown=new JsonObject();
    f.sampleMimeType=provider;f.codecs=provider;f.language=provider;
    addFormat(unknown,f);
    for(String k:List.of("sampleMimeType","codecs","language")){
       want(unknown.x.get(k).equals(fixed?"[redacted]":provider),"non-technical field");
    }
    String list="avc1.640028, mp4a.40.2";
    f.codecs=list;var canonical=new JsonObject();addFormat(canonical,f);
    want(canonical.x.get("codecs").equals(fixed?"avc,mp4a":list),"bounded standard list");
    for(String bad:List.of("avc1.640028,"+provider,",mp4a.40.2","avc1.640028,","avc1,hevc,ac-3",
        "avc1,mp4a,ec-3,opus,flac","avc1.640028,,mp4a.40.2","avc1."+"1".repeat(96))){
        f.codecs=bad;var safe=new JsonObject();addFormat(safe,f);
        want(safe.x.get("codecs").equals(fixed&&bad.equals("avc1,hevc,ac-3")?"avc,hevc,ac-3":fixed?"[redacted]":bad),"reject mixed or malformed list");
    }
    int structured=0;
    for(String mime:List.of("audio/aac-custom","video/x-fixture-tag","application/vendor-note","text/sample-annotation")){
      f.sampleMimeType=mime;var check=new JsonObject();addFormat(check,f);
      want(check.x.get("sampleMimeType").equals(fixed?"[redacted]":mime),"unrecognized MIME text");
      structured++;
    }
    for(String type:List.of("hvc1.1.6.L93.B0","av01.0.08M.08","dvhe.05.06","vp09.00.10.08","ec-3")){
      String family=switch(type.charAt(0)){
          case 'h'->"hevc";case 'a'->"av1";case 'd'->"dolby-vision";case 'v'->"vp9";default->"ec-3";};
      f.codecs=type;var row2=new JsonObject();addFormat(row2,f);
      want(row2.x.get("codecs").equals(fixed?family:type),"codec family and legitimate profiles");
      structured++;
    }
    for(String lang:List.of("eng","jpn","zh-Hant-TW","zho","qzz-Latn-001")){
      String expectedLanguage=switch(lang){case "eng"->"en";case "jpn"->"ja";case "zh-Hant-TW","zho"->"zh";default->"[redacted]";};
      f.language=lang;var row2=new JsonObject();addFormat(row2,f);
      want(row2.x.get("language").equals(fixed?expectedLanguage:lang),"locale family or unknown");
      structured++;
    }
    want(structured==14,"finite controls");
    f.sampleMimeType=null;f.codecs=null;f.language=null;
    var noDescription=new JsonObject();addFormat(noDescription,f);
    for(String k:List.of("sampleMimeType","codecs","language"))want(!noDescription.x.containsKey(k),"absent optional field");
    shot.x.clear();want(getLastError().x.containsKey("errorCodeName"),"independent snapshot");
    Throwable chain=null;
    for(int i=0;i<8;i++) chain=new Exception(exception,chain);
    recordError(row,new PlaybackException(exception,chain));
    var many=getLastError();
    want(Boolean.TRUE.equals(many.x.get("causesTruncated"))&&((JsonArray)many.x.get("causes")).size()==8,
         "bounded original causes");
    var empty=new JsonObject();addUrl(empty,null);
    want("".equals(empty.x.get("url")),"no invented source");
    recordError(empty,new PlaybackException("",null));
    want("".equals(((JsonArray)getLastError().x.get("causes")).get(0).x.get("message")),"no invented error");
    want(getLastError().x.get("errorCodeName").equals("ERROR_CODE_IO_UNSPECIFIED"),"typed error name");
    if(checks!=50)throw new AssertionError("assertion coverage "+checks);
    System.out.println("TV_PLAYBACK_LOG_SNAPSHOT_HOST_"+checks+"_OF_50 "+(fixed?"TV_REDACTED":"UNMODIFIED_CONTROL"));
 }
}
"""
if __name__=="__main__":main()
