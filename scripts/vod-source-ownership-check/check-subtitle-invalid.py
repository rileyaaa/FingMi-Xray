# SPDX-License-Identifier: GPL-3.0-only
"""Exercise a replacement subtitle search and its late callbacks. Offline JVM only."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"


def method(path, signature):
    hits = re.findall(r"(?ms)^    " + signature + r" \{.*?^    \}", (ROOT / path).read_text())
    (body,) = hits
    return body


dialog = "ui/dialog/SubtitleSearchDialog.java"
api = "api/SubtitleApi.java"
callbacks = method("impl/ApiCallback.java", r"public static void post\(int requestId, AtomicInteger currentId, Runnable action\)")
transport = "\n".join(method(api, sig) for sig in [
    r"public void cancel\(\)", r"private void cancelDownload\(\)", r"private int begin\(\)",
    r"private boolean clearDownload\(Download task\)",
    r"private record SubtitleDownloadCallback[^\n]*",
])
screen = "\n".join(method(dialog, sig) for sig in [
    r"private void search\(\)", r"private void search\(List<Option> ready\)",
    r"private void clearSearch\(\)", r"private void resetSearch\(\)", r"private void resetResults\(\)",
    r"public void onItemClick\(SubtitleSearchItem item\)", r"private void downloadSub\(SubtitleSearchItem item\)",
    r"private void showFileProgress\(\)", r"private void showDownloaded\(List<SubtitleSearchItem> items\)",
    r"private void applySub\(Sub sub\)", r"private boolean hasMore\(\)",
])
java = """
import com.fongmi.android.tv.api.SubtitleQuery;
import java.io.File;
import java.io.IOException;
import java.util.*;
import java.util.function.Consumer;
import java.util.concurrent.atomic.AtomicInteger;

public final class InvalidSubtitle {
    static int total, passed;
    static void check(String name, boolean ok) {
        total++;
        if (ok) passed++;
        System.out.println((ok ? "PASS " : "FAIL ") + name);
    }
    static class App {
        static final ArrayDeque<Runnable> main = new ArrayDeque<>();
        static void post(Runnable r){ main.add(r); }
        static void drain(){ while(!main.isEmpty()) main.remove().run(); }
    }
    static class ApiCallback {
""" + callbacks + """
    }
    enum Service {
        ASSRT(true), ALL(false);
        final boolean episodes;
        Service(boolean b){episodes=b;}
        boolean supportsEpisodes(){return episodes;}
    }
    record Option(Service service) {}
    record Sub(String name) {}
    record SubtitleSearchItem(String name, Service getService, boolean isRemote) {
        boolean hasUrl(){return true;}
        Sub toSub(){return new Sub(name);}
    }
    static class Download {
        boolean cancelled;
        void cancel(){cancelled=true;}
        interface Callback { void error(String msg); void success(File file); }
    }
    static class OkHttp {
        static void cancel(String tag){}
        static void cancel(Object client, String tag){}
    }
    static class SubtitleApi {
        final AtomicInteger requestId = new AtomicInteger();
        final String tag = "synthetic";
        final Object playback = new Object();
        Download download;
        Download.Callback pending;
        final ArrayList<SubtitleQuery> submitted = new ArrayList<>();
        void recordSearch(SubtitleQuery q) { begin(); submitted.add(q); }
        void loadSubtitle(Option o, SubtitleSearchItem item, Consumer<List<SubtitleSearchItem>> ok, Consumer<Exception> error) {
            int id = begin();
            download = new Download();
            pending = new SubtitleDownloadCallback(this, download, id, item, ok, error);
        }
        void completeDownload(int id, SubtitleSearchItem item, File file, Consumer<List<SubtitleSearchItem>> ok, Consumer<Exception> error) {
            ok.accept(List.of(item));
        }
""" + transport + """
    }
    static class R {
        static class string { static final int subtitle_search_episode_invalid = 1; }
    }
    static class Util { static void hideKeyboard(Field f){} }
    static class Field {
        String text="", error;
        boolean focused;
        String getText(){return text;}
        void setError(String e){error=e;}
        void requestFocus(){focused=true;}
    }
    static class SearchBar { final Field keyword = new Field(), episode = new Field(); }
    static class Binding { final SearchBar searchBar = new SearchBar(); }
    static class Pager {
        boolean more;
        void reset(){more=true;}
        void endLoading(boolean value){more=value;}
        boolean isDisable(){return !more;}
    }
    static class Player {
        final ArrayList<Sub> applied = new ArrayList<>();
        void setSub(Sub item){applied.add(item);}
    }
    static class Screen {
        final Binding binding = new Binding();
        final Pager scroller = new Pager();
        final ArrayList<SubtitleSearchItem> adapter = new ArrayList<>();
        final EnumSet<Service> failedSources = EnumSet.noneOf(Service.class);
        final ArrayDeque<List<SubtitleSearchItem>> states = new ArrayDeque<>();
        final Player player = new Player();
        final SubtitleApi api = new SubtitleApi();
        String keyword, episode;
        SubtitleQuery query;
        Map<Service,Integer> offsets = Map.of();
        List<Option> ready = List.of(new Option(Service.ASSRT)), sources = List.of();
        boolean visible, progress, closed;
        int errors, delivered;
        Screen() { binding.searchBar.keyword.text="Synthetic"; binding.searchBar.episode.text="E1"; }
        boolean checkSearchPlayback(){return !closed;}
        String getKeyword(){return binding.searchBar.keyword.text;}
        String getString(int id){return "invalid episode";}
        void requestSearch(){api.recordSearch(query);}
        void openServices(){throw new AssertionError("wrong setup");}
        List<Option> resolveSearchSources(){return ready;}
        void bindSearchStatus(){}
        void showProgress(){progress=true; visible=false;}
        void showResults(boolean empty){progress=false; visible=!empty;}
        void updateBackCallback(){}
        void dismiss(){closed=true;}
        void onEmpty(){}
        void onError(Exception e){errors++;}
        void detail(SubtitleSearchItem i){throw new AssertionError("wrong fixture branch");}
        void replaceItems(List<SubtitleSearchItem> items){adapter.clear(); adapter.addAll(items);}
        void errorInput(){binding.searchBar.episode.text="Season ?";}
        void admitRows(){
            adapter.add(new SubtitleSearchItem("old", Service.ASSRT, true));
            offsets=Map.of(Service.ASSRT,2);
            failedSources.add(Service.ASSRT);
            scroller.endLoading(true);
            showResults(false);
        }
        void queueSearchPage(int id){
            ApiCallback.post(id,api.requestId,()->{ delivered++; admitRows(); });
        }
""" + screen + """
    }

