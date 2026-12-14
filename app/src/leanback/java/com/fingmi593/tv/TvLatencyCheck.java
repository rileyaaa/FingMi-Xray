// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import com.fingmi593.bridge.Bridge;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ServerSocket;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;

import okhttp3.Call;
import okhttp3.Credentials;
import okhttp3.OkHttpClient;
import okhttp3.Request;

/** One explicit TV editor request only. Playback's Bridge lives in :fingmi_xray, not this process. */
public final class TvLatencyCheck implements TvXraySettings.Measurement {
    private static final AtomicLong SERIAL = new AtomicLong();
    private static final String TARGET = "https://www.gstatic.com/generate_204";
    private volatile boolean cancelled;
    private volatile Call inFlight;

    @Override public boolean cancelled() { return cancelled; }

    @Override public void cancel() {
        cancelled = true;
        Call request = inFlight;
        if (request != null) request.cancel();
    }

    @Override public long measure(String link, String pin, boolean udp, boolean fragment) throws Exception {
        if (cancelled) throw new IOException();
        long owner = SERIAL.incrementAndGet();
        String user = UUID.randomUUID().toString(), password = UUID.randomUUID().toString();
        int socks, http;
        try (ServerSocket first = reserve(); ServerSocket second = reserve()) {
            socks = first.getLocalPort();
            http = second.getLocalPort();
        }
        if (cancelled) throw new IOException();
        // Exactly the same validated Bridge entry as playback. No draft writes,
        // URL-provided test host, DNS override, system proxy or TLS exceptions.
        Bridge.start(owner, link, pin, socks, http, user, password, udp, fragment);
        try {
            if (cancelled) throw new IOException();
            String auth = Credentials.basic(user, password);
            OkHttpClient client = new OkHttpClient.Builder()
                    .proxy(new Proxy(Proxy.Type.HTTP, new InetSocketAddress("127.0.0.1", http)))
                    .proxyAuthenticator((route, response) -> response.request().header("Proxy-Authorization") != null
                            ? null : response.request().newBuilder().header("Proxy-Authorization", auth).build())
                    .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
                    .callTimeout(10, TimeUnit.SECONDS).build();
            try {
                Call request = client.newCall(new Request.Builder().url(TARGET).build());
                inFlight = request;
                if (cancelled) throw new IOException();
                long started = System.nanoTime();
                try (var response = request.execute()) {
                    long elapsed = System.nanoTime() - started;
                    if (elapsed >= TimeUnit.SECONDS.toNanos(10)) throw new InterruptedIOException();
                    if (cancelled || response.code() != 204 || response.handshake() == null) throw new IOException();
                    return TimeUnit.NANOSECONDS.toMillis(elapsed);
                }
            } finally {
                inFlight = null;
                client.connectionPool().evictAll();
            }
        } finally {
            Bridge.stop(owner);
        }
    }

    private static ServerSocket reserve() throws IOException {
        return new ServerSocket(0, 1, InetAddress.getByAddress(new byte[]{127, 0, 0, 1}));
    }
}
