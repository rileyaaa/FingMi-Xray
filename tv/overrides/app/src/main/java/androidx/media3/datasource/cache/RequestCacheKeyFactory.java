package androidx.media3.datasource.cache;

import androidx.media3.datasource.DataSpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.TreeMap;

/** Partition cache bytes by authorization context and the effective request, without exposing secrets in keys. */
public final class RequestCacheKeyFactory implements CacheKeyFactory {
    private final String namespace, authScope;
    private final Map<String,String> headers;
    public RequestCacheKeyFactory(String namespace, String authScope, Map<String,String> headers) {
        this.namespace = Objects.requireNonNull(namespace);
        this.authScope = Objects.requireNonNull(authScope);
        this.headers = Map.copyOf(headers);
    }
    private static void field(MessageDigest hash, String value) {
        byte[] bytes = value.getBytes(StandardCharsets.UTF_8);
        int n = bytes.length;
        hash.update(new byte[] {(byte)(n >>> 24), (byte)(n >>> 16), (byte)(n >>> 8), (byte)n});
        hash.update(bytes);
    }
    @Override public String buildCacheKey(DataSpec data) {
        try {
            MessageDigest hash = MessageDigest.getInstance("SHA-256");
            field(hash, "request-cache-v1"); field(hash, namespace); field(hash, authScope);
            field(hash, data.key == null ? data.uri.toString() : data.key);
            field(hash, Integer.toString(data.httpMethod));
            TreeMap<String,String> effective = new TreeMap<>();
            headers.forEach((key,value) -> effective.put(key.toLowerCase(Locale.ROOT), value));
            data.httpRequestHeaders.forEach((key,value) -> effective.put(key.toLowerCase(Locale.ROOT), value));
            effective.forEach((key,value) -> { field(hash,key); field(hash,value); });
            field(hash, "body");
            if (data.httpBody == null) hash.update((byte)0);
            else { hash.update((byte)1); hash.update(data.httpBody); }
            StringBuilder out = new StringBuilder("tv-request-v1:");
            for (byte value : hash.digest()) out.append("0123456789abcdef".charAt((value & 255) >>> 4)).append("0123456789abcdef".charAt(value & 15));
            return out.toString();
        } catch (NoSuchAlgorithmException unavailable) { throw new IllegalStateException(unavailable); }
    }
}
