package com.fingmi593.tv;

import com.fingmi593.policy.RemoteMediaAddress;
import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.HttpUrl;
import okhttp3.Request;
import okhttp3.Response;

import java.io.IOException;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** Only one transport factory is accepted; this class has no ordinary HTTP client or direct fallback. */
final class ProtectedStrmLoader {
    private ProtectedStrmLoader() {}

    record Resolution(String address,Map<String,String> headers,boolean crossedOrigin) {
        @Override public String toString() { return "ProtectedStrmResolution[redacted]"; }
    }

    static Call start(Call.Factory scoped,String source,Map<String,String> supplied,BooleanSupplier stillOwned,
                      Consumer<Resolution> ready,Runnable rejected) {
        if (!stillOwned.getAsBoolean()) return null;
        if (scoped==null || source==null || source.indexOf('\\')>=0) {
            rejected.run();
            return null;
        }
        HttpUrl pointer=HttpUrl.parse(source);
        if (pointer==null || !ProtectedStrmReader.isRemotePointer(pointer)
                || !pointer.encodedUsername().isEmpty() || !pointer.encodedPassword().isEmpty()
                || !RemoteMediaAddress.isPublicTarget(pointer.host())) {
            rejected.run();
            return null;
        }
        Call requested;
        Map<String,String> headers;
        try {
            headers=copyHeaders(supplied,false);
            Request.Builder request=new Request.Builder().url(pointer).get();
            for (var h:headers.entrySet()) request.addHeader(h.getKey(),h.getValue());
            if (!stillOwned.getAsBoolean()) return null;
            requested=scoped.newCall(request.build());
            if (!stillOwned.getAsBoolean()) {requested.cancel();return null;}
        } catch (RuntimeException invalid) {
            if (stillOwned.getAsBoolean()) rejected.run();
            return null;
        }
        Callback callback=new Callback() {
            @Override public void onFailure(Call call,IOException failure) {
                if (!call.isCanceled() && stillOwned.getAsBoolean()) rejected.run();
            }
            @Override public void onResponse(Call call,Response response) {
                Resolution accepted;
                try (Response ignored=response) {
                    HttpUrl media=ProtectedStrmReader.read(pointer,response,
                            () -> !call.isCanceled() && stillOwned.getAsBoolean());
                    boolean crossed=!sameOrigin(pointer,media) || !sameOrigin(response.request().url(),media);
                    accepted=new Resolution(media.toString(),copyHeaders(headers,crossed),crossed);
                } catch (IOException | RuntimeException invalid) {
                    onFailure(call,new IOException("STRM_SCOPED_READ_FAILED"));
                    return;
                }
                if (!call.isCanceled() && stillOwned.getAsBoolean()) ready.accept(accepted);
            }
        };
        try { requested.enqueue(callback); }
        catch (RuntimeException invalid) {
            requested.cancel();
            if (stillOwned.getAsBoolean()) rejected.run();
            return null;
        }
        return requested;
    }

    private static boolean sameOrigin(HttpUrl a,HttpUrl b) {
        return a.scheme().equals(b.scheme()) && a.host().equals(b.host()) && a.port()==b.port();
    }

    private static Map<String,String> copyHeaders(Map<String,String> supplied,boolean crossed) {
        Map<String,String> safe=new HashMap<>();
        if (supplied==null) return safe;
        for (var h : supplied.entrySet()) {
            if (h.getKey()==null || h.getValue()==null) continue;
            String low=h.getKey().toLowerCase(Locale.ROOT);
            switch(low) {
                case "connection","content-length","host","proxy-authorization","proxy-connection","range",
                     "te","trailer","transfer-encoding","upgrade" -> {continue;}
                default -> {}
            }
            if (crossed && !low.equals("user-agent") && !low.equals("accept") && !low.equals("accept-language"))
                continue; // includes credentials in arbitrary service-specific headers.
            safe.put(h.getKey(),h.getValue());
        }
        return safe;
    }
}
