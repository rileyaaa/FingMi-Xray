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
import com.google.gson.JsonElement;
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
    private BooleanSupplier homeSelection;
    private List<Live> lives;
    private List<Rule> rules;
    private List<String> ads;
    private final AtomicLong readOrder = new AtomicLong();
    // Together with the catalog, these fields are committed under BaseConfig's load lock.
    private TextPublication textPublication;
    private long catalogOrder;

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
        if (config.isEmpty()) get().clear().config(config).load(callback);
        else get().loadCandidate(config, callback);
    }

    @Override
    protected void candidateStarted() {
        // A failed replacement leaves these exact published rows and selection intact.
        if (home != null) homeSelection = selectionOwner();
    }

    /** Called only under publishLoad after the entire candidate has validated. */
    private void acceptCatalogSelection(Config accepted) {
        if (accepted.getId() == 0 && !accepted.isEmpty())
            accepted.setId(Config.find(accepted.getUrl(), LIVE).getId());
        this.config = accepted;
        if (!accepted.isEmpty()) this.sync = accepted.getUrl().equals(VodConfig.getUrl());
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
            homeSelection = null;
            lives = null;
            rules = null;
            textPublication = null;
            catalogOrder = 0;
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
        if (publishLoad(request.current(), () -> newerCatalogPublished(request))) return null;
        Decoder.Content content = Decoder.load(UrlUtil.convert(config.getUrl()), TAG, Auth.Context.NONE);
        if (publishLoad(request.current(), () -> newerCatalogPublished(request))) return null;
        String json = withoutCatalogBom(content.text());
        if (json.trim().isEmpty()) throw new IOException();
        if (Json.isObj(json)) {
            JsonObject object = Json.parse(json).getAsJsonObject();
            if (!content.successful() && !object.has("msg")) throw new IOException();
            return checkJson(config, object, request);
        }
        if (!content.successful()) throw new IOException();
        return parseText(config, content, request);
    }

    private boolean newerCatalogPublished(Read request) {
        return catalogOrder > request.order();
    }

    private boolean adoptNewerText(Read request) {
        return publishLoad(request.current(), () -> newerCatalogPublished(request)
                && textPublication != null && textPublication.request().requested() == request.requested()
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

    private Live parseText(Config config, Decoder.Content content, Read request) throws IOException {
        String text = withoutCatalogBom(content.text());
        if (isHtmlCatalogResponse(text)) throw new IOException();
        Live live = new Live(UriUtil.getName(config.getUrl()), config.getUrl()).sync();
        live.setAuth(content.successful() ? Auth.capture(config.getUrl(), Map.of(), content.url(), content.authorization()) : null);
        LiveParser.text(live, text);
        boolean hasLines = live.getGroups().stream().flatMap(group -> group.getChannel().stream())
                .anyMatch(channel -> channel.getUrls().stream().anyMatch(line -> line != null && !line.trim().isEmpty()));
        if (!hasLines && !isExplicitEmptyCatalog(text)) throw new IOException();
        return publishLoad(request.current(), () -> {
            if (newerCatalogPublished(request)) return null;
            acceptCatalogSelection(config);
            setRules(new ArrayList<>());
            setAds(new ArrayList<>());
            lives = new ArrayList<>(List.of(live));
            applyHome(config, live, false);
            textPublication = new TextPublication(request, live);
            catalogOrder = request.order();
            return live;
        });
    }

    private static String withoutCatalogBom(String text) {
        return text.startsWith("\uFEFF") ? text.substring(1) : text;
    }

    private static boolean isHtmlCatalogResponse(String text) {
        String first = text.trim().toLowerCase(java.util.Locale.ROOT);
        // Reject an unmistakable HTML document, even if its page text has a
        // comma and an http link that would look like a TXT row.
        return htmlTag(first, "<!doctype html") || htmlTag(first, "<html");
    }

    private static boolean htmlTag(String text, String start) {
        return text.startsWith(start) && (text.length() == start.length()
                || text.charAt(start.length()) == '>' || Character.isWhitespace(text.charAt(start.length())));
    }

    private static boolean isExplicitEmptyCatalog(String text) {
        if (Json.isArray(text)) {
            // The same group JSON format accepted by LiveParser.start().
            for (JsonElement item : Json.parse(text).getAsJsonArray()) {
                if (!item.isJsonObject()) return false;
                JsonElement channels = item.getAsJsonObject().get("channel");
                if (channels == null || !channels.isJsonArray() || channels.getAsJsonArray().size() != 0) return false;
            }
            return true;
        }
        boolean declared = false;
        for (String raw : text.replace("\r\n", "\n").replace('\r', '\n').split("\n")) {
            String line = raw.trim();
            if (line.isEmpty()) continue;
            if (line.startsWith("#EXTINF")) return false; // an unfinished station is not an explicit clear
            if (line.startsWith("#EXTM3U") && (line.length() == 7 || Character.isWhitespace(line.charAt(7))
                    || line.charAt(7) == ':' || line.charAt(7) == ',')) {
                declared = true;
                continue;
            }
            int comma = line.indexOf(',');
            if ("#genre#".equals(line) || (comma >= 0 && "#genre#".equals(line.substring(comma + 1).trim()))) {
                declared = true;
                continue;
            }
            if (line.startsWith("#")) continue;
            int eq = line.indexOf('=');
            if (eq >= 0 && switch (line.substring(0, eq)) {
                case "ua", "parse", "click", "header", "format", "origin", "referer", "forceKey" -> true;
                default -> false;
            }) continue;
            return false;
        }
        return declared;
    }

    private Live checkJson(Config config, JsonObject object, Read request) throws Throwable {
        if (object.has("msg")) throw new Exception(object.get("msg").getAsString());
        if (object.has("urls")) return parseDepot(config, object, request);
        if (isInlineCatalog(object)) {
            JsonElement declaration = object.get("lives");
            // Json.safeListElement accepts one object as well as an array.
            // Preserve both; an unrelated JSON error is not an empty live list.
            if (declaration == null || (!declaration.isJsonObject() && !declaration.isJsonArray())) throw new IOException();
            Live live = publishInlineCatalog(config, object, request);
            maybeBootText(live, request.current());
        } else {
            parseConfig(config, object, request);
        }
        return null;
    }

    private static boolean isInlineCatalog(JsonObject object) {
        return Json.safeString(object, "spider").isEmpty() && emptyOption(object, "headers")
                && emptyOption(object, "proxy") && emptyOption(object, "rules") && emptyOption(object, "hosts");
    }

    private static boolean emptyOption(JsonObject object, String key) {
        JsonElement value = object.get(key);
        // Placeholders emitted by ordinary JSON serializers are no-op lists.
        // A non-empty list, an external path, null or malformed input still uses the old decoder.
        return value == null || (value.isJsonArray() && value.getAsJsonArray().size() == 0);
    }

    private Live publishInlineCatalog(Config config, JsonObject object, Read request) {
        List<Live> prepared = Json.safeListElement(object, "lives").stream()
                .map(e -> Live.objectFrom(e, "")).distinct().collect(Collectors.toCollection(ArrayList::new));
        Map<String, Live> saved = Live.findAll().stream().collect(Collectors.toMap(Live::getName, Function.identity()));
        prepared.forEach(item -> item.sync(saved.get(item.getName())));
        List<String> nextAds = Json.safeListString(object, "ads");
        return publishLoad(request.current(), () -> {
            if (newerCatalogPublished(request)) return null;
            acceptCatalogSelection(config);
            setRules(new ArrayList<>());
            setAds(nextAds);
            setLives(prepared);
            Live selected = prepared.isEmpty() ? new Live() : prepared.stream()
                    .filter(item -> item.getName().equals(config.getHome())).findFirst().orElse(prepared.get(0));
            applyHome(config, selected, false);
            textPublication = null;
            catalogOrder = request.order();
            return selected;
        });
    }

    private record VodLiveHandoff(Live selected, BooleanSupplier current) { }

    boolean adoptOrdinaryVodLives(Config vod, JsonObject object, BooleanSupplier vodCurrent) {
        if (!isInlineCatalog(object)) return false;
        if (!vodCurrent.getAsBoolean()) return true;
        BooleanSupplier priorLive = loadOwner();
        long order = readOrder.incrementAndGet();
        List<Live> prepared = null;
        if (needSync(vod.getUrl())) {
            prepared = Json.safeListElement(object, "lives").stream()
                    .map(e -> Live.objectFrom(e, "")).distinct().collect(Collectors.toCollection(ArrayList::new));
            Map<String, Live> items = Live.findAll().stream().collect(Collectors.toMap(Live::getName, Function.identity()));
            prepared.forEach(live -> live.sync(items.get(live.getName())));
        }
        List<Live> ready = prepared;
        VodLiveHandoff active = publishLoad(() -> true, () -> {
            if (!vodCurrent.getAsBoolean()) return null;
            // Keep the linked source available in Live history without choosing it.
            Config linked = Config.find(vod, LIVE).save();
            if (ready == null || !priorLive.getAsBoolean() || !needSync(vod.getUrl())
                    || catalogOrder > order || !vodCurrent.getAsBoolean()) return null;
            // Persisting the regular Live selection and replacing the visible rows
            // must be one Live-owned operation, not config().parse() on two owners.
            config(linked.update());
            setLives(ready);
            Live selected = ready.isEmpty() ? new Live() : ready.stream()
                    .filter(item -> item.getName().equals(linked.getHome())).findFirst().orElse(ready.get(0));
            applyHome(linked, selected, false);
            textPublication = null;
            catalogOrder = order;
            return new VodLiveHandoff(selected, currentLoad(linked));
        });
        if (active != null) maybeBootText(active.selected(), active.current());
        return true;
    }

    private Live parseDepot(Config config, JsonObject object, Read request) throws Throwable {
        List<Depot> items = Depot.arrayFrom(object.getAsJsonArray("urls").toString());
        List<Config> configs = new ArrayList<>();
        for (Depot item : items) {
            Config child = publishLoad(request.current(), () -> {
                if (newerCatalogPublished(request)) return null;
                Config existing = Config.getAll(LIVE).stream().filter(row -> row.getUrl().equals(item.getUrl())).findFirst().orElse(null);
                return (existing == null ? Config.create(LIVE).url(item.getUrl()) : existing).name(item.getName());
            });
            if (child == null) return null;
            configs.add(child);
        }
        if (configs.isEmpty()) throw new Exception("Depot urls is empty");
        Config next = configs.get(0);
        // Keep the old active selection until the selected child validates too.
        Live loadedText = read(next, request);
        publishLoad(request.current(), () -> {
            if (!newerCatalogPublished(request) && this.config != config) {
                // Only a successfully validated child can become the restart default.
                // Keep the Depot alternatives in history after validation, not before it.
                configs.forEach(Config::save);
                this.config.update();
                Config.delete(config.getUrl(), LIVE);
            }
            return null;
        });
        return loadedText;
    }

    private void parseConfig(Config config, JsonObject object, Read request) {
        // Prepare the complete ordinary DTO state before replacing any published rows.
        List<Header> nextHeaders = Header.arrayFrom(fetchArray(object, "headers"));
        List<Proxy> nextProxy = Proxy.arrayFrom(fetchArray(object, "proxy"));
        List<Rule> nextRules = Rule.arrayFrom(fetchArray(object, "rules"));
        List<String> nextHosts = Json.safeListString(object, "hosts");
        List<String> nextAds = Json.safeListString(object, "ads");
        String spider = Json.safeString(object, "spider");
        List<Live> prepared = Json.safeListElement(object, "lives").stream()
                .map(item -> Live.objectFrom(item, spider)).distinct().collect(Collectors.toCollection(ArrayList::new));
        Map<String, Live> saved = Live.findAll().stream().collect(Collectors.toMap(Live::getName, Function.identity()));
        prepared.forEach(item -> item.sync(saved.get(item.getName())));
        Live selected = prepared.isEmpty() ? new Live() : prepared.stream()
                .filter(item -> item.getName().equals(config.getHome())).findFirst().orElse(prepared.get(0));
        // Native/plugin preparation remains its upstream boundary, not an ordinary-source pass.
        BaseLoader.get().parseJar(spider, false);
        Live published = publishLoad(request.current(), () -> {
            if (newerCatalogPublished(request)) return null;
            acceptCatalogSelection(config);
            setHeaders(nextHeaders);
            setProxy(nextProxy);
            setRules(nextRules);
            setHosts(nextHosts);
            setAds(nextAds);
            setLives(prepared);
            applyHome(config, selected, false);
            textPublication = null;
            catalogOrder = request.order();
            return selected;
        });
        maybeBootText(published, request.current());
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
        if (channel == null) return;
        Group group = channel.getGroup();
        if (group == null || group.isHidden()) return;
        // An old visible controller can still refresh between worker
        // publication of B and the normal UI reset. Groups from distinct
        // feeds may compare equal by title. Only the actual published list
        // and still-current selection may update its own last station.
        try {
            publishLoad(() -> true, () -> {
                Live current = home;
                if (current != null && homeSelection != null && homeSelection.getAsBoolean()) {
                    for (Group owned : new ArrayList<>(current.getGroups())) {
                        if (owned != group) continue;
                        current.keep(channel).save();
                        break;
                    }
                }
                return null;
            });
        } catch (java.util.concurrent.CancellationException retired) {
            // A retired caller cannot write the bookmark. Normal playback
            // selection and error handling remain with its existing owner.
        }
    }

    public void applyKeepsToGroups(List<Group> items) {
        com.fongmi.android.tv.playback.live.TvLiveFavoriteKey.populate(items, Keep.getLive());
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
        if (!items.isEmpty() && items.get(0).isKeep()
                && items.get(0).getName().equals(splits[0]) && chosen == null) {
            int[] fallback = findRemovedFavorite(items, splits[1], splits[2]);
            if (fallback != null) return fallback;
        }
        if (chosen == null) return new int[]{1, 0};
        if (unnamed) items.get(chosen[0]).getChannel().get(chosen[1]).setIndex(savedLine);
        return chosen;
    }

    private int[] findRemovedFavorite(List<Group> items, String name, String line) {
        int[] match = null;
        int lineIndex = -1;
        for (int i = 1; i < items.size(); i++) {
            Group group = items.get(i);
            if (group.isKeep() || group.isHidden()) continue;
            List<Channel> rows = group.getChannel();
            for (int j = 0; j < rows.size(); j++) {
                Channel row = rows.get(j);
                if (!row.getName().equals(name)) continue;
                int index = row.findSavedLine(line);
                if (index < 0) continue;
                if (match != null) return null;
                match = new int[]{i, j};
                lineIndex = index;
            }
        }
        if (match != null) items.get(match[0]).getChannel().get(match[1]).setIndex(lineIndex);
        return match;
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
        publishLoad(() -> true, () -> {
            home = live;
            homeSelection = selectionOwner();
            home.setSelected(true);
            config.setHome(home.getName());
            if (save) config.save();
            getLives().forEach(item -> item.setSelected(home));
            return null;
        });
    }

    private static class Loader {
        static volatile LiveConfig INSTANCE = new LiveConfig();
    }
}
