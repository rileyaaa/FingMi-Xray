package com.fongmi.android.tv.api.config;

import android.text.TextUtils;

import com.fongmi.android.tv.api.LiveApi;
import com.fongmi.android.tv.api.loader.BaseLoader;
import com.fongmi.android.tv.api.parser.LiveParser;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.Depot;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.bean.Keep;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.bean.Rule;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.setting.LiveSetting;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.UrlUtil;
import com.github.catvod.bean.Header;
import com.github.catvod.bean.Proxy;
import com.github.catvod.utils.Auth;
import com.github.catvod.utils.Decoder;
import com.github.catvod.utils.Json;
import com.github.catvod.utils.UriUtil;
import com.google.gson.JsonObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;
import java.util.function.Function;
import java.util.stream.Collectors;

public class LiveConfig extends BaseConfig {

    private static final String TAG = LiveConfig.class.getSimpleName();

    private Live home;
    private List<Live> lives;
    private List<Rule> rules;
    private List<String> ads;
    private final AtomicLong readOrder = new AtomicLong();
    // Together with the catalog, these fields are committed under BaseConfig's load lock.
    private TextPublication textPublication;

    private record Read(long order, Config requested, BooleanSupplier current) { }

    private record TextPublication(Read request, Live live) { }

    public static LiveConfig get() {
        return Loader.INSTANCE;
    }

    public static String getUrl() {
        return get().getConfig().getUrl();
    }

    public static String getDesc() {
        return get().getConfig().getDesc();
    }

    public static String getResp() {
        return get().getHome().getCore().getResp();
    }

    public static int getHomeIndex() {
        return get().getLives().indexOf(get().getHome());
    }

    public static boolean isOnly() {
        return get().getLives().size() == 1;
    }

    public static boolean isEmpty() {
        return get().getHome().isEmpty();
    }

    public static boolean hasUrl() {
        return !TextUtils.isEmpty(getUrl());
    }

    public static void load(Config config, Callback callback) {
        get().clear().config(config).load(callback);
    }

    public LiveConfig init() {
        return config(Config.live());
    }

    public LiveConfig config(Config config) {
        boolean hasSource = !config.isEmpty();
        boolean syncSource = hasSource && config.getUrl().equals(VodConfig.getUrl());
        changeLoadSelection(() -> {
            this.config = config;
            if (hasSource) this.sync = syncSource;
        });
        return this;
    }

    public LiveConfig clear() {
        changeLoadSelection(() -> {
            ads = null;
            home = null;
            lives = null;
            rules = null;
            textPublication = null;
            RuleConfig.get().invalidate();
        });
        return this;
    }

    @Override
    protected String getTag() {
        return TAG;
    }

    @Override
    protected Config defaultConfig() {
        return Config.live();
    }

    @Override
    protected void postEvent() {
        super.postEvent();
        ConfigEvent.live();
    }

    @Override
    protected void load(Config config) throws Throwable {
        loadSynchronously(config, currentLoad(config));
    }

    @Override
    protected void loadSynchronously(Config config, BooleanSupplier current) throws Throwable {
        Read request = new Read(readOrder.incrementAndGet(), config, current);
        maybeBootText(read(config, request), current);
    }

    @Override
    protected NoticeLoad noticeLoad() {
        // Stamp submission order, not the time its worker happens to start.
        long order = readOrder.incrementAndGet();
        return (config, current) -> {
            Read request = new Read(order, config, current);
            final Live loadedText;
            try {
                loadedText = read(config, request);
            } catch (IOException failure) {
                // The same selection may already be loaded by a newer synchronous browse.
                // Finish its UI request with actual catalog data, never with an empty fallback.
                if (isCanceled(failure) || !adoptNewerText(request)) throw failure;
                return null;
            }
            if (loadedText == null) return null;
            return () -> {
                Notify.show(config.getNotice());
                maybeBootText(loadedText, current);
            };
        };
    }

    private void maybeBootText(Live live, BooleanSupplier current) {
        if (live != null && current.getAsBoolean() && live == home && (live.isBoot() || LiveSetting.isBoot()))
            ConfigEvent.boot();
    }

