# SPDX-License-Identifier: GPL-3.0-only
"""Real ASSRT filtering, result aggregation and TV pager; inert rows and a counted continuation."""
from pathlib import Path
import re
import subprocess
import tempfile

base = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
api = (base / "api/SubtitleApi.java").read_text()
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
    static AssrtResponse fixture;
    static class AssrtSource {
        static AssrtResponse parse(String text){return fixture;}
""" + re.search(r"private static final int PAGE_SIZE = \d+;", provider)[0]
source += "\n".join(method(provider, name) for name in ("parseSearch", "searchItem", "hasSearchFiles", "first")) + "\n}\n"
source += "static " + page[page.index("public final class SubtitleSearchPage"):]
source += "static " + item[item.index("public final class SubtitleSearchItem"):item.index("    public boolean isZip()")] + "}\n"
source += api[api.index("    public record SearchResult"):api.index("    private static final class Strict")]
source += "\n".join(line for line in api.splitlines() if "private final Set<List<Integer>> seenAssrtPages" in line)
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
    static SubtitleSearchItem row(Service s,int id,String url){return SubtitleSearchItem.result(s,id,"T",url,"");}
    static int passed,total;
    static void check(boolean yes,String tag){total++;if(yes)passed++;else System.err.println("FAIL "+tag);}
    public static void main(String[] args)throws Exception{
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