    public static void main(String[] args) {
        // Same enabled providers, reusing the same dialog and current playback.
        Screen a = new Screen();
        a.search();
        int firstId = a.api.requestId.get();
        a.admitRows();
        a.states.push(List.copyOf(a.adapter));
        a.queueSearchPage(firstId);
        a.errorInput();
        a.search();
        check("invalid episode is still focused and explained", a.binding.searchBar.episode.focused && a.binding.searchBar.episode.error != null);
        check("invalid episode sends no request", a.api.submitted.size()==1);
        check("previous rows and nested results retired", a.adapter.isEmpty() && a.states.isEmpty() && !a.visible && !a.progress);
        check("old pagination and provider error state retired", a.offsets.isEmpty() && a.failedSources.isEmpty() && !a.hasMore() && a.query==null);
        a.queueSearchPage(firstId); // network completion racing with the cancel
        App.drain();
        check("reply queued both before and after invalid submit is dropped", a.delivered==0 && a.adapter.isEmpty());

        Screen b=new Screen();
        b.search();
        b.admitRows();
        b.onItemClick(b.adapter.getFirst());
        var download=b.api.download;
        var callback=b.api.pending;
        callback.success(new File("unused-fixture.srt"));
        b.errorInput();
        b.search();
        check("in-flight old file task explicitly cancelled", download.cancelled && b.api.download==null);
        callback.error("old");
        App.drain();
        check("old result cannot auto-apply or dismiss on invalid replacement", b.player.applied.isEmpty() && !b.closed);
        check("stale file error ignored too", b.errors==0);
        b.binding.searchBar.episode.text="Ｓ２Ｅ０３"; // exercise the real NFKC parser
        b.search();
        check("correcting the field still starts the intended episode",
                b.api.submitted.size()==2 && b.api.submitted.getLast().equals(new SubtitleQuery("Synthetic","2","3"))
                        && b.binding.searchBar.episode.error==null && b.progress);
        b.admitRows();
        b.adapter.clear();
        b.adapter.add(new SubtitleSearchItem("corrected", Service.ASSRT, true));
        b.onItemClick(b.adapter.getFirst());
        b.api.pending.success(new File("unused-fixture.srt"));
        App.drain();
        check("only the corrected search's current file applies", b.player.applied.equals(List.of(new Sub("corrected"))) && b.closed);

        Screen oldError = new Screen();
        oldError.search();
        oldError.admitRows();
        oldError.onItemClick(oldError.adapter.getFirst());
        oldError.api.pending.error("old");
        oldError.errorInput();
        oldError.search();
        App.drain();
        check("old file error queued before cancel does not replace validation", oldError.errors==0 && oldError.binding.searchBar.episode.error!=null);

        Screen ordinary = new Screen();
        ordinary.search();
        ordinary.admitRows();
        ordinary.onItemClick(ordinary.adapter.getFirst());
        ordinary.api.pending.success(new File("unused-fixture.srt"));
        App.drain();
        check("uninterrupted current lookup still applies exactly once", ordinary.player.applied.equals(List.of(new Sub("old"))) && ordinary.closed);

        Screen terminal = new Screen();
        terminal.ready = List.of(new Option(Service.ALL));
        terminal.errorInput();
        terminal.search();
        check("provider without episode field still runs a title-only search",
              terminal.api.submitted.equals(List.of(new SubtitleQuery("Synthetic","",""))));
        Screen changed = new Screen();
        changed.search();
        changed.admitRows();
        changed.ready = List.of(new Option(Service.ASSRT), new Option(Service.ALL));
        changed.errorInput();
        changed.search();
        check("existing changed-provider invalidation still clears old rows", changed.adapter.isEmpty() && !changed.progress);

        System.out.println("SUBTITLE_INVALID_REPLACEMENT " + passed + "/" + total + " real query/callback generation; Android/HTTP NOT_RUN");
        if (total != passed) System.exit(1);
    }
}
"""
jdk = Path(sys.argv[1])
with TemporaryDirectory(prefix="subtitle-invalid-") as d:
    harness = Path(d) / "InvalidSubtitle.java"
    harness.write_text(java)
    subprocess.run([jdk / "bin/javac", "-proc:none", "--release", "21", "-d", d,
                    ROOT / "api/SubtitleQuery.java", harness], check=True)
    sys.exit(subprocess.run([jdk / "bin/java", "-classpath", d, "InvalidSubtitle"]).returncode)
