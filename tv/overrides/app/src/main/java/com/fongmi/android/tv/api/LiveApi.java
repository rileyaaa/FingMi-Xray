package com.fongmi.android.tv.api;

import androidx.annotation.NonNull;
import androidx.media3.exoplayer.rtsp.RtspMediaSource;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.api.loader.BaseLoader;
import com.fongmi.android.tv.api.loader.EpgLoader;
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

import java.io.IOException;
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
        return new EpgLoader(item, zoneId, calls, Runnable::run).load();
    }

    public static void getPlaybackEpg(Channel item, ZoneId zoneId, okhttp3.Call.Factory calls, Consumer<Epg> publish) {
        getPlaybackEpg(item, zoneId, calls, publish, Runnable::run);
    }

    public static void getPlaybackEpg(Channel item, ZoneId zoneId, okhttp3.Call.Factory calls,
                                      Consumer<Epg> publish, Consumer<Runnable> commit) {
        EpgLoader loader = new EpgLoader(item, zoneId, calls, commit);
        GuidePublication[] previous = {null};
        previous[0] = publishPlaybackEpg(item, zoneId, previous[0], false, publish);
        loader.load(() -> previous[0] = publishPlaybackEpg(item, zoneId, previous[0], false, publish));
        if (!Thread.currentThread().isInterrupted()) publishPlaybackEpg(item, zoneId, previous[0], true, publish);
    }

    private record GuidePublication(List<EpgData> rows, int onAir) {}

    private static GuidePublication publishPlaybackEpg(Channel item, ZoneId zoneId, GuidePublication previous,
                                                    boolean finished, Consumer<Epg> publish) {
        Epg next;
        GuidePublication progress;
        synchronized (item) {
            next = item.getGuide(zoneId);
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
        if (result.getHeldRemoteStrm() != null) {
            // Format the resolved media, never the pointer itself or a direct probe.
            result.setHeldCatchup(com.fingmi593.tv.ProtectedCatchup.capture(item.getCatchup(), data));
            item.applyAuth(result);
            return result;
        }
        if (Source.isPush(result.getUrl().v())) return result;
        result.setTimeshift(null);
        result.setUrl(item.getCatchup().format(result.getRealUrl(), data));
        BaseLoader.get().requireProxy(result.getRealUrl());
        if (item.isRtsp()) result.setRtspRange(RtspMediaSource.formatClockRange(data.getStartTime(), data.getEndTime()));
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
            result.setUrl(Source.get().fetch(result, ticket != null && ticket.protectsRemotePointer()));
            return result;
        },() -> {
            // The replay snapshot is attached by getUrl only after this owned
            // pointer has been admitted. Resolution remains on the protected lane.
            if (catchup) result.setTimeshift(null);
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
}
