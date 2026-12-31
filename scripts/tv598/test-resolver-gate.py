#!/usr/bin/env python3
"""Current Source dispatch methods with inert extractors: no network/media."""
from pathlib import Path
import subprocess as sp,tempfile
R=Path(__file__).resolve().parents[2]
s=(R/'tv/overrides/app/src/main/java/com/fongmi/android/tv/player/extractor/Source.java').read_text()
def method(anchor):
 assert s.count(anchor)==1;start=s.index(anchor);end=s.index('{',start)+1;depth=1
 while depth:depth+=(s[end]=='{')-(s[end]=='}');end+=1
 return s[start:end]
methods='\n'.join(method(a)for a in ['public String fetch(Result result) throws','public String fetch(Result result, boolean protectedRoute)','public String fetch(Result result, String id) throws','private String fetch(Result result, String id, boolean protectedRoute)'])
fixture=r'''
import java.util.*;
public class ResolverGate {
 static int checks,calls,begun,ended;static boolean failBody;
 static void yes(boolean v){checks++;if(!v)throw new AssertionError("check="+checks);}
 record Uri(String value){}
 static class UriUtil{static Uri uri(String s){return new Uri(s);}}
 static class TorrentUrl{static boolean match(String s){return false;}}
 static class Url{String s;Url(String s){this.s=s;}String v(){return s;}Uri uri(){return new Uri(s);}}
 static class Episode{String s;Episode(String s){this.s=s;}boolean isSelected(){return true;}String getUrl(){return s;}}
 static class Result{Url u;List<Episode>resolved=new ArrayList<>();Result(String s){u=new Url(s);}Url getUrl(){return u;}void setUrl(String s){u=new Url(s);}void setParse(int n){}List<Episode> getResolvedEpisodes(){return resolved;}}
 interface Extractor{default String fetch(Result r,String id)throws Exception{calls++;if(failBody)throw new java.io.IOException();return r.getUrl().v();}}
 static class Strm implements Extractor{static boolean isRemotePointer(Uri u){return u.value.equals("remote-strm");}}
 static class Video implements Extractor{}
 static class WebView implements Extractor{}
 static class Network implements Extractor{}
 static class Push implements Extractor{}
 static class BaseLoader{static BaseLoader get(){return new BaseLoader();}void requireProxy(String s){}}
 long beginPlayback(){return ++begun;}void end(){ended++;}void completePlayback(long n,Extractor e,Result r){}void validateEpisode(Result r,String id){}
 String resolveEpisode(Result r,String id){if(id.startsWith("episode:")){r.setUrl(id.substring(8));r.resolved.clear();}return id;}
 Extractor getExtractor(Uri u){return switch(u.value){case "local-strm","remote-strm"->new Strm();case "video"->new Video();case "webview"->new WebView();case "push"->new Push();case "network"->new Network();default->null;};}
 @METHODS@
 public static void main(String[]args)throws Exception{
  ResolverGate g=new ResolverGate();
  for(String input:List.of("plain-http","rtsp","local-strm","remote-strm","video","webview","push","network")){
   calls=0;failBody=false;boolean forbidden=List.of("remote-strm","video","webview","push","network").contains(input);
   try{g.fetch(new Result(input),true);yes(!forbidden);}catch(java.io.IOException expected){yes(forbidden);}
   yes(calls==(input.equals("local-strm")?1:0));yes(begun==ended);
   calls=0;g.fetch(new Result(input));yes(calls==(input.equals("plain-http")||input.equals("rtsp")?0:1));
   calls=0;g.fetch(new Result(input),input);yes(calls==(input.equals("plain-http")||input.equals("rtsp")?0:1));
  }
  // An otherwise harmless outer address must not lose protection on the
  // resolved-episode recursion. The extractor must never see the request.
  calls=0;Result nested=new Result("plain-http");nested.resolved.add(new Episode("episode:network"));
  try{g.fetch(nested,true);throw new AssertionError("nested direct extraction");}catch(java.io.IOException expected){yes(calls==0);yes(begun==ended);}
  calls=0;nested=new Result("plain-http");nested.resolved.add(new Episode("episode:network"));g.fetch(nested,false);yes(calls==1&&begun==ended);
  calls=0;failBody=true;try{g.fetch(new Result("local-strm"),true);throw new AssertionError();}catch(java.io.IOException expected){yes(calls==1&&begun==ended);}
  System.out.println("TV598_RESOLVER_GATE "+checks+" ACTUAL_DISPATCH_INERT_EXTRACTORS_NO_NETWORK");
 }
}
'''
with tempfile.TemporaryDirectory(prefix='tv598-resolver-gate-')as folder:
 root=Path(folder);p=root/'ResolverGate.java'
 def run(m,out):
  p.write_text(fixture.replace('@METHODS@',m));sp.run(['javac','--release','21','-d',str(out),str(p)],check=True,timeout=30)
  return sp.run(['java','-cp',str(out),'ResolverGate'],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=10)
 good=run(methods,root/'good');print(good.stdout,end='');assert good.returncode==0
 for n,(a,b)in enumerate([('if (protectedRoute && extractor != null','if (false && extractor != null'),('return fetch(result, selected.getUrl(), protectedRoute);','return fetch(result, selected.getUrl(), false);')]):
  assert methods.count(a)==1;bad=run(methods.replace(a,b),root/f'bad{n}');assert bad.returncode and 'AssertionError'in bad.stdout
 print('TV598_RESOLVER_GATE_NEGATIVES 2 REJECTED')
