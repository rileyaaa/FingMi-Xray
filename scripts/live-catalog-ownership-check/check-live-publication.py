# SPDX-License-Identifier: GPL-3.0-only
"""Deterministic parse completion vs next TV selection. No Android or network."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
model = (src / "model/LiveViewModel.java").read_text(encoding="utf-8")
runner = (src / "model/ViewModelTaskRunner.java").read_text(encoding="utf-8")


def section(start, end):
    offset = model.index(start)
    return model[offset:model.index(end, offset)]


# Keep the real task id checks, constructor, publication methods and onCleared.
# Futures, Handler/LiveData delivery, parse results and lifecycle are doubles.
java = """
import java.time.ZoneId;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;

class Catalog {
    static final Queue<Runnable> ui = new ArrayDeque<>();
    static final Queue<Runnable> workers = new ArrayDeque<>();
    static class App { static void post(Runnable r) { ui.add(r); } }
    static class MutableLiveData<T> {
        final List<T> posted = new ArrayList<>();
        T pending;
        void setValue(T item) { if (item != null) posted.add(item); }
        void postValue(T item) {
            if (pending == null) App.post(() -> { setValue(pending); pending = null; });
            pending = item;
        }
    }
    static class MoreExecutors { static Executor directExecutor() { return Runnable::run; } }
    interface ListenableFuture<T> { boolean cancel(boolean interrupt); }
    record Callback<T>(Consumer<T> success, Consumer<Throwable> failure) {}
    static class FluentFuture<T> implements ListenableFuture<T> {
        final Callable<T> job;
        boolean done;
        FluentFuture(Callable<T> job) { this.job = job; }
        static <R> FluentFuture<R> from(FluentFuture<R> task) { return task; }
        public boolean cancel(boolean interrupt) { return !done; }
        void addCallback(Callback<T> callback, Executor executor) {
            workers.add(() -> {
                // Even cancelled work can race completion; the production
                // generation check, not this double, must reject stale delivery.
                done = true;
                try {
                    T item = job.call();
                    executor.execute(() -> callback.success().accept(item));
                } catch (Exception e) {
                    executor.execute(() -> callback.failure().accept(e));
                }
            });
        }
    }
    static class Task {
        static <T> FluentFuture<T> submit(Callable<T> job, long timeout) { return new FluentFuture<>(job); }
        static <T> Callback<T> callback(Consumer<T> success, Consumer<Throwable> fail) {
            return new Callback<>(success, fail);
        }
    }
    static class LivePlaybackState { void reset() {} }
    static class PlaybackResult<T> {}
    static class LivePlayRequest {}
    static class Epg {}
    static class Notify { static String getError(Throwable t) { return t.getMessage(); } }
    record Live(String name, ZoneId zone) {
        Live() { this("empty", ZoneId.of("UTC")); }
        ZoneId getZoneId() { return zone; }
    }
    static class LiveApi {
        static void parse(Live item) {
            if (item.name().equals("error")) throw new IllegalStateException("old error");
            if (item.name().equals("blank")) throw new IllegalStateException();
        }
    }
    static class Constant { static long TIMEOUT_LIVE=1,TIMEOUT_EPG=1,TIMEOUT_XML=1,TIMEOUT_PARSE_LIVE=1; }
    static """ + runner[runner.index("final class ViewModelTaskRunner"):] + """
    static class LiveViewModel {
""" + section("    private final MutableLiveData", "    public LiveData") + section(
    "    public void parse(", "    public void parseXml") + section(
    "    private void handleParseError(", "    private void handleUrlError") + model[
    model.index("    private void setTimeZone("):].replace("    @Override", "") + """
    static void drain() { while (!ui.isEmpty()) ui.remove().run(); }
    static boolean run(String old, String next, String timing) {
        LiveViewModel vm = new LiveViewModel();
        ZoneId initial = vm.zoneId;
        Live first = new Live(old, ZoneId.of("Asia/Taipei"));
        Live second = new Live(next, ZoneId.of("America/New_York"));
        vm.parse(first);
        if (!timing.equals("workerLate")) workers.remove().run();
        if (next.equals("clear")) vm.onCleared();
        else vm.parse(second);
        if (timing.equals("workerLate")) workers.remove().run();
        if (timing.equals("bothQueued") && !workers.isEmpty()) workers.remove().run();
        drain();
        boolean before = workers.isEmpty() || (vm.live.posted.isEmpty() && vm.error.posted.isEmpty()
            && vm.zoneId.equals(initial));
        if (!workers.isEmpty()) workers.remove().run();
        drain();
        return before && vm.live.posted.equals(switch (next) {
            case "clear", "error" -> List.of();
            case "blank" -> List.of(new Live());
            default -> List.of(second);
        }) && vm.error.posted.equals(next.equals("error") ? List.of("old error") : List.of())
           && vm.zoneId.equals(next.equals("new") ? second.zone() : initial);
    }
    public static void main(String[] args) {
        // A single healthy load still waits for UI delivery. Other task
        // families retain their original direct callback delivery.
        LiveViewModel vm = new LiveViewModel();
        Live item = new Live("new", ZoneId.of("Asia/Taipei"));
        vm.parse(item);
        workers.remove().run();
        if (!vm.live.posted.isEmpty()) throw new AssertionError("premature delivery");
        drain();
        if (!vm.live.posted.equals(List.of(item))) throw new AssertionError("missing live data");
        List<Integer> unrelated = new ArrayList<>();
        vm.execute(LiveViewModel.TaskType.EPG, () -> 7, unrelated::add, error -> {throw new AssertionError();});
        workers.remove().run();
        if (!unrelated.equals(List.of(7)) || !ui.isEmpty()) throw new AssertionError("EPG shifted");
        int total=0, pass=0;
        for (String old:List.of("old","error","blank"))
            for (String next:List.of("new","error","blank","clear"))
                for (String timing:List.of("workerLate","bothQueued","deliverFirst")) {
                    total++;
                    if (run(old,next,timing)) pass++;
                    else System.err.println("FAIL "+old+" -> "+next+" "+timing);
                }
        System.out.println("TV_CATALOG_DELIVERY "+pass+"/"+total+" JVM; task completion vs UI queue");
        if (total!=pass) System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    source = work / "Catalog.java"
    source.write_text(java, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-d", str(work), str(source)], check=True)
    subprocess.run(["java", "-cp", str(work), "Catalog"], check=True)
