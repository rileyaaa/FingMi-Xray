package com.fingmi593.tv;

import android.net.Uri;

import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;
import androidx.media3.datasource.okhttp.OkHttpDataSource;

import com.fingmi593.policy.RemoteMediaAddress;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BiFunction;
import java.util.function.BooleanSupplier;

import okhttp3.Call;
import okhttp3.HttpUrl;
import okhttp3.Request;

/** Protected progressive HTTP only. The existing App-owned client is the sole transport. */
final class MpvOwnerHttpInput {
    private MpvOwnerHttpInput() {}

    static MpvProgressiveInput prepare(PlaybackNetworkScope owner, Call.Factory installed, DataSpec request,
                                       BooleanSupplier current, boolean seekable,
                                       BiFunction<Call.Factory, Auth.Context, Call.Factory> attachAuth) throws IOException {
        Objects.requireNonNull(current);
        // No permission from the URI, a global client, or merely equal Call.Factory objects.
        if (owner == null || installed == null || owner.calls() != installed || !current.getAsBoolean()) {
            throw unavailable();
        }
        if (request == null || !safeUrl(HttpUrl.parse(request.uri.toString()))) throw unavailable();
        for (String name : request.httpRequestHeaders.keySet()) {
            switch (name.toLowerCase(Locale.ROOT)) {
                case "host", "proxy-authorization", "proxy-connection", "connection",
                     "content-length", "transfer-encoding", "upgrade", "range":
                    // The installed owner performs proxy auth; headers cannot override the route.
                    throw unavailable();
                default: break;
            }
        }
        try {
            Call.Factory authenticated = Objects.requireNonNull(attachAuth.apply(installed, owner.auth()));
            return new MpvProgressiveInput(() -> new Lease(authenticated, current), request, current, seekable);
        } catch (RuntimeException rejected) {
            throw unavailable();
        }
    }

    static MpvOwnedBridge.Edl prepareEdl(PlaybackNetworkScope owner, Call.Factory installed, DataSpec[] source,
                                        long[] durationMs, BooleanSupplier current, boolean seekable,
                                        BiFunction<Call.Factory, Auth.Context, Call.Factory> attachAuth) throws IOException {
        if (source == null || durationMs == null || source.length != durationMs.length ||
                source.length < 2 || source.length > MpvOwnedBridge.Edl.MAX_PARTS) throw unavailable();
        // No eager DataSource opens. Each clip receives the same master lifetime
        // and individually owns only its own requests and byte ranges.
        var inputs = new MpvProgressiveInput[source.length];
        for (int i = 0; i < source.length; i++)
            inputs[i] = prepare(owner, installed, source[i], current, seekable, attachAuth);
        try {
            if (!current.getAsBoolean()) throw unavailable();
            return new MpvOwnedBridge.Edl(inputs, durationMs, current);
        } catch (IllegalArgumentException invalid) {
            throw unavailable();
        }
    }

    private static boolean safeUrl(HttpUrl url) {
        return url != null && url.encodedUsername().isEmpty() && url.encodedPassword().isEmpty()
                && url.fragment() == null && RemoteMediaAddress.isPublicTarget(url.host());
    }

    private static final class Lease implements MpvProgressiveInput.SourceLease {
        private final BooleanSupplier current;
        private final Call.Factory authenticated;
        private final OkHttpDataSource input;
        private final AtomicBoolean stopped = new AtomicBoolean();
        private final AtomicReference<Call> call = new AtomicReference<>();

        Lease(Call.Factory authenticated, BooleanSupplier current) {
            this.authenticated = authenticated;
            this.current = current;
            // Use Media3's real Range, transfer and response rules; no cache or default client.
            input = new OkHttpDataSource.Factory(this::newOwnedCall).createDataSource();
        }

        private boolean isCurrent() {
            return !stopped.get() && current.getAsBoolean();
        }

        private Call newOwnedCall(Request request) {
            if (!isCurrent() || !safeUrl(request.url())) throw new IllegalStateException("Media input retired");
            Call candidate = Objects.requireNonNull(authenticated.newCall(request));
            // Media3 calls newCall before enqueueing. Handshake read and body read share this call.
            if (!call.compareAndSet(null, candidate)) {
                candidate.cancel();
                throw new IllegalStateException("Media input unavailable");
            }
            if (!isCurrent()) {
                candidate.cancel(); // also covers retirement while the factory was returning
                throw new IllegalStateException("Media input retired");
            }
            return candidate;
        }

        @Override public long open(DataSpec request) throws IOException {
            checkCurrent();
            long length = input.open(request);
            checkCurrent();
            return length;
        }

        @Override public int read(byte[] target, int offset, int length) throws IOException {
            checkCurrent();
            int count = input.read(target, offset, length);
            checkCurrent();
            return count;
        }

        private void checkCurrent() throws IOException {
            if (!isCurrent()) throw new InterruptedIOException("Media input retired");
        }

        @Override public void abort() {
            if (!stopped.compareAndSet(false, true)) return;
            Call owned = call.get();
            if (owned != null) owned.cancel();
        }

        @Override public void close() {
            try {
                input.close();
            } finally {
                // Source operations, including close, belong to the one demux owner.
                stopped.set(true);
                call.set(null);
            }
        }

        @Override public Uri getUri() { return input.getUri(); }
        @Override public Map<String,List<String>> getResponseHeaders() { return input.getResponseHeaders(); }
        @Override public void addTransferListener(TransferListener listener) { input.addTransferListener(listener); }
    }

    private static IOException unavailable() { return new IOException("Media input unavailable"); }
}
