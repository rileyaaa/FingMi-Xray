package com.fongmi.android.tv.player.exo;

import android.net.Uri;
import android.security.NetworkSecurityPolicy;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.datasource.BaseDataSource;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;

import com.fongmi.android.tv.player.media.MediaItemFactory;

import java.io.IOException;
import java.net.URI;
import java.net.URISyntaxException;
import java.util.Map;
import java.util.function.Supplier;

import io.antmedia.rtmp_client.RtmpClient;

/** TV-only direct RTMP input. It is never registered as a global Media3 protocol handler. */
final class TvPlainRtmpSource extends BaseDataSource {
    private final Uri expected;
    private final Supplier<Input> supplier;
    private Input input;
    private Uri uri;

    interface Input {
        void open(String location) throws IOException;
        int read(byte[] target, int offset, int length) throws IOException;
        void close();
    }

    private static final class ClientInput implements Input {
        private final RtmpClient client = new RtmpClient();
        @Override public void open(String location) throws IOException { client.open(location, false); }
        @Override public int read(byte[] target, int offset, int length) throws IOException {
            return client.read(target, offset, length);
        }
        @Override public void close() { client.close(); }
    }

    TvPlainRtmpSource(Uri expected, Supplier<Input> supplier) {
        super(true);
        this.expected = expected;
        this.supplier = supplier;
    }

    static DataSource.Factory forItem(MediaItem item) {
        var local = item.localConfiguration;
        // A route/auth tag, DRM, or options beyond the ordinary default UA
        // must go to the existing owner-aware source. Never silently go direct.
        if (local == null || local.tag != null || local.drmConfiguration != null
                || !local.subtitleConfigurations.isEmpty() || !plain(local.uri)
                || !harmless(ExoUtil.extractHeaders(item), "User-Agent", MediaItemFactory.getDefaultUserAgent())) {
            return null;
        }
        Uri uri = local.uri;
        return () -> new TvPlainRtmpSource(uri, ClientInput::new);
    }

    private static boolean harmless(Map<String, String> headers, String key, String value) {
        if (headers.isEmpty()) return true;
        if (headers.size() != 1) return false;
        var header = headers.entrySet().iterator().next();
        return key.equalsIgnoreCase(header.getKey()) && value.equals(header.getValue());
    }

    static boolean plain(Uri candidate) {
        if (candidate == null || !"rtmp".equals(candidate.getScheme())) return false;
        try {
            URI uri = new URI(candidate.toString());
            var path = uri.getRawPath();
            int port = uri.getPort();
            return "rtmp".equals(uri.getScheme()) && uri.getHost() != null && !uri.getHost().isEmpty()
                    && (port == -1 || port > 0 && port <= 65535)
                    && uri.getRawUserInfo() == null && uri.getRawQuery() == null && uri.getRawFragment() == null
                    && path != null && path.startsWith("/") && path.length() > 1
                    && !path.contains("%00")
                    && NetworkSecurityPolicy.getInstance().isCleartextTrafficPermitted(uri.getHost());
        } catch (URISyntaxException invalid) {
            return false;
        }
    }

    @Override
    public long open(DataSpec spec) throws IOException {
        if (input != null || !expected.equals(spec.uri) || !plain(spec.uri) || spec.position != 0
                || spec.length != C.LENGTH_UNSET || spec.httpMethod != DataSpec.HTTP_METHOD_GET
                || spec.httpBody != null || !harmless(spec.httpRequestHeaders, "Icy-MetaData", "1")) {
            throw new IOException("Unrecognized direct RTMP request");
        }
        transferInitializing(spec);
        Input next = supplier.get();
        try {
            next.open(spec.uri.toString());
        } catch (IOException | RuntimeException error) {
            try {
                next.close();
            } catch (RuntimeException cleanup) {
                error.addSuppressed(cleanup);
            }
            throw error;
        }
        input = next;
        uri = spec.uri;
        transferStarted(spec);
        return C.LENGTH_UNSET;
    }

    @Override
    public int read(byte[] target, int offset, int length) throws IOException {
        if (length == 0) return 0;
        if (input == null) throw new IOException("Direct RTMP input is closed");
        int count = input.read(target, offset, length);
        if (count == C.RESULT_END_OF_INPUT) return count;
        if (count <= 0 || count > length) throw new IOException("Direct RTMP read failed");
        bytesTransferred(count);
        return count;
    }

    @Override public Uri getUri() { return uri; }

    @Override
    public void close() {
        Input current = input;
        input = null;
        uri = null;
        if (current == null) return;
        try {
            current.close();
        } finally {
            transferEnded();
        }
    }
}
