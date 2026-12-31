package com.fongmi.android.tv.api.config;

import android.text.TextUtils;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.server.Server;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.UrlUtil;
import com.github.catvod.bean.Header;
import com.github.catvod.bean.Proxy;
import com.github.catvod.net.OkHttp;
import com.github.catvod.utils.Json;
import com.github.catvod.utils.Task;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.io.InterruptedIOException;
import java.net.SocketTimeoutException;
import java.util.List;
import java.util.concurrent.CancellationException;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;

abstract class BaseConfig {

    public static final int VOD = 0;
    public static final int LIVE = 1;
    public static final int WALL = 2;

    private final AtomicInteger taskId = new AtomicInteger(0);
    private final Object loadLock = new Object();

    protected boolean sync;
    protected volatile Config config;
    private volatile Future<?> future;
    private volatile int completedLoadId;
    private volatile Object loadSelection = new Object();
    private volatile Object completedSelection;

    protected abstract String getTag();

    protected abstract Config defaultConfig();

    protected abstract void load(Config config) throws Throwable;

    protected void loadSynchronously(Config config, BooleanSupplier current) throws Throwable {
        load(config);
    }

    protected abstract boolean isLoaded();

    @FunctionalInterface
    protected interface NoticeLoad {
        Runnable load(Config config, BooleanSupplier isCurrent) throws Throwable;
    }

    protected NoticeLoad noticeLoad() {
        return (selected, isCurrent) -> {
            load(selected);
            return null;
        };
    }

    protected void cancelLoad() {
    }

    public synchronized void ensureLoaded() {
        try {
            if (isLoaded()) return;
            Config fallback = config == null ? defaultConfig() : null;
            Server.get().start();
            Config input;
            int id;
            Object selection;
            Future<?> active;
            synchronized (loadLock) {
                if (config == null) config = fallback;
                input = config;
                id = taskId.get();
                selection = loadSelection;
                active = future;
            }
            boolean idle = active == null || active.isDone();
            loadSynchronously(input, () -> taskId.get() == id && loadSelection == selection);
            if (idle && future == active) markLoadCompleted(id, selection);
        } catch (Throwable e) {
            System.err.println("Source load failed: " + e.getClass().getSimpleName());
        }
    }

    protected void postEvent() {
        ConfigEvent.common();
    }

    public boolean needSync(String url) {
        Config selected = getConfig();
        return sync || selected.isEmpty() || url.equals(selected.getUrl());
    }

    public Config getConfig() {
        return config == null ? defaultConfig() : config;
    }

    protected void setHeaders(List<Header> headers) {
        OkHttp.responseInterceptor().addAll(headers);
    }

    protected void setProxy(List<Proxy> proxy) {
        OkHttp.selector().addAll(proxy);
    }

    protected void setHosts(List<String> hosts) {
        OkHttp.dns().addAll(hosts);
    }

    /** Capture the owner of a delivered callback, including cancellation or a reload of the same source. */
    public final BooleanSupplier currentLoad(Config selected) {
        BooleanSupplier current = loadOwner();
        return () -> config == selected && current.getAsBoolean();
    }

    protected final BooleanSupplier loadOwner() {
        synchronized (loadLock) {
            int id = taskId.get();
            Object selection = loadSelection;
            return () -> taskId.get() == id && loadSelection == selection;
        }
    }

    public void load(Callback callback) {
        loadWithNetworkNotice(callback, null);
    }

    /** Optional transport notice on the UI queue, owned by the same load as its error callback. */
    public void loadWithNetworkNotice(Callback callback, Runnable disconnected) {
        submitLoad(null, callback, disconnected);
    }

    /** Submit a specific selection and return the identity captured by that submission. */
    protected final BooleanSupplier loadOwned(Config selected, Callback callback) {
        return submitLoad(selected, callback, null);
    }

    /** Validate a proposed source without making it the currently published selection. */
    protected final BooleanSupplier loadCandidate(Config selected, Callback callback) {
        if (selected == null) throw new IllegalArgumentException("Missing source candidate");
        return submitLoad(selected, callback, null, true);
    }

    /** Keep an already published catalog usable under the new request generation. */
    protected void candidateStarted() {
    }

    private BooleanSupplier submitLoad(Config selected, Callback callback, Runnable disconnected) {
        return submitLoad(selected, callback, disconnected, false);
    }

    private BooleanSupplier submitLoad(Config selected, Callback callback, Runnable disconnected, boolean candidate) {
        int id;
        Object selection;
        synchronized (loadLock) {
            if (candidate) {
                invalidateLoadSelection();
                candidateStarted();
            }
            selection = loadSelection;
            if (!candidate && selected != null && config != selected) return () -> false;
            id = taskId.incrementAndGet();
            NoticeLoad attempt = noticeLoad();
            if (future != null && !future.isDone()) {
                cancelLoad();
                future.cancel(true);
            }
            Config input = selected == null ? config : selected;
            future = Task.submit(() -> loadConfig(id, selection, input, callback, attempt, disconnected));
        }
        callback.start();
        return () -> taskId.get() == id && loadSelection == selection;
    }

    public void cancel() {
        synchronized (loadLock) {
            taskId.incrementAndGet();
            cancelLoad();
            OkHttp.cancel(getTag());
            if (future != null && !future.isDone()) future.cancel(true);
        }
    }