    private Live read(Config config, Read request) throws Throwable {
        if (publishLoad(request.current(), () -> newerTextPublished(request))) return null;
        Decoder.Content content = Decoder.load(UrlUtil.convert(config.getUrl()), TAG, Auth.Context.NONE);
        if (publishLoad(request.current(), () -> newerTextPublished(request))) return null;
        String json = content.text();
        if (Json.isObj(json)) return checkJson(config, Json.parse(json).getAsJsonObject(), request);
        return parseText(config, content, request);
    }

    private boolean newerTextPublished(Read request) {
        return textPublication != null && textPublication.request().order() > request.order();
    }

    private boolean adoptNewerText(Read request) {
        return publishLoad(request.current(), () -> newerTextPublished(request)
                && textPublication.request().requested() == request.requested()
                && textPublication.request().current().getAsBoolean()
                && this.config == request.requested() && home == textPublication.live());
    }

    @Override
    protected boolean isLoaded() {
        return !getLives().isEmpty() && !getHome().getGroups().isEmpty();
    }

    @Override
    public synchronized void ensureLoaded() {
        try {
            if (isLoaded()) return;
            super.ensureLoaded();
            LiveApi.parse(getHome());
            LiveApi.parseXml(getHome());
        } catch (Throwable e) {
            System.err.println("Live load failed: " + e.getClass().getSimpleName());
        }
    }

    public void load() {
        if (sync) return;
        load(new Callback());
    }

    private Live parseText(Config config, Decoder.Content content, Read request) {
        Live live = new Live(UriUtil.getName(config.getUrl()), config.getUrl()).sync();
        live.setAuth(content.successful() ? Auth.capture(config.getUrl(), Map.of(), content.url(), content.authorization()) : null);
        LiveParser.text(live, content.text());
        return publishLoad(request.current(), () -> {
            if (newerTextPublished(request)) return null;
            lives = new ArrayList<>(List.of(live));
            applyHome(config, live, false);
            textPublication = new TextPublication(request, live);
            return live;
        });
    }

    private Live checkJson(Config config, JsonObject object, Read request) throws Throwable {
        if (object.has("msg")) throw new Exception(object.get("msg").getAsString());
        if (object.has("urls")) return parseDepot(config, object, request);
        parseConfig(config, object);
        return null;
    }

    private Live parseDepot(Config config, JsonObject object, Read request) throws Throwable {
        List<Depot> items = Depot.arrayFrom(object.getAsJsonArray("urls").toString());
        List<Config> configs = new ArrayList<>();
        for (Depot item : items) configs.add(Config.find(item, LIVE));
        if (configs.isEmpty()) throw new Exception("Depot urls is empty");
        Config next = configs.get(0);
        // Selecting the Depot's child continues this request, never a newer request's identity.
        if (!publishLoad(request.current(), () -> {
            if (newerTextPublished(request)) return false;
            this.config = next;
            return true;
        })) return null;
        Live loadedText = read(next, request);
        if (publishLoad(request.current(), () -> !newerTextPublished(request))) Config.delete(config.getUrl());
        return loadedText;
    }

    private void parseConfig(Config config, JsonObject object) {
        initList(object);
        initLive(config, object);
    }

    public void parse(JsonObject object) {
        initLive(getConfig(), object);
    }

    private void initList(JsonObject object) {
        setHeaders(Header.arrayFrom(fetchArray(object, "headers")));
        setProxy(Proxy.arrayFrom(fetchArray(object, "proxy")));
        setRules(Rule.arrayFrom(fetchArray(object, "rules")));
        setHosts(Json.safeListString(object, "hosts"));
        setAds(Json.safeListString(object, "ads"));
    }

    private void initLive(Config config, JsonObject object) {
        String spider = Json.safeString(object, "spider");
        BaseLoader.get().parseJar(spider, false);
        setLives(Json.safeListElement(object, "lives").stream().map(e -> Live.objectFrom(e, spider)).distinct().collect(Collectors.toCollection(ArrayList::new)));
        Map<String, Live> items = Live.findAll().stream().collect(Collectors.toMap(Live::getName, Function.identity()));
        getLives().forEach(live -> live.sync(items.get(live.getName())));
        setHome(config, getLives().isEmpty() ? new Live() : getLives().stream().filter(item -> item.getName().equals(config.getHome())).findFirst().orElse(getLives().get(0)), false);
    }

