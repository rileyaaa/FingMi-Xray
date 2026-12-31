package com.fongmi.android.tv.api.loader;

import static com.fongmi.android.tv.bean.Channel.EPG_DATE;

import android.util.Log;

import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Epg;
import com.fongmi.android.tv.utils.Formatters;
import com.github.catvod.net.OkHttp;

import java.io.IOException;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;
import java.util.concurrent.TimeUnit;

import okhttp3.Call;
import okhttp3.Response;

public final class EpgLoader {

    private static final String TAG = EpgLoader.class.getSimpleName();
    private static final long REQUEST_BUDGET = TimeUnit.MILLISECONDS.toNanos(Constant.TIMEOUT_EPG - 500);

    private final Channel channel;
    private final ZoneId zoneId;
    private final LocalDate today;
    private final String source;
    private final int line;
    private final String key;
    private final Call.Factory calls;
    private final java.util.function.Consumer<Runnable> commit;
    private volatile boolean cancelled;
    private Call call;

    public EpgLoader(Channel channel, ZoneId zoneId) {
        this(channel, zoneId, null, Runnable::run);
    }

    public EpgLoader(Channel channel, ZoneId zoneId, Call.Factory calls, java.util.function.Consumer<Runnable> commit) {
        this.calls = calls;
        this.commit = commit;
        this.channel = channel;
        this.zoneId = zoneId;
        this.today = LocalDate.now(zoneId);
        synchronized (channel) {
            this.key = channel.getTvgId();
            this.source = channel.getEpg();
            this.line = channel.getIndex();
        }
    }

    public boolean matches(Channel item, ZoneId zoneId) {
        return channel == item && line == item.getIndex() && source.equals(item.getEpg()) && key.equals(item.getTvgId()) && this.zoneId.equals(zoneId) && today.equals(LocalDate.now(zoneId));
    }

    public synchronized void cancel() {
        cancelled = true;
        if (call != null) call.cancel();
    }

    public Epg load() {
        load(null);
        return getGuide().selected();
    }

    public Epg getGuide() {
        return channel.getGuide(zoneId);
    }

    public void load(Runnable onUpdate) {
        if (!canLoad() || !source.startsWith("http")) return;
        try {
            if (source.contains(EPG_DATE)) loadDated(onUpdate);
            else loadShared(onUpdate);
        } catch (IllegalArgumentException e) {
            Log.w(TAG, "Invalid EPG URL");
        }
    }

    private void loadDated(Runnable onUpdate) {
        long deadline = onUpdate == null ? System.nanoTime() + REQUEST_BUDGET : Long.MAX_VALUE;
        int historyDays = channel.getEpgHistoryDays();
        loadDay(today, deadline, onUpdate);
        loadDay(today.minusDays(1), deadline, onUpdate);
        loadDay(today.plusDays(1), deadline, onUpdate);
        for (long offset = 2; offset <= historyDays && canLoadUntil(deadline); offset++) loadDay(today.minusDays(offset), deadline, onUpdate);
    }

    private void loadDay(LocalDate day, long deadline, Runnable onUpdate) {
        if (!canLoadUntil(deadline)) return;
        String date = day.format(Formatters.DATE);
        if (hasDay(date)) return;
        String response = read(source.replace(EPG_DATE, date), Math.min(deadline, System.nanoTime() + REQUEST_BUDGET));
        if (response.isEmpty() || !canLoad()) return;
        List<Epg> days = Epg.parseDays(response, key, date, zoneId);
        if (saveDay(days, date)) publish(onUpdate);
    }

    private boolean saveDay(List<Epg> days, String date) {
        boolean[] changed = {false};
        commit.accept(() -> {
            synchronized (channel) {
                if (!ownsChannel()) return;
                for (Epg epg : days) {
                    if (!epg.equal(date) || !key.equals(epg.getKey())) continue;
                    changed[0] = saveFreshDay(epg);
                    if (epg.isXml()) {
                        // A dated XML response may already contain neighbouring days.
                        // Admit them together so midnight carry-in does not wait for a second request.
                        for (Epg other : days) {
                            if (other != epg && other.isXml() && !other.getDate().isEmpty() && key.equals(other.getKey())) changed[0] |= saveFreshDay(other);
                        }
                    }
                    return;
                }
            }
        });
        return changed[0];
    }

    // Called only under the owning guide's short-write admission and channel lock.
    private boolean saveFreshDay(Epg epg) {
        long now = android.os.SystemClock.elapsedRealtime();
        for (Epg cached : channel.getDataList()) {
            if (!cached.equal(epg.getDate())) continue;
            if (!key.equals(cached.getKey()) || !cached.getList().isEmpty()) return false;
            if (epg.getList().isEmpty() && cached.hasUsableTvGuide(now)) return false;
        }
        epg.markConfirmedEmptyTvGuide(now);
        channel.setData(epg);
        return true;
    }

    private boolean ownsChannel() {
        return canLoad() && matches(channel, zoneId);
    }

    private void loadShared(Runnable onUpdate) {
        if (hasDay(today.minusDays(1).toString()) && hasDay(today.toString()) && hasDay(today.plusDays(1).toString())) return;
        String response = read(source, System.nanoTime() + REQUEST_BUDGET);
        if (!canLoad() || response.isEmpty()) return;
        if (saveShared(Epg.parseDays(response, key, zoneId))) publish(onUpdate);
    }

    private boolean saveShared(List<Epg> days) {
        boolean[] changed = {false};
        commit.accept(() -> {
            synchronized (channel) {
                if (!ownsChannel()) return;
                for (Epg epg : days) {
                    if (epg.getDate().isEmpty() || !key.equals(epg.getKey())) continue;
                    changed[0] |= saveFreshDay(epg);
                }
            }
        });
        return changed[0];
    }

    private void publish(Runnable onUpdate) {
        if (onUpdate != null && canLoad()) onUpdate.run();
    }

    private boolean hasDay(String date) {
        long now = android.os.SystemClock.elapsedRealtime();
        return channel.getDataList().stream().anyMatch(epg -> epg.equal(date) && key.equals(epg.getKey()) && epg.hasUsableTvGuide(now));
    }

    private boolean canLoad() {
        return !cancelled && !Thread.currentThread().isInterrupted();
    }

    private boolean canLoadUntil(long deadline) {
        return canLoad() && (deadline == Long.MAX_VALUE || deadline - System.nanoTime() > 0);
    }

    private String read(String url, long deadline) {
        Call request = null;
        try {
            request = calls == null ? OkHttp.newCall(url) : calls.newCall(new okhttp3.Request.Builder().url(url).build());
            request.timeout().deadlineNanoTime(deadline);
            synchronized (this) {
                if (!ownsChannel()) {
                    request.cancel();
                    return "";
                }
                call = request;
            }
            try (Response response = request.execute()) {
                if (response.isSuccessful() && response.body() != null) return response.body().string();
                Log.w(TAG, "EPG request returned HTTP " + response.code());
                return "";
            }
        } catch (IOException | RuntimeException e) {
            if (canLoad()) Log.w(TAG, "EPG request failed");
            return ""; // No global-client retry and no URL/credential exception in logs.
        } finally {
            synchronized (this) {
                if (call == request) call = null;
            }
        }
    }
}
