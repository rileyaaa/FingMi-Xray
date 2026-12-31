// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.datasource;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.MediaEdition;
import androidx.media3.datasource.cache.Cache;
import androidx.media3.datasource.cache.CacheDataSource;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/**
 * The App's read-only cache always owns lookup and upstream identity. Never write
 * projected MPEG bytes under an image cache key, or pass the edition fragment
 * to a network client. A scoped player cannot enter the legacy disc path.
 */
public final class ProgressiveIsoCache implements DataSource.Factory {
    private final CacheDataSource.Factory readThrough;
    private final Cache cache;

    private ProgressiveIsoCache(CacheDataSource.Factory readThrough, Cache cache) {
        if (cache == null || readThrough.getCache() != cache) throw new IllegalArgumentException("Cross-cache input");
        this.readThrough = readThrough;
        this.cache = cache;
    }

    public static DataSource.Factory withDiskCache(CacheDataSource.Factory source, Cache disk) {
        return new ProgressiveIsoCache(source, disk);
    }

    public static DataSource.Factory withReadOnlyCache(DataSource.Factory upstream,Cache cache,
            androidx.media3.datasource.cache.CacheKeyFactory keyFactory) {
        return withDiskCache(new CacheDataSource.Factory().setCache(cache)
                .setUpstreamDataSourceFactory(upstream).setCacheKeyFactory(keyFactory)
                .setCacheWriteDataSinkFactory(null)
                .setFlags(CacheDataSource.FLAG_IGNORE_CACHE_ON_ERROR),cache);
    }

    @Override public DataSource createDataSource() { return readThrough.createDataSource(); }

    public static DataSource.Factory titles(DataSource.Factory input, Uri view, Uri original, int edition,
                                             BooleanSupplier current, Consumer<List<MediaEdition>> ready) {
        return () -> new TitleSource(input, view, original, edition, current, ready);
    }

    private static final class TitleSource implements DataSource {
        private final DataSource.Factory input;
        private final Uri view, original;
        private final int index;
        private final BooleanSupplier current;
        private final Consumer<List<MediaEdition>> ready;
        private final ArrayList<TransferListener> listeners = new ArrayList<>();
        private DiscVolume disc;
        private DataSpec raw;
        private DataSource source;
        private long position, limit, cursor, remaining, originalLength;
        private boolean delegated;

        TitleSource(DataSource.Factory input, Uri view, Uri original, int index,
                    BooleanSupplier current, Consumer<List<MediaEdition>> ready) {
            this.input = input;
            this.view = view;
            this.original = original;
            this.index = index;
            this.current = current;
            this.ready = ready;
        }

        @Override public void addTransferListener(TransferListener listener) {
            if (listeners.contains(listener)) return;
            listeners.add(listener);
            if (source != null) source.addTransferListener(listener);
        }

        private void requireOwner() throws IOException {
            if (!current.getAsBoolean() || Thread.currentThread().isInterrupted()) throw new IOException("Retired disc input");
        }

        @Override public long open(DataSpec request) throws IOException {
            requireOwner();
            if (source != null || disc != null) throw new IOException("Disc source already open");
            boolean opened = false;
            try {
                delegated = !view.equals(request.uri);
                if (delegated) {
                    // DefaultMediaSourceFactory can open the App's external subtitle sidecars.
                    source = create();
                    long length = source.open(request);
                    opened = true;
                    return length;
                }
                if (request.httpMethod != DataSpec.HTTP_METHOD_GET || request.httpBody != null ||
                        request.uriPositionOffset != 0) throw new IOException("Unsupported disc request");
                raw = request.buildUpon().setUri(original).setPosition(0).setLength(C.LENGTH_UNSET)
                        .setFlags(0).setKey(null).build();
                System.loadLibrary("fingmi593-disc");
                source = create();
                originalLength = source.open(raw);
                closeSource();
                disc = DiscVolume.open(this::blocks, originalLength, index);
                if (request.position > disc.size()) throw new IOException("Title position unavailable");
                position = request.position;
                remaining = disc.size() - position;
                if (request.length != C.LENGTH_UNSET) remaining = Math.min(remaining, request.length);
                requireOwner();
                ready.accept(disc.editions());
                opened = true;
                return remaining;
            } catch (LinkageError unavailable) {
                throw new IOException("UDF runtime unavailable", unavailable);
            } finally {
                if (!opened) close();
            }
        }

        private DataSource create() {
            DataSource next = input.createDataSource();
            for (TransferListener listener : listeners) next.addTransferListener(listener);
            return next;
        }

        private void blocks(long offset, byte[] target, int length) throws IOException {
            requireOwner();
            if (source == null || offset != cursor || limit - cursor < length) {
                closeSource();
                long window = Math.min(1024L * 1024, originalLength - offset);
                if (window < length) throw new IOException("Unexpected disc extent");
                if (input instanceof ProgressiveIsoCache owner) {
                    String key = owner.readThrough.getCacheKeyFactory().buildCacheKey(raw);
                    long hit = owner.cache.getCachedLength(key, offset, window);
                    if (hit >= length) window = hit;
                }
                source = create();
                if (source.open(raw.buildUpon().setPosition(offset).setLength(window).build()) != window)
                    throw new IOException("Truncated disc range");
                limit = offset + window;
                cursor = offset;
            }
            int count = 0;
            while (count < length) {
                requireOwner();
                int n = source.read(target, count, length - count);
                if (n <= 0 || n > length - count) throw new IOException("Unreadable disc sector");
                cursor += n;
                count += n;
            }
            requireOwner();
        }

        @Override public int read(byte[] output, int offset, int length) throws IOException {
            requireOwner();
            if (delegated) return source.read(output, offset, length);
            if (length == 0) return 0;
            if (disc == null) throw new IOException("Disc not open");
            if (remaining == 0) return C.RESULT_END_OF_INPUT;
            int n = disc.read(position, output, offset, (int) Math.min(remaining, length));
            if (n <= 0) throw new IOException("Truncated title");
            requireOwner();
            position += n;
            remaining -= n;
            return n;
        }

        @Override public Uri getUri() {
            return delegated ? source == null ? null : source.getUri() : disc == null ? null : view;
        }

        private void closeSource() throws IOException {
            DataSource previous = source;
            source = null;
            if (previous != null) previous.close();
        }

        @Override public void close() throws IOException {
            try {
                if (disc != null) disc.close();
            } finally {
                disc = null;
                delegated = false;
                raw = null;
                closeSource();
            }
        }
    }
}
