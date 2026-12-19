"""Exercise the generated Leanback catalogue HTTP admission with only localhost."""
from hashlib import sha256
from pathlib import Path
import argparse
import runpy
import subprocess
from tempfile import TemporaryDirectory

JAVA = r"""
import java.io.IOException;
import java.net.*;
import java.nio.charset.StandardCharsets;
import com.google.gson.*;
import com.sun.net.httpserver.HttpServer;

public class LiveCatalogueStatus {
    record DecoderContent(String text, String url, String authorization, boolean successful) {}
    static class Json {
        static boolean isObj(String s){return s.trim().startsWith("{") && s.trim().endsWith("}");}
        static JsonElement parse(String s){return JsonParser.parseString(s);}
    }
    static Object parseText(Object unused,DecoderContent data,Object request){return data.text();}
    static Object checkJson(Object unused,JsonObject data,Object request)throws Exception{
        if(data.has("msg"))throw new Exception(data.get("msg").getAsString());
        return data;
    }
    static Object classify(DecoderContent content) throws Exception {
        Object config=null,request=null;
        // SOURCE
    }
    static DecoderContent body(String local,int status,String sample)throws Exception{
        URI target=URI.create(local+"/"+status+"/"+sample);
        if(!"127.0.0.1".equals(target.getHost())||!"http".equals(target.getScheme()))
            throw new AssertionError("only generated loopback");
        var c=(HttpURLConnection)target.toURL().openConnection(java.net.Proxy.NO_PROXY);
        c.setInstanceFollowRedirects(false);c.setConnectTimeout(1500);c.setReadTimeout(1500);
        try {
            int n=c.getResponseCode(); boolean ok=n>=200&&n<300;
            if(n!=status)throw new AssertionError("unexpected fixture status");
            try(var r=ok?c.getInputStream():c.getErrorStream()){
                return new DecoderContent(new String(r.readNBytes(16384),StandardCharsets.UTF_8),local,null,ok);
            }
        }finally{c.disconnect();}
    }
    static int pass;
    static void expect(String local,int status,String fixture,String error)throws Exception{
        Object result=null;
        String actual=null;
        try{result=classify(body(local,status,fixture));}
        catch(IOException e){actual="IO";}
        catch(Exception e){actual=e.getMessage();}
        if(!java.util.Objects.equals(actual,error)||(error==null&&result==null))
            throw new AssertionError("status="+status+" fixture="+fixture+" expected="+error+" actual="+actual);
        pass++;
    }
    public static void main(String[] argv)throws Exception{
        var h=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        var f=java.util.Map.of("txt","Atlas,#genre#\nAtlas,http://127.0.0.1:1/media.mp4\n",
          "m3u","#EXTM3U\n","json","{\"lives\":[]}","msg","{\"msg\":\"Atlas known reason\"}",
          "blank","   \t\r\n","html","<title>Temporary unavailable</title>");
        h.createContext("/",ex->{
            try(ex) {
                String[] p=ex.getRequestURI().getPath().split("/");
                if(!"GET".equals(ex.getRequestMethod())||p.length!=3||!f.containsKey(p[2])){
                    ex.sendResponseHeaders(404,-1);return;
                }
                byte[] s=f.get(p[2]).getBytes(StandardCharsets.UTF_8);
                ex.sendResponseHeaders(Integer.parseInt(p[1]),s.length);ex.getResponseBody().write(s);
            }
        });
        h.start();
        String local="http://127.0.0.1:"+h.getAddress().getPort();
        try{
           expect(local,200,"txt",null);expect(local,503,"txt","IO");
           expect(local,200,"m3u",null);expect(local,404,"m3u","IO");
           expect(local,200,"json",null);expect(local,503,"json","IO");
           expect(local,200,"blank","IO");expect(local,503,"html","IO");
           expect(local,200,"msg","Atlas known reason");expect(local,401,"msg","Atlas known reason");
           System.out.println("TV_LIVE_GENERATED_STATUS "+pass+"/10; stock generated logic, synthetic localhost, no Android");
        }finally{h.stop(0);}
    }
}
"""


def main():
    args=argparse.ArgumentParser()
    args.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[2])
    args.add_argument("--generator",type=Path,help="Optional baseline generator for a local negative control")
    opt=args.parse_args()
    base=opt.repo.resolve()
    generator=opt.generator or base/"scripts/media-source/tv-source.py"
    config=base/"app/src/main/java/com/fongmi/android/tv/api/config/LiveConfig.java"
    gson=base/"m2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar"
    assert gson.stat().st_size==316396 and sha256(gson.read_bytes()).hexdigest()==(
        "96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d")
    rendered=runpy.run_path(str(generator.resolve()))["live_config"](config.read_text(encoding="utf-8"))
    head="        String json = content.text();\n"
    tail="        return parseText(config, content, request);"
    assert rendered.count(head)==rendered.count(tail)==1
    body=rendered[rendered.index(head):rendered.index(tail)+len(tail)]
    with TemporaryDirectory(prefix="tv-live-http-status-") as scratch:
        source=Path(scratch)/"LiveCatalogueStatus.java"
        source.write_text(JAVA.replace("        // SOURCE",body),encoding="utf-8")
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver",
                        "-cp",str(gson),"-d",scratch,str(source)],check=True,timeout=15)
        subprocess.run(["java","--add-modules","jdk.httpserver","-cp",scratch+":"+str(gson),
                        "LiveCatalogueStatus"],check=True,timeout=15)


if __name__=="__main__":
    main()
