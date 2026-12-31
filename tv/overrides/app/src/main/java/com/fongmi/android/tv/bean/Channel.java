package com.fongmi.android.tv.bean;

import android.text.TextUtils;
import android.view.View;
import android.widget.ImageView;

import androidx.annotation.Nullable;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.gson.HeaderAdapter;
import com.fongmi.android.tv.utils.Formatters;
import com.fongmi.android.tv.utils.ImgUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.github.catvod.utils.Auth;
import com.github.catvod.utils.Trans;
import com.google.common.net.HttpHeaders;
import com.google.gson.JsonElement;
import com.google.gson.annotations.JsonAdapter;
import com.google.gson.annotations.SerializedName;

import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Consumer;

public class Channel {

    public static final String EPG_DATE = "{date}";

    @SerializedName("urls")
    private List<String> urls;
    @SerializedName("number")
    private String number;
    @SerializedName("logo")
    private String logo;
    @SerializedName("epg")
    private String epg;
    @SerializedName("name")
    private String name;
    @SerializedName("ua")
    private String ua;
    @SerializedName("click")
    private String click;
    @SerializedName("format")
    private String format;
    @SerializedName("origin")
    private String origin;
    @SerializedName("referer")
    private String referer;
    @SerializedName("tvgId")
    private String tvgId;
    @SerializedName("tvgName")
    private String tvgName;
    @SerializedName("catchup")
    private Catchup catchup;
    @SerializedName("timeshift")
    private Timeshift timeshift;
    @SerializedName("header")
    @JsonAdapter(HeaderAdapter.class)
    private Map<String, String> header;
    @SerializedName("parse")
    private Integer parse;
    @SerializedName("drm")
    private Drm drm;

    private boolean selected;
    private Group group;
    private String show;
    private int index;
    private volatile List<Epg> dataList;
    private transient boolean epgFromLive;
    private transient Auth.Context auth;
    // Only the generated Favorites row can combine several providers into one station.
    private transient List<Channel> favoriteOwners;
    private transient Object manualPlaybackScope;
    private transient Object favoritePlaybackScope;

    public Channel() {
    }

    public Channel(String name) {
        this.name = name;
    }

    public static Channel objectFrom(JsonElement element) {
        return App.gson().fromJson(element, Channel.class);
    }

    public static Channel create(int number) {
        return new Channel().setNumber(number);
    }

    public static Channel create(String name) {
        return new Channel(name);
    }

    public static Channel create(Channel channel) {
        return new Channel().copy(channel);
    }

    public static Channel favoriteCopy(Channel source) {
        Channel copy = create(source);
        // A rebuilt Favorites row represents the same original provider, not a new choice.
        copy.manualPlaybackScope = source.favoritePlaybackScope();
        // Do not append the other providers' lines to the original channel.
        copy.setUrls(new ArrayList<>(source.getUrls()));
        return copy;
    }

    private synchronized Object favoritePlaybackScope() {
        if (favoritePlaybackScope == null) favoritePlaybackScope = new Object();
        return favoritePlaybackScope;
    }

    public List<String> getUrls() {
        return urls = urls == null ? new ArrayList<>() : urls;
    }

    public void setUrls(List<String> urls) {
        favoriteOwners = null;
        this.urls = urls;
    }

    public void appendFavorite(Channel source) {
        if (source.getUrls().isEmpty()) return;
        List<String> lines = getUrls();
        if (favoriteOwners == null) {
            Channel owner = Channel.create(this);
            owner.manualPlaybackScope = manualPlaybackScope();
            favoriteOwners = new ArrayList<>(Collections.nCopies(lines.size(), owner));
        }
        Channel owner = Channel.favoriteCopy(source);
        favoriteOwners.addAll(Collections.nCopies(source.getUrls().size(), owner));
        if (lines.isEmpty()) copyMetadata(owner);
        lines.addAll(source.getUrls());
    }

    // XML may arrive after the favorites were assembled. Apply it once per
    // contributing source, including those not currently selected.
    public void bindFavoriteGuides(Consumer<Channel> binder) {
        if (favoriteOwners == null) return;
        Channel prior = null;
        for (Channel owner : favoriteOwners) {
            if (owner != prior) binder.accept(owner);
            prior = owner;
        }
    }

