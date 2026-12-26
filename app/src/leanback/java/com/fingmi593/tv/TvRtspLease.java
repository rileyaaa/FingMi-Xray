// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.Socket;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import javax.net.SocketFactory;

/** One TV playback client. RTSP control and interleaved RTP share its local HTTP proxy. */
final class TvRtspLease implements AutoCloseable {
    private final InetSocketAddress loopback;
    private final String authorization;
    private final BooleanSupplier current;
    private final Set<Socket> active = new HashSet<>();
    private boolean retired;

    TvRtspLease(int port, String authorization, BooleanSupplier current) {
        if (port < 1024 || port > 65535 || !authorization.matches("Basic [a-zA-Z0-9+/]+={0,2}"))
            throw new IllegalArgumentException("Invalid local playback transport");
        this.loopback = new InetSocketAddress("127.0.0.1", port);
        this.authorization = authorization;
        this.current = current;
    }

    static URI endpoint(String raw) {
        URI uri;
        try { uri = URI.create(raw); }
        catch (IllegalArgumentException | NullPointerException invalid) {
            throw new IllegalArgumentException("Invalid RTSP address");
        }
        String scheme = uri.getScheme();
        if (!("rtsp".equalsIgnoreCase(scheme) || "rtspt".equalsIgnoreCase(scheme))
                || uri.getHost() == null || uri.getHost().contains("%") || uri.getRawFragment() != null
                || uri.getRawAuthority().endsWith(":") || uri.getPort() == 0 || uri.getPort() > 65535)
            throw new IllegalArgumentException("Unsupported RTSP endpoint");
        return uri;
    }

    SocketFactory forItem(String raw) {
        return sockets(this, endpoint(raw));
    }

    // Fail on the Media3 loading thread, not on the TV UI thread.
    static SocketFactory denied() {
        return sockets(null, null);
    }

    private static SocketFactory sockets(TvRtspLease lease, URI uri) {
        String host = uri == null ? "" : uri.getHost();
        int port = uri == null ? -1 : uri.getPort() == -1 ? 554 : uri.getPort();
        return new SocketFactory() {
            @Override public Socket createSocket(String target, int requestedPort) throws IOException {
                if (lease == null || port != requestedPort || !(host.equalsIgnoreCase(target) ||
                        (host.startsWith("[") && host.equalsIgnoreCase("[" + target + "]")))) throw refused();
                return lease.connect(host + ":" + port);
            }
            @Override public Socket createSocket() throws IOException { throw refused(); }
            @Override public Socket createSocket(InetAddress a, int p) throws IOException { throw refused(); }
            @Override public Socket createSocket(InetAddress a, int p, InetAddress b, int q) throws IOException { throw refused(); }
            @Override public Socket createSocket(String a, int p, InetAddress b, int q) throws IOException { throw refused(); }
        };
    }

    private static IOException refused() { return new IOException("TV RTSP transport unavailable"); }

    private Socket connect(String authority) throws IOException {
        Socket socket = new Socket(Proxy.NO_PROXY) {
            @Override public void close() throws IOException {
                synchronized (TvRtspLease.this) { active.remove(this); }
                super.close();
            }
        };
        boolean ready = false;
        try {
            synchronized (this) {
                if (retired || !current.getAsBoolean()) throw refused();
                active.add(socket);
            }
            // Never resolve the media hostname on the device. This is the only socket destination.
            socket.connect(loopback, 3000);
            if (!current.getAsBoolean()) throw refused();
            String headers = "CONNECT " + authority + " HTTP/1.1\r\nHost: " + authority
                    + "\r\nProxy-Authorization: " + authorization + "\r\n\r\n";
            socket.getOutputStream().write(headers.getBytes(StandardCharsets.US_ASCII));
            socket.getOutputStream().flush();
            readResponse(socket);
            socket.setSoTimeout(0);
            synchronized (this) {
                if (retired || !current.getAsBoolean() || socket.isClosed()) throw refused();
                ready = true;
            }
            return socket;
        } finally {
            if (!ready) socket.close();
        }
    }

    private static void readResponse(Socket socket) throws IOException {
        // Read exactly through the empty line, leaving every RTSP byte for Media3.
        long start = System.nanoTime();
        var input = socket.getInputStream();
        StringBuilder line = new StringBuilder();
        boolean first = true, cr = false;
        for (int i = 0; i < 8192; i++) {
            long remaining = 8000 - TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start);
            if (remaining <= 0) throw refused();
            socket.setSoTimeout((int) remaining);
            int b = input.read();
            if (cr) {
                if (b != '\n') throw refused();
                if (first) {
                    if (!line.toString().matches("HTTP/1[.][01] 200( .*)?")) throw refused();
                    first = false;
                } else if (line.length() == 0) return;
                else if (line.indexOf(":") <= 0) throw refused();
                line.setLength(0);
                cr = false;
            } else if (b == '\r') cr = true;
            else if (b < 32 || b > 126) throw refused();
            else line.append((char)b);
        }
        throw refused();
    }

    @Override public void close() {
        Socket[] sockets;
        synchronized (this) {
            retired = true;
            sockets = active.toArray(new Socket[0]);
            active.clear();
        }
        for (Socket socket : sockets) try { socket.close(); } catch (IOException ignored) {}
    }
}
