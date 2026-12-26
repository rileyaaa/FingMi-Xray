// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/** Compile with TvRtspLease.java. Real loopback sockets, no DNS or upstream service. */
public final class TvRtspLeaseCheck {
    private static int checks;
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("RTSP check " + checks);
        checks++;
    }
    interface Attempt { Socket open() throws IOException; }
    private static void reject(Attempt f) throws Exception {
        try (Socket ignored = f.open()) { throw new AssertionError("Unexpected socket"); }
        catch (IOException expected) { checks++; }
    }

    public static void main(String[] args) throws Exception {
        reject(() -> TvRtspLease.denied().createSocket("media.invalid",554));
        for (String raw : List.of("http://fixture.invalid/", "rtsp:opaque", "rtsp://host:/",
                "rtsp://host:0", "rtsp://host:65536", "rtspt://host/x#other",
                "rtsp://bad host/", "rtsp://host%0d%0a.test/")) {
            try { TvRtspLease.endpoint(raw); throw new AssertionError("Invalid endpoint accepted"); }
            catch (IllegalArgumentException expected) { checks++; }
        }
        for (String scheme : List.of("rtsp", "RTSPT")) {
            try (var proxy = new ServerSocket(0, 2, InetAddress.getByName("127.0.0.1"))) {
                proxy.setSoTimeout(2500);
                var current = new AtomicBoolean(true);
                var lease = new TvRtspLease(proxy.getLocalPort(), "Basic dHY6dHY=", current::get);
                String host = "media.invalid";
                var factory = lease.forItem(scheme + "://viewer:synthetic@" + host + "/live");
                reject(() -> factory.createSocket("other.invalid",554));
                reject(() -> factory.createSocket(host,8554));
                reject(() -> factory.createSocket(InetAddress.getLoopbackAddress(),554));
                reject(factory::createSocket);
                current.set(false);
                reject(() -> factory.createSocket(host,554));
                current.set(true);
                for (String status : List.of("407 Authentication Required", "302 Found", "2000 Wrong", "200 OK")) {
                    FutureTask<Socket> open = new FutureTask<>(() -> factory.createSocket(host,554));
                    Thread t = new Thread(open);
                    t.setDaemon(true);
                    t.start();
                    try (Socket peer = proxy.accept()) {
                        peer.setSoTimeout(2500);
                        var reader = new java.io.BufferedReader(new java.io.InputStreamReader(
                                peer.getInputStream(), StandardCharsets.US_ASCII));
                        check("CONNECT media.invalid:554 HTTP/1.1".equals(reader.readLine()));
                        check("Host: media.invalid:554".equals(reader.readLine()));
                        check("Proxy-Authorization: Basic dHY6dHY=".equals(reader.readLine()));
                        check("".equals(reader.readLine()));
                        peer.getOutputStream().write(("HTTP/1.1 "+status+"\r\nX-TV: a\r\n\r\nRTSP/1.0").getBytes(StandardCharsets.US_ASCII));
                        if ("200 OK".equals(status)) {
                            try (var s=open.get(3,TimeUnit.SECONDS)) {
                                check(s.getSoTimeout()==0 && s.getInputStream().read()=='R');
                                lease.close();
                                check(s.isClosed());
                            }
                        } else {
                            try { open.get(3,TimeUnit.SECONDS); throw new AssertionError("Refusal ignored"); }
                            catch (java.util.concurrent.ExecutionException e) { check(e.getCause() instanceof IOException); }
                        }
                    }
                }
                reject(() -> factory.createSocket(host,554));
                var next = new TvRtspLease(proxy.getLocalPort(),"Basic dHY6dHY=",current::get);
                var waiting = next.forItem(scheme+"://media.invalid:8554/video");
                FutureTask<Socket> request = new FutureTask<>(() -> waiting.createSocket(host,8554));
                new Thread(request).start();
                try (Socket peer = proxy.accept()) {
                    peer.setSoTimeout(2500);
                    check(peer.getInputStream().read()=='C');
                    next.close();
                    try { request.get(3,TimeUnit.SECONDS); throw new AssertionError("Retired during response"); }
                    catch (java.util.concurrent.ExecutionException e) { check(e.getCause() instanceof IOException); }
                }
            }
        }
        System.out.println("TV_RTSP_LEASE checks="+checks+" loopback only, no Media3 or Android claim");
    }
}