    public String getNumber() {
        return TextUtils.isEmpty(number) ? "" : number;
    }

    public void setNumber(String number) {
        this.number = number;
    }

    public Channel setNumber(int number) {
        setNumber(String.format(Locale.getDefault(), "%03d", number));
        return this;
    }

    public String getLogo() {
        return TextUtils.isEmpty(logo) ? "" : logo;
    }

    public void setLogo(String logo) {
        this.logo = logo;
    }

    public String getEpg() {
        return TextUtils.isEmpty(epg) ? "" : epg;
    }

    public void setEpg(String epg) {
        this.epg = epg;
        this.epgFromLive = false;
    }

    public boolean hasEpgOverride() {
        return !epgFromLive && getEpg().startsWith("http");
    }

    public int getEpgHistoryDays() {
        if (!getEpg().contains(EPG_DATE)) return 0;
        int days = getCatchup().getDays();
        return days > 0 && hasCatchup() && !getCatchup().isEmpty() ? days : 0;
    }

    public long getCatchupStart(LocalDate today, ZoneId zoneId) {
        int days = getCatchup().getDays();
        return days == 0 ? 0 : today.minusDays(days).atStartOfDay(zoneId).toInstant().toEpochMilli();
    }

    public String getName() {
        return name == null ? "" : name;
    }

    public void setName(String name) {
        this.name = name;
    }

    public String getShow() {
        return TextUtils.isEmpty(show) ? getName() : show;
    }

    public void setShow(String show) {
        this.show = show;
    }

    public String getUa() {
        return TextUtils.isEmpty(ua) ? "" : ua;
    }

    public void setUa(String ua) {
        this.ua = ua;
    }

    public String getClick() {
        return TextUtils.isEmpty(click) ? "" : click;
    }

    public void setClick(String click) {
        this.click = click;
    }

    public String getFormat() {
        return format;
    }

    public void setFormat(String format) {
        this.format = format;
    }

    public String getOrigin() {
        return TextUtils.isEmpty(origin) ? "" : origin;
    }

    public void setOrigin(String origin) {
        this.origin = origin;
    }

    public String getReferer() {
        return TextUtils.isEmpty(referer) ? "" : referer;
    }

    public void setReferer(String referer) {
        this.referer = referer;
    }

    public String getTvgId() {
        return tvgId == null || tvgId.isEmpty() ? getTvgName() : tvgId;
    }

    public void setTvgId(String tvgId) {
        this.tvgId = tvgId;
    }

    public String getTvgName() {
        return tvgName == null || tvgName.isEmpty() ? getName() : tvgName;
    }

    public void setTvgName(String tvgName) {
        this.tvgName = tvgName;
    }

    public Catchup getCatchup() {
        return catchup == null ? new Catchup() : catchup;
    }

    public void setCatchup(Catchup catchup) {
        this.catchup = catchup;
    }

    public Map<String, String> getHeader() {
        return header == null ? new HashMap<>() : header;
    }

    public void setHeader(Map<String, String> header) {
        this.header = header;
    }

    public Integer getParse() {
        return parse == null ? 0 : parse;
    }

    public void setParse(Integer parse) {
        this.parse = parse;
    }

    public Drm getDrm() {
        return drm;
    }

    public void setDrm(Drm drm) {
        this.drm = drm;
    }

    public Group getGroup() {
        return group;
    }

    public void setGroup(Group group) {
        this.group = group;
    }

    public Epg getData() {
        return getData(ZoneId.systemDefault());
    }

    public synchronized void setData(Epg data) {
        List<Epg> days = new ArrayList<>(getDataList());
        days.removeIf(epg -> epg.equal(data.getDate()));
        days.add(data);
        dataList = days;
    }

