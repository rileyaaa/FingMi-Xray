package androidx.media3.mpvplayer;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiConsumer;
import java.util.function.Predicate;

/** A single Player owns all actions, receipts and event listeners on its own looper. */
public final class TvButtons {
    public interface Reporter { void onMessage(String label, int level, String message); }

    public static final class Entry {
        final String key, generation, name;
        final TvButtonPlan plan;
        final boolean startup;
        String state;
        long completed, client;

        public Entry(String id, String generation, String fileName, String text,
                     boolean command, boolean startup) throws IOException {
            if (id == null || !id.matches("[a-f0-9]{32}") || generation == null ||
                    !generation.matches("[1-9][0-9]{0,18}")) throw new IOException("Invalid TV script identity");
            key = "tv-scripts/" + id;
            this.generation = generation;
            this.startup = startup;
            String stem = fileName != null && fileName.endsWith(".lua")
                    ? fileName.substring(0, fileName.length() - 4) : "";
            name = startup && TvButtonPlan.valid(stem) && !stem.startsWith("tv_") ? stem : "tv_" + id;
            plan = new TvButtonPlan(text, command, startup);
            state = startup ? "loading" : "ready";
        }

        String receipt() {
            return "{\"generation\":\"" + generation + "\",\"name\":\"" + name +
                   "\",\"state\":\"" + state + "\",\"completed\":" + completed +
                   ",\"message\":\"" + ("error".equals(state) ? "TV playback command unavailable" : "") + "\"}";
        }
    }

    private final Predicate<TvButtonPlan.Step> sink;
    private final Map<String, Entry> entries = new LinkedHashMap<>();
    private final Map<String, List<TvButtonPlan.Step>> named = new LinkedHashMap<>();
    private long serial;
    private boolean closed;
    private Reporter listener;
    private int level;
    private final java.util.LinkedHashSet<Runnable> changed = new java.util.LinkedHashSet<>();

    TvButtons(Predicate<TvButtonPlan.Step> sink) { this.sink = sink; }

    /** A receipt lease for the bounded local playback action language, not a Lua VM. */
    public final class Client implements AutoCloseable {
        private final Entry entry;
        private final Runnable observer;
        private final long lease;
        private boolean retired;
        private Client(Entry entry, Runnable observer) { this.entry=entry; this.observer=observer; this.lease=entry.client; }
        public boolean isLoaded() { return !retired && !closed && entries.get(entry.key)==entry && entry.client==lease; }
        @Override public void close() {
            if (retired) return;
            retired=true;
            changed.remove(observer);
            if (entries.get(entry.key)==entry && entry.client==lease) unloadScript(lease);
        }
    }

    public void addScriptDataListener(Runnable listener) { if (!closed) changed.add(listener); }
    public void removeScriptDataListener(Runnable listener) { changed.remove(listener); }
    private void notifyData() {
        for (Runnable listener : new ArrayList<>(changed))
            if (!closed && changed.contains(listener)) listener.run();
    }
    public List<String> getScriptBindings() { return List.copyOf(named.keySet()); }
    public Client openScript(Entry script, Runnable observer, Runnable failed) {
        if (!loadScript(script, (ok,id) -> {})) { failed.run(); return null; }
        Client client=new Client(script,observer);
        changed.add(observer);
        return client;
    }

    public void setLogListener(int level, Reporter next) {
        if (closed) return;
        listener = next;
        this.level = level;
    }

    public void setStartupScripts(List<Entry> scripts, BiConsumer<Entry, Boolean> result) {
        if (closed) return;
        clearStartup();
        Map<String, Integer> names = new HashMap<>();
        for (var script : scripts) names.merge(script.name, 1, Integer::sum);
        for (var script : scripts) {
            if (!script.startup || names.get(script.name) != 1 || entries.containsKey(script.key)) continue;
            entries.put(script.key, script);
            script.plan.bindings.forEach((key, steps) -> named.put(script.name + "/" + key, steps));
        }
        for (var script : scripts) {
            boolean ok = entries.get(script.key) == script && execute(script.plan.press);
            script.state = ok ? "loaded" : "error";
            if (!ok) forgetBindings(script);
            result.accept(script, ok);
        }
    }

    private void forgetBindings(Entry script) {
        for (var key : script.plan.bindings.keySet()) named.remove(script.name + "/" + key);
    }

    public void clearStartup() {
        entries.values().removeIf(script -> script.startup);
        named.clear();
    }

    public boolean loadScript(Entry script, BiConsumer<Boolean, Long> result) {
        if (closed || script.startup || entries.containsKey(script.key) || serial == Long.MAX_VALUE) return false;
        script.client = ++serial;
        entries.put(script.key, script);
        result.accept(true, script.client);
        return true;
    }

    public void unloadScript(long client) {
        if (client > 0) entries.values().removeIf(item -> item.client == client);
    }

    public String getScriptData(String key) {
        var script = entries.get(key);
        return script == null ? null : script.receipt();
    }

    public String getInputBindings() {
        var rows = new ArrayList<String>();
        for (String key : named.keySet())
            rows.add("{\"owner\":\"" + key.substring(0, key.indexOf('/')) + "\",\"cmd\":\"script-binding " + key + "\"}");
        return "[" + String.join(",", rows) + "]";
    }

    private boolean execute(List<TvButtonPlan.Step> steps) {
        // Resolve one local binding only. Never interpret a string as a native command.
        var flat = new ArrayList<TvButtonPlan.Step>();
        for (var step : steps) {
            if (step.target() != null) {
                var expansion = named.get(step.target());
                if (expansion == null || flat.size() + expansion.size() > 64) return false;
                for (var op : expansion) if (op.target() != null) return false;
                flat.addAll(expansion);
            } else {
                if (flat.size() == 64) return false;
                flat.add(step);
            }
        }
        try {
            for (var step : flat) if (closed || !sink.test(step)) return false;
        } catch (RuntimeException unavailable) {
            return false;
        }
        return true;
    }

    public boolean runScriptBinding(String key) {
        if (closed || key == null || !key.matches("tv_[a-f0-9]{32}/run")) return false;
        Entry script = entries.get("tv-scripts/" + key.substring(3, 35));
        if (script == null || script.startup || script.state.equals("running")) return false;
        script.state = "running";
        script.state = execute(script.plan.press) ? "done" : "error";
        script.completed++;
        notifyData();
        return true; // App observes success/error from the generation-bound completion receipt.
    }

    void fileLoaded() {
        for (var script : new ArrayList<>(entries.values())) {
            if (!script.startup || !script.state.equals("loaded") || entries.get(script.key) != script) continue;
            if (execute(script.plan.loaded)) continue;
            script.state = "error";
            forgetBindings(script);
            if (listener != null && level >= 20) listener.onMessage(script.name, 20, "TV playback action unavailable");
        }
    }

    void close() {
        closed = true;
        entries.clear();
        named.clear();
        listener = null;
        changed.clear();
    }
}
