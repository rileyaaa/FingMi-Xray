package com.fingmi593.tv;

import android.net.Uri;

import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.function.BooleanSupplier;

/**
 * Legacy direct-only MPV item; the App already selects this exact factory for
 * the item and rejects scoped playback before handing off. Never give libmpv
 * a URL, file path or authority to reopen through a different network client.
 */
final class MpvTvInput implements MpvPlaybackSlot.Input {
    private final DataSource.Factory factory;

    MpvTvInput(DataSource.Factory factory) { this.factory = Objects.requireNonNull(factory); }

    @Override public MpvProgressiveInput bind(String uri, BooleanSupplier owner) {
        DataSpec request = new DataSpec.Builder().setUri(uri).build();
        return new MpvProgressiveInput(() -> new Lease(factory.createDataSource()), request, owner, true);
    }

    private static final class Lease implements MpvProgressiveInput.SourceLease {
        private final DataSource data;
        private final MpvReadWindow window = new MpvReadWindow();

        Lease(DataSource source) { data = Objects.requireNonNull(source); }

        @Override public long open(DataSpec request) throws IOException {
            return window.run(() -> data.open(request));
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