    public synchronized void setXmlData(Collection<Epg> days, boolean replace) {
        Map<String, Epg> merged = new LinkedHashMap<>();
        for (Epg epg : getDataList()) merged.put(epg.getDate(), epg);
        for (Epg epg : days) {
            if (replace) merged.put(epg.getDate(), epg);
            else merged.putIfAbsent(epg.getDate(), epg);
        }
        List<Epg> result = new ArrayList<>(merged.values());
        if (replace) result.sort(Comparator.comparing(Epg::getDate));
        dataList = result;
    }

    public Epg getData(ZoneId zoneId) {
        return getData(zoneId, LocalDate.now(zoneId));
    }

    Epg getData(ZoneId zoneId, LocalDate day) {
        return getData(zoneId, day, false);
    }

    public Epg getGuide(ZoneId zoneId) {
        return getData(zoneId, LocalDate.now(zoneId), true);
    }

    private Epg getData(ZoneId zoneId, LocalDate day, boolean guide) {
        String date = day.format(Formatters.DATE);
        long midnight = day.atStartOfDay(zoneId).toInstant().toEpochMilli();
        long nextMidnight = day.plusDays(1).atStartOfDay(zoneId).toInstant().toEpochMilli();
        long guideEnd = guide && getEpg().contains(EPG_DATE) ? day.plusDays(2).atStartOfDay(zoneId).toInstant().toEpochMilli() : nextMidnight;
        boolean showHistory = guide && getEpgHistoryDays() > 0;
        Set<EpgData> programs = new LinkedHashSet<>();
        for (Epg epg : getDataList()) {
            if (guide && epg.isXml()) programs.addAll(epg.getList());
            else addPrograms(programs, epg, date, midnight, nextMidnight, guideEnd, showHistory);
        }
        Epg result = Epg.create(getTvgId(), date);
        record Airing(String title, long start, long end) {}
        java.util.Set<Airing> seen = new java.util.HashSet<>();
        for (EpgData row : programs) {
            if (seen.add(new Airing(row.getTitle(), row.getStartTime(), row.getEndTime()))) result.getList().add(row);
        }
        result.getList().sort(Comparator.comparingLong(EpgData::getStartTime));
        return result;
    }

    private static void addPrograms(Set<EpgData> programs, Epg epg, String date, long midnight, long nextMidnight, long guideEnd, boolean showHistory) {
        List<EpgData> entries = epg.getList();
        boolean headerToday = epg.equal(date);
        boolean includeHistory = showHistory || headerToday || entries.stream().anyMatch(item -> startsWithin(item, midnight, nextMidnight));
        for (EpgData item : entries) {
            boolean include = item.isValidRange() ? item.getStartTime() < guideEnd && (includeHistory || item.getEndTime() > midnight) : headerToday;
            if (include) programs.add(item);
        }
    }

    private static boolean startsWithin(EpgData item, long start, long end) {
        return item.isValidRange() && item.getStartTime() >= start && item.getStartTime() < end;
    }

    public List<Epg> getDataList() {
        List<Epg> days = dataList;
        return days == null ? Collections.emptyList() : Collections.unmodifiableList(days);
    }

    public synchronized void setDataList(List<Epg> list) {
        this.dataList = new ArrayList<>(list);
    }

    public int getIndex() {
        return index;
    }

    public void setIndex(int index) {
        synchronized (this) {
            int next = Math.max(index, 0);
            if (favoriteOwners != null && next < favoriteOwners.size()) {
                Channel owner = favoriteOwners.get(next);
                Channel previous = this.index >= 0 && this.index < favoriteOwners.size() ? favoriteOwners.get(this.index) : null;
                if (owner != previous) {
                    // Retain days fetched for this provider, never for its namesake.
                    if (previous != null) previous.setDataList(getDataList());
                    copyMetadata(owner);
                }
            }
            this.index = next;
        }
    }

    public void setIndex(String line) {
        int saved = findSavedLine(line);
        if (saved >= 0) setIndex(saved);
    }

    public boolean isSelected() {
        return selected;
    }

    public void setSelected(boolean selected) {
        this.selected = selected;
    }

    public void setSelected(Channel item) {
        this.selected = item.equals(this);
    }

    public int getLineVisible() {
        return isOnly() ? View.GONE : View.VISIBLE;
    }

