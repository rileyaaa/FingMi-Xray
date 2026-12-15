package com.fongmi.android.tv.api;

import androidx.annotation.NonNull;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.api.loader.BaseLoader;
import com.fongmi.android.tv.api.parser.EpgParser;
import com.fongmi.android.tv.api.parser.LiveParser;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Epg;
import com.fongmi.android.tv.bean.EpgData;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.playback.live.LiveSourceAdmission;
import com.fongmi.android.tv.player.extractor.Source;
import com.fongmi.android.tv.player.extractor.Strm;
import com.fongmi.android.tv.utils.Formatters;
import com.github.catvod.net.OkHttp;

import java.io.IOException;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;
import java.util.function.Consumer;

public class LiveApi {

    public static void parse(@NonNull Live item) throws Exception {
        LiveParser.start(item.recent());
        item.getGroups().removeIf(Group::isEmpty);
        if (item.getGroups().isEmpty() || item.getGroups().get(0).isKeep()) return;
        item.getGroups().add(0, Group.create(R.string.keep));
        LiveConfig.get().applyKeepsToGroups(item.getGroups());
    }

    public static boolean parseXml(@NonNull Live item) {
        return parseXml(item, null);
    }

    public static boolean parseXml(@NonNull Live item, okhttp3.Call.Factory calls) {
        boolean parsed = false;
        for (String url : item.getEpgXml()) {
            if (Thread.currentThread().isInterrupted()) break;
            parsed |= startXml(item, url, calls);
        }
        return parsed;
    }

    @NonNull
    public static Epg getEpg(@NonNull Channel item, @NonNull ZoneId zoneId) {
        return getEpg(item, zoneId, null);
    }

    @NonNull
    public static Epg getEpg(@NonNull Channel item, @NonNull ZoneId zoneId, okhttp3.Call.Factory calls) {
        for (int offset = -1; offset <= 1; offset++) {
            if (Thread.currentThread().isInterrupted()) break;
            fetchEpgDay(item, zoneId, offset, calls);
        }
        synchronized (item) {
            return item.getData(zoneId).selected();
        }
    }

    public static void getPlaybackEpg(Channel item, ZoneId zoneId, okhttp3.Call.Factory calls, Consumer<Epg> publish) {
        LocalDate date = LocalDate.now(zoneId);
        GuidePublication previous = null;
        // Cached rows and today's response must not wait for a slow adjacent day.
        for (int offset : new int[]{0, -1, 1}) {
            if (Thread.currentThread().isInterrupted()) return;
            previous = publishPlaybackEpg(item, zoneId, previous, false, publish);
            if (Thread.currentThread().isInterrupted()) return;
            fetchEpgDay(item, zoneId, date.plusDays(offset), calls);
        }
        if (!Thread.currentThread().isInterrupted()) publishPlaybackEpg(item, zoneId, previous, true, publish);
    }

    private record GuidePublication(List<EpgData> rows, int onAir) {}

    private static GuidePublication publishPlaybackEpg(Channel item, ZoneId zoneId, GuidePublication previous,
                                                    boolean finished, Consumer<Epg> publish) {
        Epg next;
        GuidePublication progress;
        synchronized (item) {
            next = item.getData(zoneId);
            List<EpgData> rows = next.getList();
            int onAir = next.getInRange();
            if (previous == null ? rows.isEmpty() && !finished
                    : previous.onAir() == onAir && sameGuideRows(previous.rows(), rows)) return previous;
            if (Thread.currentThread().isInterrupted()) return previous;
            // These rows are shared with the TV's catch-up selection. Only the UI marks them.
            progress = new GuidePublication(List.copyOf(rows), onAir);
        }
        publish.accept(next);
        return progress;
    }

    private static boolean sameGuideRows(List<EpgData> first, List<EpgData> second) {
        if (first.size() != second.size()) return false;
        for (int i = 0; i < first.size(); i++) if (first.get(i) != second.get(i)) return false;
        return true;
    }

