#!/usr/bin/env python3
"""Exact current diagnostic allowlists and URL redaction; inert format/JSON only."""
from pathlib import Path
import re,subprocess,tempfile
ROOT=Path(__file__).resolve().parents[2]
s=(ROOT/'tv/overrides/app/src/main/java/com/fongmi/android/tv/player/PlaybackLog.java').read_text()
names=('technicalMime','technicalCodecs','technicalLanguage','addUrl')
methods=[]
for name in names:
 hit=re.search(r'(?ms)^    (?:private|public) static [^\n]*\b'+name+r'\([^;{}]*\) \{.*?^    \}',s);assert hit,name;methods.append(hit[0])
body='''import java.util.*;
public class LogRedaction {
 static int count;
 static void eq(String a,String b){count++;if(!Objects.equals(a,b))throw new AssertionError("case "+count);}
 static class JsonObject {Map<String,Object> values=new HashMap<>();void addProperty(String k,Object v){values.put(k,v);}}
'''+ '\n'.join(methods)+'''
 public static void main(String[]args){
 eq(technicalMime(null),null);eq(technicalMime("VIDEO/AVC"),"video/avc");
 for(String v:new String[]{"video/avc?secret=synthetic","text/provider-title","audio/mp4a-latm\\nTOKEN","x".repeat(65),""})eq(technicalMime(v),"[redacted]");
 for(String v:new String[]{"audio/opus","audio/iamf","application/x-subrip","video/dolby-vision"})eq(technicalMime(v),v);
 eq(technicalCodecs(null),null);eq(technicalCodecs("avc1.640028, MP4A.40.2"),"avc,mp4a");eq(technicalCodecs("hvc1.1.6.L93.B0"),"hevc");
 eq(technicalCodecs("dvhe.05.06"),"dolby-vision");eq(technicalCodecs("av01.0.05M.08"),"av1");
 eq(technicalCodecs("vp09.00.10.08"),"vp9");eq(technicalCodecs("ac-3,ec-3,opus,flac"),"ac-3,ec-3,opus,flac");
 for(String v:new String[]{"",",","avc1,","avc1,unknown","secret.fixture","https://fixture.invalid/private","avc1.123456789","avc1.a.b.c.d.e.f.g.h.i","avc1,mp4a,opus,flac,pcm","x".repeat(97),"avc1\\nSECRET"})eq(technicalCodecs(v),"[redacted]");
 eq(technicalLanguage(null),null);
 for(String v:new String[]{"zh-Hant-TW","chi","ZHO"})eq(technicalLanguage(v),"zh");
 eq(technicalLanguage("eng-US"),"en");eq(technicalLanguage("ja"),"ja");eq(technicalLanguage("und"),"und");eq(technicalLanguage("pt-419"),"pt");eq(technicalLanguage("en-secr"),"en");
 for(String v:new String[]{"", "en-private-secret", "English", "token", "en_US", "en\\n", "x".repeat(25)})eq(technicalLanguage(v),"[redacted]");
 for(String v:new String[]{null,"","https://user:synthetic@fixture.invalid/media?token=example","private-title", "x".repeat(20000)}){
  JsonObject json=new JsonObject();addUrl(json,v);eq((String)json.values.get("url"),v==null||v.isEmpty()?"":"[redacted]");
  if(!Boolean.FALSE.equals(json.values.get("urlTruncated")))throw new AssertionError("raw/truncation leak");
 }
 System.out.println("TV598_LOG_REDACTION "+count+" CURRENT_METHODS_INERT_JSON_ONLY");
 }
}
'''
with tempfile.TemporaryDirectory(prefix='tv598-redaction-')as folder:
 d=Path(folder);f=d/'LogRedaction.java';f.write_text(body)
 subprocess.run(['javac','-d',folder,str(f)],check=True,timeout=30)
 subprocess.run(['java','-cp',folder,'LogRedaction'],check=True,timeout=10)
