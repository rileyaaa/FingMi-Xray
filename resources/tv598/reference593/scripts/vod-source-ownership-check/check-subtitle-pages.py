# SPDX-License-Identifier: GPL-3.0-only
"""Real ASSRT filtering, result aggregation and TV pager; inert rows and a counted continuation."""
from pathlib import Path
import re
import subprocess
import tempfile

base = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
api = (base / "api/SubtitleApi.java").read_text()
subdb = (base / "api/SubtitleServiceSource.java").read_text()
provider = (base / "api/AssrtSource.java").read_text()
dialog = (base / "ui/dialog/SubtitleSearchDialog.java").read_text()
page = (base / "bean/SubtitleSearchPage.java").read_text()
item = (base / "bean/SubtitleSearchItem.java").read_text()


def method(text, name):
    return re.search(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{name}\([^;{{}}]*\)(?: throws IOException)? \{{.*?^    \}}", text)[0]


source = """
import java.io.*;
import java.util.*;
import java.util.function.*;
class Pages {
    enum Service {ASSRT,SUBTITLEDB,OPENSUBTITLES}
    record Option(Service service) {}
    record SubtitleQuery() {}
    static class TextUtils {static boolean isEmpty(String s){return s==null||s.isEmpty();}}
    static class Util {static boolean tv=true;static boolean isLeanback(){return tv;}}
    static class SubtitleArchive {static boolean isSupported(String name,String url){return false;}}
    record AssrtResponse(List<Subtitle> entries) {
        List<Subtitle> getSubtitles(){return entries;}
        record Subtitle(int id,boolean valid) {
            int getId(){return id;}
            String getNativeName(){return "test";}
            String getTitle(){return "";}
            String getFileName(){return "";}
            String getVideoName(){return "";}
            String getLanguage(){return "";}
            boolean hasFileList(){return !valid;}
            List<FileRow> getFiles(){return List.of();}
        }
        record FileRow(String name){String getName(){return name;}}
    }
    record Response(int code) {}
    static class JsonElement {
        final String value;
        JsonElement(String value){this.value=value;}
        boolean isJsonArray(){return this instanceof JsonArray;}
        boolean isJsonObject(){return this instanceof JsonObject;}
        JsonArray getAsJsonArray(){return (JsonArray)this;}
        JsonObject getAsJsonObject(){return (JsonObject)this;}
        @Override public String toString(){return value;}
    }
    static class JsonObject extends JsonElement {
        final Map<String,JsonElement> values=new HashMap<>();
        JsonObject(String value){super(value);}
        JsonElement get(String key){return values.get(key);}
    }
    static class JsonArray extends JsonElement implements Iterable<JsonElement> {
        final List<JsonElement> values=new ArrayList<>();
        JsonArray(){super("");}
        boolean isEmpty(){return values.isEmpty();}
        int size(){return values.size();}
        public Iterator<JsonElement> iterator(){return values.iterator();}
    }
    static class Json {
        static String safeString(JsonObject object,String key){return object.values.getOrDefault(key,new JsonElement("")).value;}
    }
    static class Ints {
        static Integer tryParse(String text){try{return Integer.valueOf(text);}catch(NumberFormatException ignored){return null;}}
    }
    static class Crypto {
        static String sha256(String value) {
            try{return java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256")
                .digest(value.getBytes(java.nio.charset.StandardCharsets.UTF_8)));}
            catch(java.security.NoSuchAlgorithmException e){throw new AssertionError(e);}
        }
    }
    static class SubtitleServiceSource {
        static JsonObject fixture;
        static JsonObject readObject(Response response,Service service){return fixture;}
        static JsonObject object(JsonObject object,String key){return object.get(key).getAsJsonObject();}
        static SubtitleSearchItem subtitleDbItem(SubtitleQuery query,JsonObject row){
            String url=Json.safeString(row,"download_url");
            if(url.isEmpty() || "bad".equals(Json.safeString(row,"format")))return null;
            if(url.startsWith("/get/"))url="https://fixture.invalid"+url;
            return Pages.row(Service.SUBTITLEDB,0,url);
        }
""" + "\n".join(method(subdb,name) for name in ("readSubtitleDb","mapItems",*(("subtitleDbWindow",) if "SubtitleSearchPage subtitleDbWindow(" in subdb else ()))) + """
    }
    static AssrtResponse fixture;
    static class AssrtSource {
        static AssrtResponse parse(String text){return fixture;}
""" + re.search(r"private static final int PAGE_SIZE = \d+;", provider)[0]
source += "\n".join(method(provider, name) for name in ("parseSearch", "searchItem", "hasSearchFiles", "first")) + "\n}\n"
source += "static " + page[page.index("public final class SubtitleSearchPage"):]
source += "static " + item[item.index("public final class SubtitleSearchItem"):item.index("    public boolean isZip()")] + "}\n"
source += api[api.index("    public record SearchResult"):api.index("    private static final class Strict")]
source += "\n".join(line for line in api.splitlines() if "private final Set<List<Integer>> seenAssrtPages" in line or "private final Set<String> seenSubtitleDbWindows" in line)
source += method(api, "searchSource").split("        switch (service) {")[0] + "        success.accept(response);\n    }\n"
source += method(dialog, "onSearch")
source += dialog[dialog.index("    private void appendSearchPage"):dialog.index("    private void showSearchResults")]
source += """
    SubtitleSearchPage response;
    Map<Service,Integer> offsets=Map.of();
    Set<Service> failedSources=EnumSet.noneOf(Service.class);
    boolean checkSearchPlayback(){return true;}
    int advance;
    void requestSearch(){advance++;}
    void bindSearchStatus(){}
    void showSearchResults(){}
    void showResults(boolean b){}
    void onEmpty(){}
    final Pages scroller=this,adapter=this;
    void endLoading(boolean more){}
    List<SubtitleSearchItem> rows=new ArrayList<>();
    void addAll(List<SubtitleSearchItem> r){rows.addAll(r);}
    int getItemCount(){return rows.size();}
    List<SubtitleSearchItem> getItems(){return rows;}

    void step(int start,int count,boolean valid,boolean mixed)throws IOException{
        var raw=new ArrayList<AssrtResponse.Subtitle>();
        for(int i=0;i<Math.abs(count);i++)raw.add(new AssrtResponse.Subtitle(start+i,valid));
        if(count<0)Collections.reverse(raw);
        fixture=new AssrtResponse(raw);
        int position=offsets.getOrDefault(Service.ASSRT,0);
        response=AssrtSource.parseSearch("inert",position);
        var assrt=new Option(Service.ASSRT);
        var db=new Option(Service.SUBTITLEDB);
        var batch=new SearchBatch(mixed?List.of(assrt,db):List.of(assrt),mixed,this::onSearch);
        searchSource(1,assrt,new SubtitleQuery(),position,batch);
        if(mixed){
            batch.onPreferredPage(SubtitleSearchPage.from(List.of(row(Service.SUBTITLEDB,1,"x")),0));
            batch.onPage(Service.SUBTITLEDB,SubtitleSearchPage.from(List.of(row(Service.SUBTITLEDB,1,"x"),row(Service.SUBTITLEDB,2,"y")),30));
        }
    }
    void subtitleDbStep(int pos,String... rawKeys)throws IOException {
        subtitleDbStep(false,-1,pos,rawKeys);
    }

    void subtitleDbStep(boolean mixed,int preferred,int pos,String... rawKeys)throws IOException {
        var root=new JsonObject("root");
        var subtitles=new JsonObject("subtitles");
        var rows=new JsonArray();
        for(String key:rawKeys){
            var raw=new JsonObject(key);
            int meta=key.indexOf('|');
            if(!key.startsWith("invalid:"))raw.values.put("download_url",new JsonElement(meta<0?key:key.substring(0,meta)));
            if(meta>=0)raw.values.put("format",new JsonElement(key.substring(meta+1)));
            rows.values.add(raw);
        }
        subtitles.values.put("items",rows);
        subtitles.values.put("total",new JsonElement("10000"));
        root.values.put("subtitles",subtitles);
        SubtitleServiceSource.fixture=root;
        response=SubtitleServiceSource.readSubtitleDb(new Response(200),new SubtitleQuery(),pos);
        var db=new Option(Service.SUBTITLEDB);
        var assrt=new Option(Service.ASSRT);
        var batch=new SearchBatch(mixed?List.of(db,assrt):List.of(db),preferred>=0,this::onSearch);
        searchSource(1,db,new SubtitleQuery(),pos,batch);
        if(mixed)batch.onPage(Service.ASSRT,SubtitleSearchPage.from(List.of(),15));
        if(preferred>=0)batch.onPreferredPage(SubtitleSearchPage.from(List.of(row(Service.SUBTITLEDB,0,"a")),0));
    }

    static void testSubtitleDb() throws IOException {
        int was=passed, count=total;
        var repeated=new Pages();
        repeated.subtitleDbStep(0,"a","b");
        repeated.subtitleDbStep(2,"b","a");
        check(repeated.rows.size()==2 && repeated.offsets.isEmpty() && repeated.advance==0,"subtitledb reordered repeat stops");
        var recaptioned=new Pages();
        recaptioned.subtitleDbStep(0,"a|old","b|old");
        recaptioned.subtitleDbStep(2,"a|new","b|new");
        check(recaptioned.rows.size()==2 && recaptioned.offsets.isEmpty(),"metadata changes do not turn URLs into new results");
        var canonical=new Pages();
        canonical.subtitleDbStep(0,"/get/a");
        canonical.subtitleDbStep(1,"https://fixture.invalid/get/a","https://fixture.invalid/get/a");
        check(canonical.rows.size()==1 && canonical.offsets.isEmpty(),"same resolved URL and duplicate count");
        var query=new Pages();
        query.subtitleDbStep(0,"/get/a?lang=a");
        query.subtitleDbStep(1,"/get/a?lang=b");
        check(query.rows.size()==2 && query.offsets.equals(Map.of(Service.SUBTITLEDB,2)),"distinct download query stays available");
        var usable=new Pages();
        usable.subtitleDbStep(0,"/get/a|bad");
        usable.subtitleDbStep(1,"https://fixture.invalid/get/a|srt");
        check(usable.rows.size()==1 && usable.offsets.equals(Map.of(Service.SUBTITLEDB,2)),"same link becoming usable is not retired");
        var hidden=new Pages();
        hidden.subtitleDbStep(0,"invalid:a","invalid:b");
        hidden.subtitleDbStep(2,"invalid:b","invalid:a");
        check(hidden.rows.isEmpty() && hidden.offsets.isEmpty() && hidden.advance==1,"subtitledb invalid repeat stops spinner");
        var varied=new Pages();
        varied.subtitleDbStep(0,"invalid:a","invalid:b");
        varied.subtitleDbStep(2,"invalid:c","invalid:d");
        varied.subtitleDbStep(4,"a","b");
        check(varied.rows.size()==2 && varied.offsets.equals(Map.of(Service.SUBTITLEDB,6)) && varied.advance==2,"different filtered pages then valid");
        var cycle=new Pages();
        cycle.subtitleDbStep(0,"invalid:a");
        cycle.subtitleDbStep(1,"invalid:b");
        cycle.subtitleDbStep(2,"invalid:a");
        check(cycle.advance==2 && cycle.offsets.isEmpty(),"subtitledb A B A cycle");
        var overlap=new Pages();
        overlap.subtitleDbStep(0,"a","b");
        overlap.subtitleDbStep(2,"b","c");
        check(overlap.rows.size()==3 && overlap.offsets.equals(Map.of(Service.SUBTITLEDB,4)),"partial overlap finds new result");
        var mixed=new Pages();
        mixed.subtitleDbStep(true,0,0,"a","b");
        check(mixed.rows.size()==2 && mixed.offsets.equals(Map.of(Service.SUBTITLEDB,2,Service.ASSRT,15)),"preferred language not mistaken for repeat");
        mixed.subtitleDbStep(true,-1,2,"a","b");
        check(mixed.rows.size()==2 && mixed.offsets.equals(Map.of(Service.ASSRT,15)) && mixed.advance==1,"stop only repeating provider");
        mixed.offsets=Map.of(); mixed.rows.clear();
        mixed.subtitleDbStep(0,"a","b");
        check(mixed.rows.size()==2 && mixed.offsets.equals(Map.of(Service.SUBTITLEDB,2)),"new query resets history");
        Util.tv=false;
        var mobile=new Pages();
        mobile.subtitleDbStep(0,"a","b");
        mobile.subtitleDbStep(2,"a","b");
        check(mobile.rows.size()==2 && mobile.offsets.equals(Map.of(Service.SUBTITLEDB,4)) && mobile.advance==1,"unchanged mobile");
        Util.tv=true;
        System.out.printf("TV_SUBTITLEDB_PAGES %d/%d parsed fixtures%n",passed-was,total-count);
    }
    static SubtitleSearchItem row(Service s,int id,String url){return SubtitleSearchItem.result(s,id,"T",url,"");}
    static int passed,total;
    static void check(boolean yes,String tag){total++;if(yes)passed++;else System.err.println("FAIL "+tag);}
    public static void main(String[] args)throws Exception{
        testSubtitleDb();
        for(int count:new int[]{15,-15}){
            var p=new Pages();
            p.step(1,15,false,false);
            check(p.advance==1 && p.offsets.get(Service.ASSRT)==15,"advance past filtered page");
            p.step(1,count,false,false);
            check(p.advance==1 && p.offsets.isEmpty(),"repeated empty page "+count);
            p.offsets=Map.of();
            p.step(1,15,true,false);
            check(p.rows.size()==15 && !p.offsets.isEmpty(),"fresh search");
            p.step(1,count,true,false);
            check(p.rows.size()==15 && p.offsets.isEmpty(),"repeated filled page "+count);
        }
        var cycle=new Pages();
        cycle.step(1,15,false,false); cycle.step(16,15,false,false); cycle.step(1,15,false,false);
        check(cycle.advance==2 && cycle.offsets.isEmpty(),"A B A cycle");
        var overlap=new Pages();
        overlap.step(1,15,true,false); overlap.step(10,15,true,false); overlap.step(25,2,true,false);
        check(overlap.rows.size()==26 && overlap.offsets.isEmpty(),"overlap");
        check(overlap.rows.get(15).getId()==16,"stable order");
        var mixed=new Pages();
        mixed.step(1,15,false,false); mixed.step(1,15,true,true);
        check(mixed.offsets.equals(Map.of(Service.SUBTITLEDB,30)),"retire only repeating provider");
        check(mixed.rows.size()==17 && mixed.rows.get(15).getUrl().equals("x"),"late usable IDs and translated DB rows");
        var longRun=new Pages();
        for(int n=0;n<40;n++)longRun.step(1+n*15,15,false,false);
        longRun.step(601,2,true,false);
        check(longRun.advance==40 && longRun.rows.size()==2 && longRun.offsets.isEmpty(),"distinct filtered pages");
        var ids=List.of(row(Service.ASSRT,1,""),row(Service.ASSRT,1,""),row(Service.OPENSUBTITLES,1,""),
            row(Service.ASSRT,0,"a"),row(Service.ASSRT,0,"b"),row(Service.ASSRT,0,""),row(Service.ASSRT,0,""));
        var tv=new Pages(); tv.appendSearchPage(ids);
        check(tv.rows.size()==6,"provider-scoped positive IDs only");
        tv.appendSearchPage(List.of(row(Service.SUBTITLEDB,1,"a"),row(Service.SUBTITLEDB,2,"a")));
        check(tv.rows.size()==7,"same URL distinct services");
        Util.tv=false;
        var phone=new Pages();phone.appendSearchPage(ids);
        check(phone.rows.equals(ids),"unchanged non-TV initial results");
        phone.step(1,15,false,false); phone.step(1,15,false,false);
        check(phone.advance==2 && phone.offsets.get(Service.ASSRT)==30,"unchanged non-TV next-page behavior");
        System.out.printf("TV_SUBTITLE_PAGES %d/%d inert data, counted search continuations%n",passed,total);
        if(passed!=total)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "Pages.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", tmp, path], check=True)
    subprocess.run(["java", "-cp", tmp, "Pages"], check=True)
