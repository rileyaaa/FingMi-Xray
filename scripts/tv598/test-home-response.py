#!/usr/bin/env python3
"""Execute current Home request/strict-receipt methods with real locked HTTP/JSON/XML.
Site/Result/Spider are inert value fixtures; not full provider or Android acceptance.
"""
from pathlib import Path
import hashlib,os,subprocess,tempfile,urllib.request
R=Path(__file__).resolve().parents[2]
def method(text,anchor):
 assert text.count(anchor)==1;start=text.index(anchor);end=text.index('{',start)+1;depth=1
 while depth:depth+=(text[end]=='{')-(text[end]=='}');end+=1
 return text[start:end]
s=(R/'tv/overrides/app/src/main/java/com/fongmi/android/tv/api/SiteApi.java').read_text()
actual='\n'.join(method(s,a)for a in ['private static Result confirmedHome(', 'private static Result homeContent(Site site, boolean confirmed)'])
java=r'''
import java.util.*;import java.io.*;import java.net.*;import okhttp3.*;import com.sun.net.httpserver.HttpServer;
import com.fongmi.android.tv.App;
public class HomeResponse {
 static int checks,requests;static String body;static int status;static OkHttpClient client=new OkHttpClient();
 static class ArrayMap<K,V> extends HashMap<K,V>{}
 static class Vod{} static class Spider {String home,video;String homeContent(boolean v){return home;}String homeVideoContent(){return video;}}
 static class Site {int type;String url;Spider spider=new Spider();Site(int t,String u){type=t;url=u;}int getType(){return type;}String getApi(){return url;}Map<String,String>getHeader(){return Map.of();}Site fetchExt(){return this;}Site recent(){return this;}Spider spider(){return spider;}}
 @org.simpleframework.xml.Root(name="rss",strict=false) public static class Result {
  @org.simpleframework.xml.Element(required=false) int code;
  @org.simpleframework.xml.Element(required=false) String msg;
  transient List<Vod>list=new ArrayList<>();int getCode(){return code;}String getMsg(){return msg==null?"":msg;}
  Result trans(){return this;}List<Vod>getList(){return list==null?List.of():list;}void setList(List<Vod>v){list=v;}
  static Result fromJson(String b){try{Result r=App.gson().fromJson(b,Result.class);return r==null?new Result():r;}catch(RuntimeException e){return new Result();}}
 }
 static class Prefers{static boolean crash;static boolean getBoolean(String k){return crash;}static void put(String k,boolean v){crash=v;}}
 static class SpiderDebug {static void log(String a,String b){}}
 static class OkHttp {static Call newCall(String u,Map<String,String>h){return client.newCall(new Request.Builder().url(u).build());}}
 static boolean isSpider(Site s){return s.type==3;}static void setTypes(Site s,Result r){}static Result fetchPic(Site s,Result r){return r;}
 static void resolvePic(Vod v,HttpUrl u){}static Call newCall(Site s,ArrayMap<String,String>p){return OkHttp.newCall(s.url,Map.of());}
 static String call(Site s,ArrayMap<String,String>p)throws IOException{try(Response r=newCall(s,p).execute()){return r.body().string();}}
 static Result readResult(Site s,Response r,String label)throws IOException{return Result.fromJson(r.body().string());}
 @METHODS@
 static void yes(boolean v){checks++;if(!v)throw new AssertionError("check "+checks);}
 interface Attempt {void run()throws Exception;}
 static void reject(Attempt a)throws Exception{try{a.run();throw new AssertionError("accepted invalid Home");}catch(IOException|com.google.gson.JsonParseException|org.simpleframework.xml.core.PersistenceException|javax.xml.stream.XMLStreamException expected){checks++;}}
 public static void main(String[]args)throws Exception{
  HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);server.createContext("/",x->{requests++;byte[]b=body.getBytes(java.nio.charset.StandardCharsets.UTF_8);x.sendResponseHeaders(status,b.length);x.getResponseBody().write(b);x.close();});server.start();
  try{
   String url="http://127.0.0.1:"+server.getAddress().getPort()+"/";
   for(int type:new int[]{1,4}){
    Site site=new Site(type,url);status=200;body="{\"code\":0}";yes(homeContent(site,true).getCode()==0);
    status=503;reject(()->homeContent(site,true));status=200;
    for(String bad:new String[]{" ","null","[]","bad-json","{\"code\":1}","{\"msg\":\"synthetic failure\"}"}){body=bad;reject(()->homeContent(site,true));}
    body="bad-json";yes(homeContent(site,false).getCode()==0); // ordinary upstream fallback stays separate
   }
   Site xml=new Site(0,url);body="<rss><code>0</code></rss>";yes(homeContent(xml,true).getCode()==0);
   body="<rss><code>1</code></rss>";reject(()->homeContent(xml,true));body="<broken";reject(()->homeContent(xml,true));
   Site spider=new Site(3,url);int before=requests;spider.spider.home="{\"code\":0}";spider.spider.video="";yes(homeContent(spider,true).getCode()==0);
   spider.spider.home="";spider.spider.video="{\"code\":0}";yes(homeContent(spider,true).getCode()==0);
   spider.spider.video="";reject(()->homeContent(spider,true));spider.spider.home="bad-json";reject(()->homeContent(spider,true));
   spider.spider.home="{\"code\":0}";Prefers.crash=true;reject(()->homeContent(spider,true));yes(!Prefers.crash&&requests==before);
   System.out.println("TV598_HOME_RESPONSE "+checks+" CHECKS REAL_LOCAL_HTTP_REQUESTS="+requests+" TYPED_RESULT_FIXTURES_NOT_ANDROID");
  }finally{server.stop(0);client.dispatcher().executorService().shutdownNow();client.connectionPool().evictAll();}
 }
}
'''.replace('@METHODS@',actual)
with tempfile.TemporaryDirectory(prefix='tv598-home-response-')as folder:
 root=Path(folder);jars=[]
 lines=(R/'scripts/tv598/epg-jars.lock').read_text().splitlines()+['7a43d2d5e488e0dac57a6de0284df4413a4733365239649309c4b693f4e429f9 413197 central org/simpleframework/simple-xml/2.7.1/simple-xml-2.7.1.jar']
 for line in lines:
  digest,size,source,path=line.split();assert source=='central'
  raw=urllib.request.urlopen('https://repo.maven.apache.org/maven2/'+path,timeout=30).read(int(size)+1)
  assert len(raw)==int(size)and hashlib.sha256(raw).hexdigest()==digest
  p=root/Path(path).name;p.write_bytes(raw);jars.append(str(p))
 app=root/'com/fongmi/android/tv/App.java';app.parent.mkdir(parents=True);app.write_text('package com.fongmi.android.tv;public class App{public static com.google.gson.Gson gson(){return new com.google.gson.Gson();}}')
 p=root/'HomeResponse.java';p.write_text(java);cp=os.pathsep.join(jars)
 def run(out):
  subprocess.run(['javac','--release','21','--add-modules','jdk.httpserver','-cp',cp,'-d',str(out),str(app),str(p)],check=True)
  return subprocess.run(['java','--add-modules','jdk.httpserver','-cp',str(out)+os.pathsep+cp,'HomeResponse'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
 good=run(root/'classes');print(good.stdout);assert good.returncode==0
 p.write_text(java.replace('if (!response.isSuccessful())','if (false)'))
 bad=run(root/'negative');assert bad.returncode and 'accepted invalid Home'in bad.stdout
 print('TV598_HOME_HTTP_STATUS_NEGATIVE_REJECTED')
