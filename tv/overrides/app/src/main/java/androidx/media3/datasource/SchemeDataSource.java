package androidx.media3.datasource;

import android.net.Uri;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;

/** Select the per-request source only by exact URI scheme; preserve its transport and ownership. */
public final class SchemeDataSource implements DataSource {
    private final String scheme;
    private final Factory custom, upstream;
    private final List<TransferListener> listeners = new ArrayList<>();
    private DataSource active;
    private SchemeDataSource(String scheme, Factory custom, Factory upstream) {
        if (!scheme.matches("[A-Za-z][A-Za-z0-9+.-]*")) throw new IllegalArgumentException("Invalid scheme");
        this.scheme = scheme.toLowerCase(Locale.ROOT);
        this.custom = Objects.requireNonNull(custom);
        this.upstream = Objects.requireNonNull(upstream);
    }
    public static Factory factory(String scheme, Factory custom, Factory upstream) {
        Objects.requireNonNull(scheme);
        return () -> new SchemeDataSource(scheme, custom, upstream);
    }
    @Override public void addTransferListener(TransferListener listener) {
        Objects.requireNonNull(listener);
        if (listeners.contains(listener)) return;
        listeners.add(listener);
        if (active != null) active.addTransferListener(listener);
    }
    @Override public long open(DataSpec spec) throws IOException {
        if (active != null) throw new IOException("Source already open");
        String incoming = spec.uri.getScheme();
        active = Objects.requireNonNull((incoming != null && scheme.equalsIgnoreCase(incoming) ? custom : upstream).createDataSource());
        for (TransferListener listener : listeners) active.addTransferListener(listener);
        return active.open(spec);
    }
    @Override public int read(byte[] buffer, int offset, int length) throws IOException {
        if (active == null) throw new IOException("Source closed");
        return active.read(buffer, offset, length);
    }
    @Override public Uri getUri() { return active == null ? null : active.getUri(); }
    @Override public Map<String,List<String>> getResponseHeaders() { return active == null ? Map.of() : active.getResponseHeaders(); }
    @Override public void close() throws IOException {
        DataSource previous = active; active = null;
        if (previous != null) previous.close();
    }
}