    public void loadLogo(ImageView view) {
        ImgUtil.load(getName(), getLogo(), view, false);
    }

    public void switchLine(boolean next) {
        List<?> urls = getUrls();
        if (urls.isEmpty()) return;
        int size = urls.size();
        int step = next ? 1 : -1;
        setIndex((getIndex() + step + size) % size);
    }

    public String getCurrent() {
        return getCurrent(getIndex());
    }

    private String getCurrent(int index) {
        if (index < 0 || index >= getUrls().size()) return "";
        String url = getUrls().get(index);
        if (url == null) return "";
        // A saved line is matched before switching, when the active row may use a different format.
        Channel owner = favoriteOwners != null && index < favoriteOwners.size() ? favoriteOwners.get(index) : this;
        return (owner.getDrm() != null) ? url : url.split("\\$", 2)[0];
    }

    public int findSavedLine(String line) {
        if (TextUtils.isEmpty(line)) return -1;
        // Current bookmarks use getCurrent(); older ones can include a raw line label.
        // For DRM the entire value is the URL, never a prefix before a dollar sign.
        List<String> lines = getUrls();
        for (int i = 0; i < lines.size(); i++) {
            if (line.equals(lines.get(i)) || line.equals(getCurrent(i))) return i;
        }
        return -1;
    }

    public boolean isOnly() {
        return getUrls().size() == 1;
    }

    public boolean isLast() {
        return getUrls().isEmpty() || getIndex() == getUrls().size() - 1;
    }

    public boolean isRtsp() {
        return getCurrent().startsWith("rtsp");
    }

    public boolean hasCatchup() {
        Catchup catchup = getCatchup();
        if (!catchup.isEmpty() && catchup.getRegex().isEmpty()) return true;
        String url = getCurrent();
        if (catchup.isEmpty() && url.contains("/PLTV/")) {
            catchup = Catchup.PLTV(catchup.getDays());
            setCatchup(catchup);
        }
        return catchup.getRegex().isEmpty() ? !catchup.isEmpty() : catchup.match(url);
    }

    public String getLine() {
        List<String> lines = getUrls();
        int selectedLine = getIndex();
        if (lines.size() <= 1 || selectedLine < 0 || selectedLine >= lines.size()) return "";
        String url = lines.get(selectedLine);
        if (TextUtils.isEmpty(url)) return "";
        String[] sp = url.split("\\$");
        if (sp.length > 1 && !sp[1].isEmpty()) return sp[1];
        return ResUtil.getString(R.string.live_line, selectedLine + 1);
    }

    public Channel group(Group group) {
        setGroup(group);
        return this;
    }

    public void live(Live live) {
        live(live, live);
    }

    // While parsing, the playlist guide can be newer than the published one.
    public void live(Live live, Live guide) {
        auth = live.getAuth();
        if (!live.getUa().isEmpty() && getUa().isEmpty()) setUa(live.getUa());
        if (!live.getClick().isEmpty() && getClick().isEmpty()) setClick(live.getClick());
        if (!live.getHeader().isEmpty() && getHeader().isEmpty()) setHeader(live.getHeader());
        if (!live.getOrigin().isEmpty() && getOrigin().isEmpty()) setOrigin(live.getOrigin());
        if (!live.getCatchup().isEmpty() && getCatchup().isEmpty()) setCatchup(Catchup.decide(getCatchup(), live.getCatchup()));
        if (!live.getReferer().isEmpty() && getReferer().isEmpty()) setReferer(live.getReferer());
        if (guide.getEpg().contains("{") && !getEpg().startsWith("http")) {
            setEpg(guide.getEpgApi().replace("{id}", getTvgId()).replace("{name}", getTvgName()).replace("{epg}", getEpg()));
            epgFromLive = true;
        }
        if (live.getLogo().contains("{") && !getLogo().startsWith("http")) setLogo(live.getLogo().replace("{id}", getTvgId()).replace("{name}", getTvgName()).replace("{logo}", getLogo()));
    }

