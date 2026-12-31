package androidx.media3.ui.danmaku;

import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.widget.FrameLayout;
import androidx.media3.common.C;
import androidx.media3.common.Player;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.DefaultDataSource;
import androidx.media3.ui.PlayerView;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** One controller per TV activity. A new source retires both the request and its display ticket. */
public final class DanmakuPlayerViewController implements AutoCloseable {
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final ArrayList<Danmaku> posted = new ArrayList<>();
    private volatile long ticket;
    private boolean closed;
    private List<Danmaku> displayItems;
    private boolean enabled = true;
    private PlayerView host;
    private DanmakuOverlay view;
    private DanmakuConfig config = DanmakuConfig.DEFAULT;
    private DataSource.Factory sourceFactory;
    private Uri uri;
    private Future<?> request;
    private List<Danmaku> items = List.of();
    private final List<androidx.media3.ui.danmaku.fetcher.Fetcher> fetchers;
    private okhttp3.OkHttpClient httpClient;
    private SegmentedDanmakuLoader segmented;

    public DanmakuPlayerViewController() { this(List.of()); }
    public DanmakuPlayerViewController(List<androidx.media3.ui.danmaku.fetcher.Fetcher> fetchers) {
        this.fetchers = List.copyOf(fetchers);
    }

    /** A source must be retired before its playback-owned HTTP route changes. */
    public void setHttpClient(okhttp3.OkHttpClient value) {
        if (!closed && uri == null) httpClient = value;
    }


    public void bind(PlayerView owner) {
        if (closed || host == owner) return;
        detach();
        host = owner;
        if (host == null) return;
        view = new DanmakuOverlay(owner);
        FrameLayout layer = owner.getOverlayFrameLayout();
        if (layer == null) layer = owner;
        layer.addView(view, new FrameLayout.LayoutParams(-1, -1));
        view.setConfig(config);
        view.setVisible(enabled);
        sync();
        load();
    }

    private void detach() {
        cancel();
        posted.clear();
        displayItems = null;
        if (view != null && view.getParent() instanceof FrameLayout parent) parent.removeView(view);
        view = null;
        host = null;
    }

    public void setConfig(DanmakuConfig value) {
        config = Objects.requireNonNull(value);
        if (view != null) view.setConfig(value);
    }

    public void setEnabled(boolean value) {
        if (value == enabled) return;
        enabled = value;
        if (!enabled) {
            cancel();
            posted.clear();
            sync();
        } else if (items.isEmpty()) load();
        if (view != null) view.setVisible(value);
    }

    public List<Danmaku> getItems() {
        if (posted.isEmpty()) return items;
        if (displayItems != null) return displayItems;
        List<Danmaku> all = new ArrayList<>(items);
        all.addAll(posted);
        all.sort(Comparator.comparingLong(it -> it.timeMs));
        return displayItems = List.copyOf(all);
    }

    public void setSourceFactory(DataSource.Factory factory) {
        if (closed) return;
        // PlaybackActivity unbinds the URI before handing off to a new playback owner.
        if (uri == null) sourceFactory = Objects.requireNonNull(factory);
    }

    public void setDataSource(Uri next) {
        if (closed || (next != null && next.equals(uri) && (request != null || segmented != null || !items.isEmpty()))) return;
        cancel();
        uri = next;
        items = List.of();
        posted.clear();
        sync();
        load();
    }

    private void cancel() {
        ticket++;
        if (segmented != null) segmented.close();
        segmented = null;
        if (request != null) request.cancel(true);
        request = null;
    }

    private void load() {
        if (closed || !enabled || host == null || uri == null || request != null || segmented != null || sourceFactory == null) return;
        long id = ++ticket;
        Uri source = uri;
        for (var fetcher : fetchers) {
            if (!fetcher.accepts(source)) continue;
            // A provider page must not fall through to a direct default client.
            if (httpClient == null) {
                Log.w("Danmaku", "Provider requires the current playback HTTP owner");
                return;
            }
            Player player = host.getPlayer();
            long durationMs = player == null ? C.TIME_UNSET : player.getDuration();
            segmented = new SegmentedDanmakuLoader(main, executor, httpClient,
                    () -> host == null || host.getPlayer() == null ? 0
                            : DanmakuLanes.clock(host.getPlayer().getContentPosition(), config.timeOffsetMs),
                    result -> { if (id == ticket && !closed) { items = result; sync(); } },
                    error -> { if (id == ticket && !closed)
                        Log.w("Danmaku", "Unable to read comment segment: " + error.getClass().getSimpleName()); });
            segmented.start(fetcher, source, durationMs);
            return;
        }
        String scheme = source.getScheme();
        if (scheme == null) return;
        DataSource.Factory owner = switch (scheme.toLowerCase(java.util.Locale.ROOT)) {
            case "http", "https" -> sourceFactory;
            case "file", "content" -> new DefaultDataSource.Factory(host.getContext(), sourceFactory);
            default -> null;
        };
        if (owner == null) return;
        request = executor.submit(() -> {
            try {
                List<Danmaku> result = read(owner.createDataSource(), source);
                main.post(() -> {
                    if (id != ticket || closed) return;
                    request = null;
                    items = result;
                    sync();
                });
            } catch (IOException | RuntimeException e) {
                main.post(() -> {
                    if (id != ticket || closed) return;
                    request = null;
                    Log.w("Danmaku", "Unable to read comments: " + e.getClass().getSimpleName());
                });
            }
        });
    }

