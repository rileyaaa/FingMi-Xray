/*
 * SPDX-License-Identifier: GPL-3.0-only
 * FingMi-Xray compatibility implementation; not an upstream binary or source claim.
 */
package androidx.media3.datasource;

import android.net.Uri;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.cache.Cache;
import androidx.media3.datasource.cache.CacheDataSource;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.UUID;

/**
 * Writes bounded remote ISO sector reads to the host's existing LRU cache.
 * Ordinary playback and length probes retain the original read-only factory.
 * Each wrapper has its own namespace: URLs alone cannot establish auth identity.
 */
@UnstableApi
public final class ProgressiveIsoCache implements DataSource.Factory {
    private final CacheDataSource.Factory base;
    private final String namespace = "fingmi-iso-range-v1:" + UUID.randomUUID() + ":";

    private ProgressiveIsoCache(CacheDataSource.Factory base) {
        this.base = base;
    }

    public static DataSource.Factory withDiskCache(CacheDataSource.Factory base, Cache cache) {
        if (base == null || cache == null || base.getCache() != cache) {
            throw new IllegalArgumentException("ISO cache must be the host factory cache");
        }
        return new ProgressiveIsoCache(base);
    }

    @Override
    public DataSource createDataSource() {
        return base.createDataSource();
    }

    static DataSource createSectorDataSource(DataSource.Factory factory, Uri uri) {
        String scheme = uri.getScheme();
        if (!(factory instanceof ProgressiveIsoCache)
                || !("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))) {
            return factory.createDataSource();
        }
        ProgressiveIsoCache owner = (ProgressiveIsoCache) factory;
        return owner.base.createDataSourceForIsoRanges(
                spec -> owner.namespace + digest(spec.uri.toString()));
    }

    private static String digest(String value) {
        try {
            byte[] bytes = MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8));
            StringBuilder result = new StringBuilder(64);
            for (byte b : bytes) {
                result.append(Character.forDigit((b >>> 4) & 15, 16));
                result.append(Character.forDigit(b & 15, 16));
            }
            return result.toString();
        } catch (NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
    }
}
