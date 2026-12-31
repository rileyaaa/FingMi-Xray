"""Compile the exact staged Epg/EpgData/EpgLoader with real locked Gson/OkHttp.
Only localhost synthetic HTTP and inert Android/Channel doubles; not Android acceptance.
"""
from pathlib import Path
import hashlib, os, subprocess, tempfile, urllib.request

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "app/src/main/java/com/fongmi/android/tv/"
STUBS = {
"android/util/Log.java": 'package android.util; public class Log {public static int w(String t,String m){return 0;}}',
"android/os/SystemClock.java": 'package android.os; public class SystemClock {public static long now;public static long elapsedRealtime(){return now;}}',
"androidx/annotation/Nullable.java": 'package androidx.annotation; public @interface Nullable {}',
"com/fongmi/android/tv/Constant.java": 'package com.fongmi.android.tv; public class Constant {public static final int TIMEOUT_EPG=3000;}',
"com/github/catvod/utils/Trans.java": 'package com.github.catvod.utils; public class Trans {public static boolean pass(){return true;}public static String s2t(String s){return s;}}',
"com/github/catvod/net/OkHttp.java": 'package com.github.catvod.net; public class OkHttp {public static okhttp3.Call newCall(String url){throw new AssertionError("Unscoped global transport");}}',
"com/fongmi/android/tv/api/parser/EpgParser.java": '''package com.fongmi.android.tv.api.parser;
import java.time.*;import java.util.*;import com.fongmi.android.tv.bean.*;
public class EpgParser {
 public static Epg getEpg(String s,String k,String d,ZoneId z){return new Epg();}
 public static Map<String,Epg> getEpgDays(String s,String k,ZoneId z){
  if(!s.equals("SYNTHETIC_PARSED_XML"))return Map.of();
  Map<String,Epg> days=new LinkedHashMap<>();
  for(int i=-1;i<=1;i++){String date=LocalDate.now(z).plusDays(i).toString();Epg d=Epg.createXml(k,date);EpgData row=new EpgData();row.setTitle("typed XML boundary");row.setStartTime(LocalDate.parse(date).atStartOfDay(z).toInstant().toEpochMilli());row.setEndTime(row.getStartTime()+3600000);d.getList().add(row);days.put(date,d);}
  return days;
 }
}''',
"com/fongmi/android/tv/bean/Channel.java": '''package com.fongmi.android.tv.bean;
import java.util.*;import java.time.*;
public class Channel {
 public static final String EPG_DATE="{date}";
 public String source,key="station";public int line,history;private List<Epg> days=new ArrayList<>();
 public String getEpg(){return source;}public String getTvgId(){return key;}public int getIndex(){return line;}
 public int getEpgHistoryDays(){return history;}
 public synchronized List<Epg> getDataList(){return List.copyOf(days);}
 public synchronized void setData(Epg d){days.removeIf(x->x.equal(d.getDate()));days.add(d);}
 public synchronized Epg getGuide(ZoneId z){Epg result=Epg.create(key,LocalDate.now(z).toString());for(Epg d:days)result.getList().addAll(d.getList());return result;}
}''',
}
with tempfile.TemporaryDirectory(prefix="tv598-epg-") as temp:
    root=Path(temp); cp=[]
    for line in (ROOT/"scripts/tv598/epg-jars.lock").read_text().splitlines():
        digest,size,source,path=line.split()
        assert source=="central" and not path.startswith("/") and ".." not in path
        raw=urllib.request.urlopen("https://repo.maven.apache.org/maven2/"+path,timeout=30).read(int(size)+1)
        assert len(raw)==int(size) and hashlib.sha256(raw).hexdigest()==digest,path
        out=root/Path(path).name;out.write_bytes(raw);cp.append(str(out))
    for relative in ("bean/Epg.java","bean/EpgData.java","api/loader/EpgLoader.java","utils/Formatters.java"):
        source=ROOT/"tv/overrides"/(PREFIX+relative)
        if not source.exists():source=ROOT/(PREFIX+relative)
        STUBS["com/fongmi/android/tv/"+relative]=source.read_text()
    STUBS["com/fongmi/android/tv/bean/EpgContracts.java"]=(ROOT/"scripts/tv598/EpgContracts.java.in").read_text()
    for path,content in STUBS.items():
        out=root/path;out.parent.mkdir(parents=True,exist_ok=True);out.write_text(content)
    classpath=os.pathsep.join(cp)
    subprocess.run(["javac","--release","17","--add-modules","jdk.httpserver","-cp",classpath,"-d",str(root),*map(str,root.rglob("*.java"))],check=True,timeout=40)
    subprocess.run(["java","--add-modules","jdk.httpserver","-cp",str(root)+os.pathsep+classpath,"com.fongmi.android.tv.bean.EpgContracts"],check=True,timeout=40)
