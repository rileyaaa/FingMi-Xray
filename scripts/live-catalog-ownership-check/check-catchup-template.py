# SPDX-License-Identifier: GPL-3.0-only
"""Check TV replay templates through the real parser and URL resolver."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def method(code, name, signature=r"\([^\n]*\)"):
    found, = re.findall(rf"(?ms)^    (?:public|private) [^\n]*?\b{name}{signature}"
                        r"(?: throws Exception)? \{.*?^    \}", code)
    return found


PROBE = r'''
import com.fongmi.android.tv.bean.Catchup;
import com.fongmi.android.tv.bean.EpgData;
import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.*;
import java.util.regex.*;

public final class CatchupReplay {
    @interface NonNull {}
    static final class Parser {
        [PARSER]
    }
    static final class Source {static boolean isPush(String value){return value.startsWith("push://");}}
    static final class LiveSourceAdmission {static final class Ticket {}}
    static final class BaseLoader {
        static String formatted;
        static int checked;
        static BaseLoader get(){return new BaseLoader();}
        void requireProxy(String source){
            String host=URI.create(source).getHost();
            if(!"127.0.0.1".equals(host)&&!"tv.invalid".equals(host))throw new AssertionError("Fixture host escaped");
            formatted=source;checked++;
        }
    }
    static final class Channel {
        final String live;
        final Catchup catchup;
        Channel(String live,Catchup catchup){this.live=live;this.catchup=catchup;}
        Channel playbackSource(){return this;}
        Catchup getCatchup(){return catchup;}
        boolean isRtsp(){return false;}
        void applyAuth(Result value){value.finished=true;}
    }
    static final class Result {
        String url;
        Object timeshift=new Object();
        boolean finished;
        final Map<String,String> header=new HashMap<>();
        Result(String url){this.url=url;}
        String getRealUrl(){return url;}
        Result getUrl(){return this;}
        String v(){return url;}
        void setUrl(String s){url=s;}
        void setTimeshift(Object ignored){timeshift=ignored;}
        Map<String,String> getHeader(){return header;}
    }
    static Result resolveUrl(Channel channel,LiveSourceAdmission.Ticket ignored,boolean replay){
        if(!replay)throw new AssertionError();
        return new Result(channel.live);
    }
    [RESOLVER]

    record Case(String name,String type,String template,String live,String expected,String replace){}
    static int good, checks;
    static String origin;
    static void check(String name,boolean ok){
        if(!ok)System.out.println("FAIL "+name);
        else good++;
        checks++;
    }
    static EpgData airing(long start,long end){
        var row=new EpgData();row.setTitle("Synthetic");row.setStartTime(start);row.setEndTime(end);
        return row;
    }
    static Result resolve(Case row,EpgData airing) throws Exception {
        var attrs=new HashMap<String,String>();
        String line="#EXTINF:0 catchup=\""+row.type()+"\" catchup-source=\""+row.template().replace("@",origin)
                +"\" catchup-replace=\""+row.replace()+"\",Synthetic";
        if(!Parser.extractName(line,attrs).equals("Synthetic"))throw new AssertionError("Parser lost station name");
        BaseLoader.formatted=null;BaseLoader.checked=0;
        return getUrl(new Channel(origin+row.live(),Parser.parseCatchup(attrs)),airing,null);
    }
    static void run(Case row,EpgData airing) throws Exception {
        Result value=resolve(row,airing);
        String expected=origin+row.expected();
        check(row.name(),expected.equals(value.getRealUrl())&&expected.equals(BaseLoader.formatted)
                &&BaseLoader.checked==1&&value.timeshift==null&&value.finished);
    }
    static String s(long millis){return Long.toString(millis/1000);}
    static List<Case> cases(long start,long end){
        String b=s(start), e=s(end);
        String duration=Long.toString((end-start)/1000);
        return List.of(
            new Case("plain UTC and duration in archive path","default","@/archive/{utc}-{duration}.m3u8","/live","/archive/"+b+"-"+duration+".m3u8",""),
            new Case("dollar start and end in default query","default","@/archive?from=${start}&to=${end}","/live","/archive?from="+b+"&to="+e,""),
            new Case("plain UTC end on append","append","?from={utc}&to={utcend}","/live","/live?from="+b+"&to="+e,""),
            new Case("duration with dollar","append","?duration=${duration}","/live","/live?duration="+duration,""),
            new Case("duration divided into minutes","append","?minutes={duration:60}","/live","/live?minutes=7",""),
            new Case("mixed duration token spellings in one URL","append","?a={duration}&b=${duration}","/live","/live?a="+duration+"&b="+duration,""),
            new Case("mixed duration token spellings in reverse order","append","?a=${duration}&b={duration}","/live","/live?a="+duration+"&b="+duration,""),
            new Case("mixed optional dollar UTC tokens","append","?a={utc}&b=${utc}&c=${utcend}&d={utcend}","/live","/live?a="+b+"&b="+b+"&c="+e+"&d="+e,""),
            new Case("formatter dollar remains literal","append","?tag=${(b)'v$'yyyy|UTC}","/live","/live?tag=v$2026",""),
            new Case("duration divisor one","append","?seconds={duration:1}","/live","/live?seconds="+duration,""),
            new Case("duration divisor larger than airing","append","?hours=${duration:3600}","/live","/live?hours=0",""),
            new Case("preserve repeated and mixed spellings","append","?a={utc}&b=${start}&c={utcend}&d=${end}&a={utc}","/live","/live?a="+b+"&b="+b+"&c="+e+"&d="+e+"&a="+b,""),
            new Case("new tokens preserve old query, escapes, and fragment","append","?q=abc?d%2Fe&start={utc}&end={utcend}","/live?original=x%2By#pane","/live?original=x%2By&q=abc?d%2Fe&start="+b+"&end="+e+"#pane",""),
            new Case("old colon aliases unchanged","append","?from={utc:}&to={utcend:}","/live","/live?from="+b+"&to="+e,""),
            new Case("old colon format preserves numeric behavior","append","?from={utc:fixture}&to={utcend:fixture}","/live","/live?from="+b+"&to="+e,""),
            new Case("keep formatted PLTV branch with new duration","append","?playseek=${(b)yyyyMMddHHmmss|UTC}-${(e)yyyyMMddHHmmss|UTC}&duration={duration}","/PLTV/live","/TVOD/live?playseek=20261216235830-20261217000600&duration="+duration,"/PLTV/,/TVOD/"),
            new Case("preserve timestamp pattern and original delimiter","append","?from=${(b)timestamp}","/live?flag=2","/live?flag=2&from="+b,""),
            new Case("explicit replay fragment unchanged","append","?x={utc:}#replay","/live?flag=2#old","/live?flag=2&x="+b+"#replay",""),
            new Case("zero divisor does not fail or affect other tokens","append","?bad={duration:0}&from={utc:}","/live","/live?bad=&from="+b,""),
            new Case("negative duration divisor remains unsupported","append","?bad={duration:-2}","/live","/live?bad=",""),
            new Case("fractional duration divisor remains unsupported","append","?bad={duration:2.5}","/live","/live?bad=",""),
            new Case("overflowing duration divisor does not throw","append","?bad={duration:999999999999999999999999}","/live","/live?bad=",""),
            new Case("legacy unknown provider token behavior unchanged","append","?bad={unsupported}","/live","/live?bad=","")
        );
    }
    static void httpCheck(long start,long end,EpgData airing) throws Exception {
        byte[] ip={127,0,0,1};
        var http=HttpServer.create(new InetSocketAddress(InetAddress.getByAddress(ip),0),0);
        String path="/archive-real?from="+s(start)+"&to="+s(end)+"&duration=450";
        http.createContext("/archive-real",request->{
            boolean ok=request.getRequestMethod().equals("GET")&&request.getRequestURI().toASCIIString().equals(path);
            byte[] body=(ok?"#EXTM3U\n#EXT-X-ENDLIST\n":"missing timestamps").getBytes(StandardCharsets.UTF_8);
            request.sendResponseHeaders(ok?200:404,body.length);
            try(var stream=request.getResponseBody()){stream.write(body);}
        });
        http.start();
        try {
            origin="http://127.0.0.1:"+http.getAddress().getPort();
            var row=new Case("loopback archive", "default","@/archive-real?from=${start}&to={utcend}&duration={duration}","/unused",path,"");
            Result routed=resolve(row,airing);
            var request=(HttpURLConnection)URI.create(routed.getRealUrl()).toURL().openConnection(Proxy.NO_PROXY);
            request.setInstanceFollowRedirects(false);
            request.setConnectTimeout(2500);request.setReadTimeout(2500);
            try {
                int code=request.getResponseCode();
                boolean exact=false;
                if(code==200)try(var stream=request.getInputStream()) {
                    exact=new String(stream.readAllBytes(),StandardCharsets.UTF_8).equals("#EXTM3U\n#EXT-X-ENDLIST\n");
                }
                check("loopback provider really accepts the generated replay URL",exact);
                System.out.println("CATCHUP_LOOPBACK_STATUS "+code);
            } finally {request.disconnect();}
        } finally {http.stop(0);}
    }
    public static void main(String[] args) throws Exception {
        TimeZone.setDefault(TimeZone.getTimeZone("Asia/Taipei"));
        Locale.setDefault(Locale.US);
        origin="https://tv.invalid";
        long start=Instant.parse("2026-12-16T23:58:30Z").toEpochMilli();
        long end=Instant.parse("2026-12-17T00:06:00Z").toEpochMilli();
        var airing=airing(start,end);
        for(Case row:cases(start,end))run(row,airing);
        long foldStart=OffsetDateTime.parse("2026-11-01T01:55:00-04:00").toInstant().toEpochMilli();
        long foldEnd=OffsetDateTime.parse("2026-11-01T01:05:00-05:00").toInstant().toEpochMilli();
        TimeZone.setDefault(TimeZone.getTimeZone("America/New_York"));
        run(new Case("clock rolls backward but elapsed duration follows actual instants","append","?from={utc}&minutes={duration:60}",
                "/live","/live?from="+s(foldStart)+"&minutes=10",""),airing(foldStart,foldEnd));
        run(new Case("partial seconds floor actual elapsed","append","?elapsed={duration}","/live","/live?elapsed=1",""),
                airing(start+900,start+2000));
        run(new Case("inverted airing does not produce a negative duration","append","?elapsed={duration}","/live","/live?elapsed=",""),
                airing(end,start));
        if(args.length!=0)httpCheck(start,end,airing);
        System.out.printf("TV_CATCHUP_TEMPLATE %d/%d; actual parser/URL construction; Android NOT_RUN%n",good,checks);
        if(good!=checks)System.exit(1);
    }
}
'''


def main():
    argp = argparse.ArgumentParser(description=__doc__)
    argp.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    argp.add_argument("--loopback", action="store_true", help="Request only this fixture's IPv4 loopback HTTP server")
    args = argp.parse_args()
    app = args.root / "app/src/main/java/com/fongmi/android/tv"
    parser = (app / "api/parser/LiveParser.java").read_text()
    resolve = (app / "api/LiveApi.java").read_text()
    methods = "\n".join(method(parser, n) for n in ("attributeName", "skipSpaces", "endsQuotedValue",
                                                  "extractName", "parseCatchup", "extract"))
    declaration = re.search(r"(?m)^    private static final Pattern LEGACY_NAME .+;$", parser)[0]
    source = PROBE.replace("[PARSER]", declaration + "\n" + methods).replace(
        "[RESOLVER]", method(resolve, "getUrl", r"\(@NonNull Channel item,@NonNull EpgData data,LiveSourceAdmission.Ticket ticket\)"))
    with TemporaryDirectory(prefix="catchup-template-") as tmp:
        work = Path(tmp)
        stubs = {
            "android/text/TextUtils": "public class TextUtils {public static boolean isEmpty(String s){return s==null||s.isEmpty();}}",
            "androidx/annotation/Nullable": "public @interface Nullable {}",
            "com/google/gson/annotations/SerializedName": "public @interface SerializedName {String value();}",
            "com/github/catvod/utils/Trans": "public class Trans {public static boolean pass(){return true;} public static String s2t(String s){return s;}}",
        }
        files = [app / "bean/Catchup.java", app / "bean/EpgData.java", app / "utils/Formatters.java"]
        for name, body in stubs.items():
            path = work / (name + ".java")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("package " + name.rsplit("/", 1)[0].replace("/", ".") + "; " + body)
            files.append(path)
        test = work / "CatchupReplay.java"
        test.write_text(source)
        subprocess.run(["javac", "-encoding", "UTF-8", "-d", work, *files, test], check=True)
        return subprocess.run(["java", "-cp", work, "CatchupReplay", *(["http"] if args.loopback else [])]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
