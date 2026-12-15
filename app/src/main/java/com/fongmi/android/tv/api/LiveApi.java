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

public class LiveApi {

    public static void parse(@NonNull Live item) throws Exception {
        LiveParser.start(item.recent());
        item.getGroups().removeIf(Group::isEmpty);
        if (item.getGroups().isEmpty() || item.getGroups().get(0).isKeep()) return;
        item.getGroups().add(0, Group.create(R.string.keep));
        LiveConfig.get().applyKeepsToGroups(item.getGroups());
    }

    public static boolean parseXml(@NonNull Live item) {
        boolean parsed = false;
        for (String url : item.getEpgXml()) parsed |= startXml(item, url);
        return parsed;
    }

    @NonNull
    public static Epg getEpg(@NonNull Channel item, @NonNull ZoneId zoneId) {
        for (int offset = -1; offset <= 1; offset++) fetchEpgDay(item, zoneId, offset);
        synchronized (item) {
            return item.getData(zoneId).selected();
        }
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

    private static boolean startXml(Live item, String url) {
        try {
            EpgParser.start(item, url);
            return true;
        } catch (Exception e) {
            e.printStackTrace();
            return false;
        }
    }

    private static void fetchEpgDay(@NonNull Channel item, @NonNull ZoneId zoneId, int offset) {
        String date = LocalDate.now(zoneId).plusDays(offset).format(Formatters.DATE);
        String source, key;
        synchronized (item) {
            source = item.getEpg();
            key = item.getTvgId();
            if (!source.startsWith("http") || hasDay(item, date)) return;
        }
        Epg day = Epg.objectFrom(OkHttp.string(source.replace("{date}", date)), key, date, zoneId);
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
