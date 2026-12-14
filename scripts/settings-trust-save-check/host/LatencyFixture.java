// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.bridge;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.util.concurrent.CountDownLatch;

/** Deliberately inert host replacement for JNI: hold the two declared loopback ports, never forward. */
public final class Bridge {
    public static final CountDownLatch bound = new CountDownLatch(1);
    public static ServerSocket http, socks;
    public static int starts, stops;
    public static long current;
    public static String scenario;
    public static Runnable onStart;

    public static void start(long owner, String input, String pin, long first, long second, String user,
                             String password, boolean udp, boolean fragment) throws IOException {
        if (!Sample.equals(input) || !pin.equals(Pin) || !udp || !fragment || owner <= 0 || first == second
                || password.length()<24 || user.length()<16 || user.equals(password))
            throw new AssertionError("request ownership/options");
        if (current != 0) throw new IOException("busy");
        starts++;
        if (scenario.equals("rejected")) throw new IOException();
        InetAddress loopback = InetAddress.getByAddress(new byte[]{127,0,0,1});
        socks = new ServerSocket((int)first,1,loopback);
        http = new ServerSocket((int)second,1,loopback);
        http.setSoTimeout(5000);
        current=owner;
        bound.countDown();
        if (onStart != null) onStart.run();
    }

    public static void stop(long owner) throws IOException {
        if (owner != current || current == 0) throw new AssertionError("unowned stop");
        current=0;
        http.close();
        socks.close();
        stops++;
        if (scenario.equals("stop-failed")) throw new IOException();
    }

    public static final String Sample="synthetic.invalid", Pin="ab".repeat(32);
}