    private static List<Danmaku> read(DataSource source, Uri uri) throws IOException {
        final int limit = 8 * 1024 * 1024;
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        byte[] chunk = new byte[16384];
        try {
            if (Thread.currentThread().isInterrupted()) throw new IOException("Source retired");
            long size = source.open(new DataSpec(uri));
            if (size > limit) throw new IOException("Comment input too large");
            while (!Thread.currentThread().isInterrupted()) {
                int n = source.read(chunk, 0, chunk.length);
                if (n == C.RESULT_END_OF_INPUT) break;
                if (n <= 0 || n > limit - buffer.size()) throw new IOException("Incomplete comment source");
                buffer.write(chunk, 0, n);
            }
            if (Thread.currentThread().isInterrupted() || (size != C.LENGTH_UNSET && size != buffer.size()))
                throw new IOException("Cancelled or incomplete comment response");
        } finally { source.close(); }
        String body = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(buffer.toByteArray())).toString();
        if (body.startsWith("\ufeff")) body = body.substring(1);
        body = body.trim();
        List<Danmaku> raw = body.startsWith("<") ? DanmakuXml.parse(body) : json(body);
        List<Danmaku> result = new ArrayList<>(raw.size());
        for (Danmaku item : raw) {
            if (Thread.currentThread().isInterrupted()) throw new IOException("Source retired");
            // Positioned XML comments use a JSON array; never display a program as a caption.
            if (item.type == Danmaku.TYPE_POSITIONED && item.text.startsWith("[")) {
                try {
                    JSONArray data = new JSONArray(item.text);
                    result.add(item.positioned(data.getString(4), data.getDouble(0), data.getDouble(1)));
                } catch (JSONException | IllegalArgumentException ignored) {
                    // A malformed, optional positioned row cannot discard other comments.
                }
            } else result.add(item);
        }
        return List.copyOf(result);
    }

    private static List<Danmaku> json(String input) throws IOException {
        try {
            JSONArray rows;
            if (input.startsWith("[")) rows = new JSONArray(input);
            else {
                JSONObject root = new JSONObject(input);
                rows = root.optJSONArray("comments");
                if (rows == null) rows = root.getJSONArray("danmaku");
            }
            if (rows.length() > 100000) throw new IOException("Too many comments");
            var result = new ArrayList<Danmaku>();
            for (int i = 0; i < rows.length(); i++) {
                if (Thread.currentThread().isInterrupted()) throw new IOException("Source retired");
                JSONObject row = rows.optJSONObject(i);
                if (row == null) continue;
                try {
                    String[] p = row.getString("p").split(",", 4);
                    if (p.length < 3) continue;
                    double time = Double.parseDouble(p[0]);
                    int rgb = Integer.parseInt(p[2]);
                    if (time < 0 || !Double.isFinite(time) || rgb < 0 || rgb > 0xffffff) continue;
                    result.add(new Danmaku(row.getString("m"), Math.round(time * 1000),
                            Integer.parseInt(p[1]), rgb, 0, null));
                } catch (JSONException | IllegalArgumentException ignored) {
                    // A malformed individual row does not discard other timestamps.
                }
            }
            result.sort(Comparator.comparingLong(it -> it.timeMs));
            return List.copyOf(result);
        } catch (JSONException invalid) { throw new IOException("Unknown comment document", invalid); }
    }

    public void post(Danmaku row) {
        long id = ticket;
        main.post(() -> {
            if (id != ticket || closed || !enabled || host == null) return;
            Player player = host.getPlayer();
            if (player == null || !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) return;
            long now = player.getContentPosition();
            if (now < 0 || now > Long.MAX_VALUE / 1000) return;
            if (posted.size() == 500) posted.remove(0);
            posted.add(row.at(now));
            sync();
        });
    }

    public void sendNow(String text) {
        if (text == null || text.isBlank() || text.length() > 4096) return;
        post(new Danmaku(text, 0, Danmaku.TYPE_SCROLL, 0xffffff, 0, null));
    }

    private void sync() {
        displayItems = null;
        if (view != null) view.replace(items, posted);
    }

    @Override public void close() {
        if (closed) return;
        closed = true;
        detach();
        executor.shutdownNow();
        uri = null;
        sourceFactory = null;
        httpClient = null;
        items = List.of();
    }
}
