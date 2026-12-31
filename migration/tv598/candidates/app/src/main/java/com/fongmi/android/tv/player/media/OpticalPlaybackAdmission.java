// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player.media;

import android.net.Uri;
import android.os.Bundle;

import androidx.media3.common.MediaItem;
import androidx.media3.datasource.BaseDataSource;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;

import com.github.catvod.utils.Auth;

import java.io.IOException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;

import okhttp3.Call;

/**
 * Separates the legacy direct optical controller from App-owned protected media.
 * A verified byte reader is not approval to activate a protected optical player.
 */
public final class OpticalPlaybackAdmission {
    public static final String BLOCKED_MESSAGE = "目前不支援透過 Xray 播放此光碟，未改用直連。";

    public enum Decision { LEGACY_DIRECT, OWNED_MEDIA, REJECT }

    private OpticalPlaybackAdmission() {}

    public static Decision decide(MediaItem item, Call.Factory required, Auth.Context auth, boolean nativeIso) {
        if (item == null || item.localConfiguration == null) return Decision.REJECT;
        Object tag = item.localConfiguration.tag;
        if (required == null) return tag instanceof PlaybackNetworkScope ? Decision.REJECT : Decision.LEGACY_DIRECT;
        if (!(tag instanceof PlaybackNetworkScope owner) || owner.calls() != required || owner.auth() != auth ||
                optical(item, nativeIso)) return Decision.REJECT;
        return Decision.OWNED_MEDIA;
    }

    /** The legacy disc controller is never allowed to open its own source for owned media. */
    public static DataSource.Factory legacyInput(Decision decision, Supplier<DataSource.Factory> direct) {
        if (decision == Decision.LEGACY_DIRECT) return Objects.requireNonNull(direct.get());
        return ClosedLegacySource::new;
    }

    /** Early conservative hints supplement the installed engine classifier; no URI resolution or request. */
    public static boolean optical(MediaItem item, boolean nativeIso) {
        if (nativeIso) return true;
        if (item == null || item.localConfiguration == null) return false;
        String mime = item.localConfiguration.mimeType;
        if (mime != null) {
            int delimiter = mime.indexOf(';');
            String type = (delimiter < 0 ? mime : mime.substring(0, delimiter)).trim().toLowerCase(Locale.ROOT);
            if (type.equals("application/x-iso9660-image") || type.equals("application/x-cd-image") ||
                    type.equals("application/x-iso-image")) return true;
        }
        return opticalUri(item.localConfiguration.uri) || opticalUri(item.requestMetadata.mediaUri);
    }

    private static boolean opticalUri(Uri uri) {
        if (uri == null || uri.isOpaque()) return false;
        String path = uri.getPath();
        return path != null && path.toLowerCase(Locale.ROOT).endsWith(".iso");
    }

    /**
     * Capture a single original known extent. A decorated edition URI is not allowed to become
     * an HTTP image locator. This validates a dormant source, never authorizes a runtime.
     */
    public static OwnedImage bindImage(MediaItem item, Call.Factory installed, Auth.Context auth,
                                       DataSpec request, BooleanSupplier sourceCurrent, boolean nativeIso) throws IOException {
        if (item == null || item.localConfiguration == null || !(item.localConfiguration.tag instanceof PlaybackNetworkScope tag) ||
                installed == null || tag.calls() != installed || tag.auth() != auth ||
                sourceCurrent == null || !sourceCurrent.getAsBoolean() || !optical(item, nativeIso) ||
                item.localConfiguration.drmConfiguration != null || request == null ||
                item.requestMetadata.mediaUri == null || !item.requestMetadata.mediaUri.equals(request.uri) ||
                !item.localConfiguration.uri.equals(request.uri) || request.uri.getFragment() != null ||
                request.httpMethod != DataSpec.HTTP_METHOD_GET || request.httpBody != null ||
                request.position != 0 || request.uriPositionOffset != 0 || request.length < 257L * 2048 ||
                request.length % 2048 != 0 || request.length / 2048 > Integer.MAX_VALUE ||
                request.flags != 0 || request.key != null || request.customData != null) throw denied();
        String scheme = request.uri.getScheme();
        if (!"https".equalsIgnoreCase(scheme) && !"http".equalsIgnoreCase(scheme)) throw denied();
        Map<String, String> headers = snapshotHeaders(item.requestMetadata.extras);
        if (!headers.equals(request.httpRequestHeaders) || !sourceCurrent.getAsBoolean()) throw denied();
        return new OwnedImage(tag, request.buildUpon().setHttpRequestHeaders(headers).build(), sourceCurrent);
    }

    @SuppressWarnings("deprecation")
    private static Map<String, String> snapshotHeaders(Bundle extras) throws IOException {
        Map<String, String> entries = new HashMap<>();
        var insensitive = new HashSet<String>();
        if (extras == null) return entries;
        for (String name : extras.keySet()) {
            Object value = extras.get(name);
            if (name == null || !(value instanceof String text) || !insensitive.add(name.toLowerCase(Locale.ROOT))) {
                throw denied();
            }
            entries.put(name, text);
        }
        return entries;
    }

    public static final class OwnedImage {
        private final PlaybackNetworkScope owner;
        private final DataSpec original;
        private final BooleanSupplier live;
        private final AtomicBoolean transferred = new AtomicBoolean();

        private OwnedImage(PlaybackNetworkScope owner, DataSpec original, BooleanSupplier live) {
            this.owner = owner;
            this.original = original;
            this.live = live;
        }

        public PlaybackNetworkScope owner() { return owner; }
        public DataSpec request() { return original; }
        public boolean current() { return live.getAsBoolean(); }
        public boolean transferTo(Call.Factory installed) {
            return owner.calls() == installed && current() && transferred.compareAndSet(false, true) && current();
        }
    }

    private static final class ClosedLegacySource extends BaseDataSource {
        ClosedLegacySource() { super(false); }
        @Override public long open(DataSpec ignored) throws IOException { throw denied(); }
        @Override public int read(byte[] ignored, int offset, int length) throws IOException { throw denied(); }
        @Override public Uri getUri() { return null; }
        @Override public void close() {}
    }

    private static IOException denied() {
        return new IOException("Protected optical source unavailable");
    }
}
