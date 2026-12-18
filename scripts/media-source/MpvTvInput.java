package com.fingmi593.tv;

import android.net.Uri;

import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;
import java.util.regex.Pattern;

/**
 * Legacy direct-only MPV item; the App already selects this exact factory for
 * the item and rejects scoped playback before handing off. Never give libmpv
 * a URL, file path or authority to reopen through a different network client.
 */
final class MpvTvInput implements MpvPlaybackSlot.Input {
    private static final Pattern RANGE = Pattern.compile("bytes ([0-9]{1,19})-([0-9]{1,19})/([0-9]{1,19})",
            Pattern.CASE_INSENSITIVE);
    private final DataSource.Factory factory;
    private final AtomicReference<Lease> probing = new AtomicReference<>();

    MpvTvInput(DataSource.Factory factory) { this.factory = Objects.requireNonNull(factory); }

    @Override public MpvProgressiveInput bind(String uri, BooleanSupplier owner) {
        DataSpec request = new DataSpec.Builder().setUri(uri).build();
        return new MpvProgressiveInput(() -> new Lease(factory.createDataSource()), request, owner, true);
    }

    @Override public MpvProgressiveInput resume(String uri, MpvProgressiveInput initial, BooleanSupplier owner)
            throws IOException {
        var target = Uri.parse(uri);
        if (!"http".equalsIgnoreCase(target.getScheme()) && !"https".equalsIgnoreCase(target.getScheme())) return initial;
        var lease = new Lease(factory.createDataSource());
        if (!probing.compareAndSet(null, lease)) throw new IOException("Media probe already in use");
        long size = -1;
        try {
            if (owner.getAsBoolean() && lease.open(new DataSpec.Builder().setUri(target).setPosition(1)
                    .setLength(1).build()) == 1) {
                // An HTTP 200 response (or an 'Accept-Ranges' hint) cannot prove byte seeking.
                long disclosed = total(lease.getResponseHeaders(), 1, 1);
                if (owner.getAsBoolean() && disclosed > 1 && lease.read(new byte[1], 0, 1) == 1) size = disclosed;
            }
        } catch (IOException unavailable) {
            // Preserve the existing sequential mode if this source cannot prove a finite range.
        } finally {
            try {
                lease.close();
            } catch (IOException notClosedCleanly) {
                size = -1;
            } finally {
                probing.compareAndSet(lease, null);
            }
        }
        if (!owner.getAsBoolean()) throw new IOException("Media input retired");
        if (size < 0) return initial;
        long length = size;
        var request = new DataSpec.Builder().setUri(target).setLength(length).build();
        return new MpvProgressiveInput(() -> new Lease(factory.createDataSource(), length), request, owner, true);
    }

    @Override public void cancelProbe() {
        var active = probing.get();
        if (active != null) active.abort();
    }

    private static long total(Map<String, List<String>> headers, long first, long last) {
        String value = null;
        for (var field : headers.entrySet()) {
            if (!"Content-Range".equalsIgnoreCase(field.getKey())) continue;
            if (value != null || field.getValue() == null || field.getValue().size() != 1) return -1;
            value = field.getValue().get(0);
            if (value == null) return -1;
        }
        if (value == null || value.length() > 71) return -1;
        var range = RANGE.matcher(value);
        if (!range.matches()) return -1;
        try {
            long size = Long.parseLong(range.group(3));
            return Long.parseLong(range.group(1)) == first && Long.parseLong(range.group(2)) == last
                    && size > last ? size : -1;
        } catch (NumberFormatException outOfRange) {
            return -1;
        }
    }

    private static final class Lease implements MpvProgressiveInput.SourceLease {
        private final DataSource data;
        private final long pinnedLength;
        private final MpvReadWindow window = new MpvReadWindow();

        Lease(DataSource source) { this(source, -1); }
        Lease(DataSource source, long pinnedLength) {
            data = Objects.requireNonNull(source);
            this.pinnedLength = pinnedLength;
        }

        @Override public long open(DataSpec request) throws IOException {
            return window.run(() -> {
                long count = data.open(request);
                if (pinnedLength > 0 && request.position > 0 && (count != pinnedLength - request.position
                        || total(data.getResponseHeaders(), request.position, pinnedLength - 1) != pinnedLength))
                    throw new IOException("Media range changed");
                return count;
            });
        }

        @Override public int read(byte[] bytes, int offset, int length) throws IOException {
            return (int) window.run(() -> data.read(bytes, offset, length));
        }

        @Override public void abort() { window.abort(); }
        @Override public void close() throws IOException { data.close(); }
        @Override public Uri getUri() { return data.getUri(); }
        @Override public Map<String, List<String>> getResponseHeaders() { return data.getResponseHeaders(); }
        @Override public void addTransferListener(TransferListener listener) { data.addTransferListener(listener); }
    }
}
