package androidx.media3.common.util;

import android.os.Bundle;
import androidx.media3.common.MediaItem;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

/** Keeps request headers separate from segment and playback metadata in extras. */
public final class PlaybackRequestHeaders {
    private static final String KEY = "fingmi598.request.headers";
    private PlaybackRequestHeaders() {}

    public static Bundle toBundle(Map<String, String> headers) {
        Bundle values = new Bundle();
        if (headers != null) for (Map.Entry<String, String> entry : headers.entrySet()) {
            String name = Objects.requireNonNull(entry.getKey());
            if (name.isEmpty()) throw new IllegalArgumentException("Empty header name");
            values.putString(name, Objects.requireNonNull(entry.getValue()));
        }
        Bundle extras = new Bundle();
        extras.putBundle(KEY, values);
        return extras;
    }

    public static Map<String, String> from(MediaItem item) {
        if (item == null || item.requestMetadata.extras == null) return Map.of();
        Bundle extras = item.requestMetadata.extras;
        Bundle values = extras.getBundle(KEY);
        if (values == null) {
            // Existing 593 requests used a flat String-only bundle. Never turn
            // newly added structured playback metadata into an HTTP header.
            values = extras;
        }
        Map<String, String> result = new LinkedHashMap<>();
        for (String name : values.keySet()) {
            if (values == extras && name.startsWith("fingmi598.")) continue;
            Object value = values.get(name);
            if (value instanceof String text) result.put(name, text);
        }
        return Collections.unmodifiableMap(result);
    }
}