    private void loadConfig(int id, Object selection, Config config, Callback callback, NoticeLoad attempt, Runnable disconnected) {
        BooleanSupplier current = () -> taskId.get() == id && loadSelection == selection;
        try {
            Server server = Server.get();
            synchronized (server) {
                // A cancelled worker may already be waiting on the listener during exit.
                if (!current.getAsBoolean()) return;
                server.start();
            }
            synchronized (loadLock) {
                if (!current.getAsBoolean()) return;
                OkHttp.cancel(getTag());
            }
            Runnable showNotice = attempt.load(config, current);
            if (!current.getAsBoolean()) return;
            completeLoad(id, selection, config, callback, showNotice, current);
        } catch (Throwable e) {
            if (isCanceled(e)) return;
            System.err.println("Source load failed: " + e.getClass().getSimpleName());
            if (!current.getAsBoolean()) return;
            App.post(() -> {
                if (!current.getAsBoolean()) return;
                if (disconnected != null && (e instanceof java.net.UnknownHostException
                        || e instanceof SocketTimeoutException || e instanceof java.net.SocketException)) {
                    disconnected.run();
                }
                if (current.getAsBoolean()) callback.error(TextUtils.isEmpty(config.getUrl()) ? "" : Notify.getError(R.string.error_config_get, e));
            });
        }
        if (current.getAsBoolean()) postEvent();
    }

    private void completeLoad(int id, Object selection, Config config, Callback callback, Runnable showNotice, BooleanSupplier current) {
        if (config.getType() == VOD || config.getType() == LIVE) {
            synchronized (loadLock) {
                if (Thread.currentThread().isInterrupted() || !current.getAsBoolean()) return;
                if (persistCompletedSelection() && config.equals(this.config)) config.update();
            }
        } else {
            synchronized (loadLock) {
                if (Thread.currentThread().isInterrupted() || !current.getAsBoolean()) return;
                if (persistCompletedSelection() && config.equals(this.config)) config.update();
            }
        }
        String notice = showNotice == null ? config.getNotice() : null;
        App.post(() -> {
            if (!current.getAsBoolean()) return;
            if (showNotice == null) Notify.show(notice);
            else showNotice.run();
            if (!current.getAsBoolean()) return;
            markLoadCompleted(id, selection);
            callback.success();
        });
    }

    /** Wallpaper publishes its validated file pair and durable selection together. */
    protected boolean persistCompletedSelection() {
        return true;
    }

    private void markLoadCompleted(int id, Object selection) {
        synchronized (loadLock) {
            if (taskId.get() != id || loadSelection != selection) return;
            completedSelection = selection;
            completedLoadId = id;
        }
    }

    protected boolean isCanceled(Throwable e) {
        if (Thread.currentThread().isInterrupted()) return true;
        boolean canceled = false;
        boolean timedOut = false;
        for (Throwable current = e; current != null; current = current.getCause()) {
            if (current instanceof InterruptedException || current instanceof CancellationException) return true;
            canceled |= current instanceof InterruptedIOException || "Canceled".equals(current.getMessage());
            timedOut |= current instanceof SocketTimeoutException;
        }
        return canceled && !timedOut;
    }

    protected JsonArray fetchArray(JsonObject object, String key) {
        if (!object.has(key)) return new JsonArray();
        JsonElement element = object.get(key);
        if (element.isJsonObject()) return new JsonArray();
        if (element.isJsonPrimitive()) element = fetch(element.getAsString());
        JsonArray result = new JsonArray();
        for (JsonElement item : element.getAsJsonArray()) {
            if (item.isJsonPrimitive()) result.addAll(fetch(item.getAsString()));
            else if (item.isJsonObject()) result.add(item);
        }
        return result;
    }

    private JsonArray fetch(String url) {
        try {
            JsonElement parsed = Json.parse(OkHttp.string(UrlUtil.convert(url)));
            return parsed.isJsonArray() ? parsed.getAsJsonArray() : new JsonArray();
        } catch (Exception e) {
            return new JsonArray();
        }
    }

    /** A synchronous selection change also retires work for the same config object. */
    protected final void changeLoadSelection(Runnable change) {
        synchronized (loadLock) {
            invalidateLoadSelection();
            change.run();
        }
    }

    protected final BooleanSupplier selectionOwner() {
        synchronized (loadLock) {
            Object selection = loadSelection;
            return () -> loadSelection == selection;
        }
    }

    /** Publish only already prepared source state, serialized with cancellation/submission. */
    protected final <T> T publishLoad(BooleanSupplier current, Supplier<T> publish) {
        synchronized (loadLock) {
            if (Thread.currentThread().isInterrupted() || !current.getAsBoolean())
                throw new CancellationException("Source load retired");
            return publish.get();
        }
    }

    protected static void restoreSelections(Runnable restore) {
        BaseConfig vod = VodConfig.get(), live = LiveConfig.get(), wall = WallConfig.get();
        synchronized (vod.loadLock) {
            synchronized (live.loadLock) {
                synchronized (wall.loadLock) {
                    restore.run();
                    vod.invalidateLoadSelection();
                    live.invalidateLoadSelection();
                    wall.invalidateLoadSelection();
                }
            }
        }
    }

    /** Retire readiness when a source selection is reset or replaced outside the task queue. */
    protected final void invalidateLoadSelection() {
        loadSelection = new Object();
    }

    public final boolean hasCompletedAsyncLoad() {
        int id = taskId.get();
        if (id == 0 && completedSelection == null) return isLoaded();
        return id == completedLoadId && completedSelection == loadSelection;
    }
}
