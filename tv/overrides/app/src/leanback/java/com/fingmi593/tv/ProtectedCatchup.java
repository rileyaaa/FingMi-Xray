package com.fingmi593.tv;

import com.fingmi593.policy.RemoteMediaAddress;
import com.fongmi.android.tv.bean.Catchup;
import com.fongmi.android.tv.bean.EpgData;

import java.util.Map;

import okhttp3.HttpUrl;

/** Immutable replay snapshot, applied only after the owned remote STRM has resolved. No network IO. */
public final class ProtectedCatchup {
    private final Catchup template;
    private final EpgData airing;

    private ProtectedCatchup(Catchup source, EpgData data) {
        if (source == null || data == null || !data.isValidRange()) throw new IllegalArgumentException("Invalid replay range");
        template = Catchup.create();
        template.setType(source.getType());
        template.setDays(Integer.toString(source.getDays()));
        template.setRegex(source.getRegex());
        template.setReplace(source.getReplace());
        template.setSource(source.getSource());
        airing = new EpgData();
        airing.setStartTime(data.getStartTime());
        airing.setEndTime(data.getEndTime());
    }

    public static ProtectedCatchup capture(Catchup source, EpgData data) { return new ProtectedCatchup(source, data); }

    public record Target(String address, Map<String, String> headers, boolean clearAuth) {
        @Override public String toString() { return "ProtectedCatchupTarget[redacted]"; }
    }

    public Target apply(String resolved, Map<String, String> headers, boolean alreadyCrossedOrigin) {
        HttpUrl before = HttpUrl.parse(resolved);
        String formatted = template.format(resolved, airing);
        HttpUrl after = HttpUrl.parse(formatted);
        if (!safe(before) || !safe(after) || ProtectedStrmReader.isRemotePointer(after)
                || (before.isHttps() && !after.isHttps())) throw new IllegalArgumentException("Replay target unavailable");
        boolean crossed = alreadyCrossedOrigin || !before.scheme().equals(after.scheme())
                || !before.host().equals(after.host()) || before.port() != after.port();
        return new Target(after.toString(), crossed ? Map.of() : Map.copyOf(headers), crossed);
    }

    private static boolean safe(HttpUrl url) {
        return url != null && url.encodedUsername().isEmpty() && url.encodedPassword().isEmpty()
                && RemoteMediaAddress.isPublicTarget(url.host());
    }
}