    public Map<String, String> getHeaders() {
        Map<String, String> headers = new HashMap<>(getHeader());
        if (!getUa().isEmpty()) headers.put(HttpHeaders.USER_AGENT, getUa());
        if (!getOrigin().isEmpty()) headers.put(HttpHeaders.ORIGIN, getOrigin());
        if (!getReferer().isEmpty()) headers.put(HttpHeaders.REFERER, getReferer());
        return headers;
    }

    // Manual playback mode belongs to this provider row, not its name, number or current URL.
    public synchronized Object manualPlaybackScope() {
        if (favoriteOwners != null && index >= 0 && index < favoriteOwners.size()) {
            return favoriteOwners.get(index).manualPlaybackScope();
        }
        if (manualPlaybackScope == null) manualPlaybackScope = new Object();
        return manualPlaybackScope;
    }

    public synchronized int findPlaybackScopeLine(int preferred, String line, Object scope) {
        if (line == null || line.isEmpty() || scope == null) return -1;
        List<String> urls = getUrls();
        if (preferred >= 0 && preferred < urls.size() && line.equals(urls.get(preferred)) && scope == linePlaybackScope(preferred)) {
            return preferred;
        }
        for (int i = 0; i < urls.size(); i++) {
            if (line.equals(urls.get(i)) && scope == linePlaybackScope(i)) return i;
        }
        return -1;
    }

    private Object linePlaybackScope(int index) {
        if (favoriteOwners == null) return manualPlaybackScope();
        return index < favoriteOwners.size() ? favoriteOwners.get(index).manualPlaybackScope() : null;
    }

    // A lookup can finish after the viewer changes lines. Never read two providers
    // across the asynchronous lookup, and never hold a lock during the lookup.
    public synchronized Channel playbackSource() {
        if (favoriteOwners == null) return this;
        Channel snapshot = Channel.create(this);
        snapshot.setUrls(Collections.singletonList(getCurrent()));
        return snapshot;
    }

    public Channel copy(Channel item) {
        setUrls(item.getUrls());
        copyMetadata(item);
        return this;
    }

    private void copyMetadata(Channel item) {
        setCatchup(item.getCatchup());
        timeshift = item.timeshift;
        setReferer(item.getReferer());
        setTvgName(item.getTvgName());
        setHeader(item.getHeader());
        setNumber(item.getNumber());
        setOrigin(item.getOrigin());
        setFormat(item.getFormat());
        setParse(item.getParse());
        setClick(item.getClick());
        setTvgId(item.getTvgId());
        setLogo(item.getLogo());
        setName(item.getName());
        setShow(item.getShow());
        setDataList(item.getDataList());
        setDrm(item.getDrm());
        epg = item.getEpg();
        epgFromLive = item.epgFromLive;
        auth = item.auth;
        setUa(item.getUa());
    }

    public void applyAuth(Result result) {
        result.setAuth(auth == null ? Auth.Context.NONE : auth);
        result.addHeaders(result.getAuth().getHeaders(result.getRealUrl(), result.getHeader()));
    }

    public Result result() {
        Result result = new Result();
        result.setTimeshift(timeshift);
        result.setDrm(getDrm());
        result.setUrl(getCurrent());
        result.setClick(getClick());
        result.setParse(getParse());
        result.setFormat(getFormat());
        result.setHeader(getHeaders());
        return result;
    }

    public Channel trans() {
        if (Trans.pass()) return this;
        this.show = Trans.s2t(name);
        return this;
    }

    @Override
    public boolean equals(@Nullable Object obj) {
        if (this == obj) return true;
        if (!(obj instanceof Channel it)) return false;
        String name1 = getName(), name2 = it.getName();
        String number1 = getNumber(), number2 = it.getNumber();
        if (!name1.isEmpty() && !name2.isEmpty()) return Objects.equals(name1, name2);
        if (!number1.isEmpty() && !number2.isEmpty()) return Objects.equals(number1, number2);
        return false;
    }

    @Override
    public int hashCode() {
        String name = getName(), number = getNumber();
        if (!name.isEmpty()) return Objects.hash(name);
        if (!number.isEmpty()) return Objects.hash(number);
        return 0;
    }
}