    public void setKeep(Channel channel) {
        if (home != null && !channel.getGroup().isHidden()) home.keep(channel).save();
    }

    public void applyKeepsToGroups(List<Group> items) {
        Set<String> key = Keep.getLive().stream().map(Keep::getKey).collect(Collectors.toSet());
        items.stream().filter(group -> !group.isKeep())
                .flatMap(group -> group.getChannel().stream())
                .filter(channel -> key.contains(channel.getName()))
                .forEach(channel -> items.get(0).add(channel));
    }

    public int[] findKeepPosition(List<Group> items) {
        // Only the group and channel delimiters are structural. The line may contain @@@.
        String[] splits = getHome().getKeep().split(AppDatabase.SYMBOL, 3);
        if (splits.length < 3 || splits[2].isEmpty()) return new int[]{1, 0};
        boolean unnamed = splits[1].isEmpty();
        int[] chosen = null;
        int savedLine = -1;
        // The generated first row can share a provider's title, but its merged
        // station may carry another provider's headers and EPG. Try it last:
        // a line found only there still wins over a mere provider name match.
        int first = !items.isEmpty() && items.get(0).isKeep() ? 1 : 0;
        for (int offset = 0; offset < items.size(); offset++) {
            int i = (first + offset) % items.size();
            Group group = items.get(i);
            // The generated copy is not a second independent unnamed station.
            if (unnamed && chosen != null && group.isKeep()) continue;
            if (!group.getName().equals(splits[0])) continue;
            // Preserve Group.find's last-row priority but prefer the actual saved line
            // over a same-named station in an earlier section of a refreshed catalog.
            List<Channel> rows = group.getChannel();
            for (int j = rows.size() - 1; j >= 0; j--) {
                Channel row = rows.get(j);
                if (!row.getName().equals(splits[1])) continue;
                int line = row.findSavedLine(splits[2]);
                if (line == -1) {
                    if (!unnamed && chosen == null) chosen = new int[]{i, j};
                } else if (!unnamed) {
                    row.setIndex(line);
                    return new int[]{i, j};
                } else {
                    // Generated station numbers can move. Only a unique URL identifies
                    // an unnamed row, and a failed lookup must not modify any row.
                    if (chosen != null) return new int[]{1, 0};
                    chosen = new int[]{i, j};
                    savedLine = line;
                }
            }
        }
        if (chosen == null) return new int[]{1, 0};
        if (unnamed) items.get(chosen[0]).getChannel().get(chosen[1]).setIndex(savedLine);
        return chosen;
    }

    public int[] findByChannelNumber(String number, List<Group> items) {
        int num = Integer.parseInt(number);
        for (int i = 0; i < items.size(); i++) {
            int j = items.get(i).find(num);
            if (j != -1) return new int[]{i, j};
        }
        return new int[]{-1, -1};
    }

    public List<Live> getLives() {
        return lives == null ? lives = new ArrayList<>() : lives;
    }

    private void setLives(List<Live> lives) {
        this.lives = lives;
    }

    public List<Rule> getRules() {
        return rules == null ? Collections.emptyList() : rules;
    }

    private void setRules(List<Rule> rules) {
        this.rules = rules;
        RuleConfig.get().invalidate();
    }

    public List<String> getAds() {
        return ads == null ? Collections.emptyList() : ads;
    }

    private void setAds(List<String> ads) {
        this.ads = ads;
        RuleConfig.get().invalidate();
    }

    public Live getHome() {
        return home == null ? new Live() : home;
    }

    public void setHome(Live home) {
        setHome(getConfig(), home, true);
    }

    public Live getLive(String key) {
        return getLives().stream().filter(item -> item.getName().equals(key)).findFirst().orElse(new Live());
    }

    private void setHome(Config config, Live live, boolean save) {
        applyHome(config, live, save);
        if (!save && (home.isBoot() || LiveSetting.isBoot())) ConfigEvent.boot();
    }

    private void applyHome(Config config, Live live, boolean save) {
        home = live;
        home.setSelected(true);
        config.setHome(home.getName());
        if (save) config.save();
        getLives().forEach(item -> item.setSelected(home));
    }

    private static class Loader {
        static volatile LiveConfig INSTANCE = new LiveConfig();
    }
}