    @NonNull
    public static Result getUrl(@NonNull Channel item) throws Exception {
        return getUrl(item,(LiveSourceAdmission.Ticket)null);
    }

    @NonNull
    public static Result getUrl(@NonNull Channel item,LiveSourceAdmission.Ticket ticket) throws Exception {
        item = item.playbackSource();
        Result result = resolveUrl(item,ticket,false);
        item.applyAuth(result);
        return result;
    }

    @NonNull
    public static Result getUrl(@NonNull Channel item, @NonNull EpgData data) throws Exception {
        return getUrl(item,data,null);
    }

    @NonNull
    public static Result getUrl(@NonNull Channel item,@NonNull EpgData data,LiveSourceAdmission.Ticket ticket) throws Exception {
        item = item.playbackSource();
        Result result = resolveUrl(item,ticket,true);
        if (Source.isPush(result.getUrl().v())) return result;
        result.setTimeshift(null);
        result.setUrl(item.getCatchup().format(result.getRealUrl(), data));
        BaseLoader.get().requireProxy(result.getRealUrl());
        if (item.isRtsp()) result.getHeader().put("rtsp_range", data.getRange());
        item.applyAuth(result);
        return result;
    }

    private static Result resolveUrl(Channel item,LiveSourceAdmission.Ticket ticket,boolean catchup) throws Exception {
        Result result=item.result();
        boolean pointer=Strm.isRemotePointer(result.getUrl().uri());
        return LiveSourceAdmission.resolve(ticket,pointer,() -> {
            if (ticket != null && !ticket.acceptsSource(result.getRealUrl())) {
                throw new IOException("直播線路已變更，請重新選台。");
            }
            Source.get().stop();
            result.setUrl(Source.get().fetch(result));
            return result;
        },() -> {
            // Catch-up formatting needs a resolved URL. Do not apply it to the
            // pointer or resolve through the unscoped path just to obtain it.
            if (catchup) throw new IOException("Xray 尚未支援這個回看的 STRM 指標，未改用直連。");
            result.setHeldRemoteStrm(ticket);
            result.setParse(0);
            return result;
        });
    }

    private static boolean startXml(Live item, String url, okhttp3.Call.Factory calls) {
        try {
            EpgParser.start(item, url, calls);
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    private static String guideBody(String url, okhttp3.Call.Factory calls) {
        if (calls == null) return OkHttp.string(url);
        try (var response = calls.newCall(new okhttp3.Request.Builder().url(url).build()).execute()) {
            return response.isSuccessful() ? response.body().string() : "";
        } catch (IOException | RuntimeException failed) {
            return ""; // Never retry with the global client or log a guide URL.
        }
    }

    private static void fetchEpgDay(@NonNull Channel item, @NonNull ZoneId zoneId, int offset, okhttp3.Call.Factory calls) {
        fetchEpgDay(item, zoneId, LocalDate.now(zoneId).plusDays(offset), calls);
    }

    private static void fetchEpgDay(Channel item, ZoneId zoneId, LocalDate dayDate, okhttp3.Call.Factory calls) {
        String date = dayDate.format(Formatters.DATE);
        String source, key;
        synchronized (item) {
            source = item.getEpg();
            key = item.getTvgId();
            if (!source.startsWith("http") || hasDay(item, date)) return;
        }
        Epg day = Epg.objectFrom(guideBody(source.replace("{date}", date), calls), key, date, zoneId);
        if (!day.equal(date) || !key.equals(day.getKey())) return;
        // The source or cached day can change while the response is in flight.
        synchronized (item) {
            if (!source.equals(item.getEpg()) || !key.equals(item.getTvgId())) return;
            // An in-flight response may fill an empty day, never replace existing programmes.
            for (Epg cached : item.getDataList()) {
                if (!cached.equal(date)) continue;
                if (!key.equals(cached.getKey()) || !cached.getList().isEmpty() || day.getList().isEmpty()) return;
            }
            item.setData(day);
        }
    }

    private static boolean hasDay(Channel item, String date) {
        return item.getDataList().stream().anyMatch(epg -> epg.equal(date));
    }
}
