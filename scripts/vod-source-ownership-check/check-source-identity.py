# SPDX-License-Identifier: GPL-3.0-only
"""Run the real VOD state and fallback policy with inert search results on a JVM."""
from pathlib import Path
import subprocess
import tempfile

base = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv/playback/vod"
state = (base / "VodPlaybackState.java").read_text()
policy = (base / "VodFallbackPolicy.java").read_text()


def project():
    return """
import java.util.*;

class FallbackIdentity {
    @interface Nullable {}
    static class C {static final long TIME_UNSET=-1;}
    static class MediaMetadata {}
    static class History {}
    static class Episode {}
    static class Flag {
        boolean isSelected(){return false;}
        int getPosition(){return 0;}
        List<Episode> getEpisodes(){return List.of();}
    }
    static class VodPlayRequest {
        boolean matches(String key,Flag flag,Episode episode){return false;}
    }
    record Result(List<Vod> getList){
        static Result empty(){return new Result(List.of());}
    }
    record Vod(String getSiteKey,String getId,String getName) {}
    record Site(boolean isChangeable,boolean isSearchable) {}
    static class VodConfig {
        static VodConfig get(){return new VodConfig();}
        List<Site> getSites(){return List.of();}
    }
    static class Util {
        static boolean tv;
        static boolean isLeanback(){return tv;}
    }
    static class VodDataSource {
        void searchContent(List<Site> sites,String keyword,boolean quick){}
    }
    static class VodPlaybackHost {
        Vod current;
        List<Vod> rendered=List.of();
        String getVodKey(){return current.getSiteKey();}
        String getVodId(){return current.getId();}
        String getVodName(){return current.getName();}
        boolean isSiteChangeable(){return true;}
        void onSearchStarted(String keyword){rendered=List.of();}
        void onSearchResult(){}
        void renderSources(List<Vod> rows){rendered=List.copyOf(rows);}
        void showSwitchSource(Vod item){}
        void showSwitchLine(Flag flag){}
    }
    static class VodPlaybackController {
        final VodPlaybackHost host;
        VodPlaybackController(VodPlaybackHost host){this.host=host;}
        void selectFlag(Flag flag){}
        void fallbackSource(Vod item){host.current=item;}
    }

    static """ + state[state.index("public class VodPlaybackState"):] + """
    static """ + policy[policy.index("class VodFallbackPolicy"):] + """

    static int ok,total;
    static void check(boolean condition,String name) {
        total++;
        if(condition)ok++;else if(total-ok<=6)System.err.println("MISMATCH "+name);
    }
    static class Trial {
        final VodPlaybackHost host=new VodPlaybackHost();
        final VodPlaybackState state=new VodPlaybackState();
        final VodFallbackPolicy policy=new VodFallbackPolicy(
            new VodPlaybackController(host),state,host,new VodDataSource());

        Trial(String key,String id){host.current=new Vod(key,id,"Show");}
        boolean accepts(Vod row,boolean automatic){
            policy.search("Show",automatic);
            policy.onSearchResult(new Result(List.of(row)));
            return automatic ? host.current==row : host.rendered.equals(List.of(row));
        }
        void failFirst(){
            if(!accepts(new Vod("B","9","Show"),true))throw new AssertionError("fixture setup");
        }
    }

    public static void main(String[] args) {
        for(boolean tv:List.of(true,false))for(boolean auto:List.of(true,false)){
            Util.tv=tv;
            for(String key:List.of("A","B","C",""))for(String id:List.of("7","9","11"))
                for(String title:List.of("Show","Show II","Other")){
                    Vod row=new Vod(key,id,title);
                    boolean match=title.equals("Show")||(!auto&&title.equals("Show II"));
                    boolean differentA=tv&&(key.equals("B")||key.equals("C"));
                    boolean differentB=tv&&(key.equals("A")||key.equals("C"));
                    boolean fromA=!id.equals("7")||differentA;
                    boolean fromB=!id.equals("9")||differentB;
                    Trial test=new Trial("A","7");
                    check(test.accepts(row,auto)==(match&&fromA),"current "+tv+" "+auto+" "+row);
                    test=new Trial("A","7");
                    test.failFirst();
                    check(test.accepts(row,auto)==(match&&fromA&&fromB),"failed "+tv+" "+auto+" "+row);
                }
            Trial test=new Trial("A","7");
            test.failFirst();
            test.state.reset();
            check(test.accepts(new Vod("A","7","Show"),auto),"reset");
            test=new Trial("","7");
            check(!test.accepts(new Vod("C","7","Show"),auto),"unknown current");
            test.failFirst();
            check(!test.accepts(new Vod("C","7","Show"),auto),"unknown failed");
            test=new Trial("A|B","7");
            test.failFirst();
            check(test.accepts(new Vod("A","B|7","Show"),auto),"delimiter");
            test=new Trial("A","");
            check(!test.accepts(new Vod("C","","Show"),auto),"both IDs missing");
        }
        System.out.println("TV_VOD_SOURCE_IDENTITY "+ok+"/"+total+" JVM; manual, auto, failed and reset");
        if(ok!=total)System.exit(1);
    }
}
"""


with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "FallbackIdentity.java"
    path.write_text(project())
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "FallbackIdentity"], check=True)
