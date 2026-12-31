// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import com.fingmi593.bridge.Bridge;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import okhttp3.*;

/** Positive receipts are entirely synthetic. The unmodified cancellation and timeout paths meet a local silent socket. */
public final class LatencyReceipt {
    static int receipts;

    static Response receipt(Interceptor.Chain chain) throws IOException {
        Request r=chain.request();
        if (!r.url().toString().equals("https://www.gstatic.com/generate_204") ||
                !r.method().equals("GET") || r.body()!=null || r.headers().size()!=0 || receipts++!=0)
            throw new AssertionError("fixed-target empty request");
        if (Bridge.scenario.equals("http-failure")) throw new IOException();
        var builder = new Response.Builder().request(r).protocol(Protocol.HTTP_1_1).message("fixture")
                .code(switch(Bridge.scenario){case "portal" -> 200; case "redirect" -> 302; default -> 204;})
                .body(ResponseBody.create(new byte[0],null));
        if (!Bridge.scenario.equals("no-handshake"))
            builder.handshake(Handshake.get(TlsVersion.TLS_1_3, CipherSuite.TLS_AES_128_GCM_SHA256,List.of(),List.of()));
        return builder.build();
    }

    // A process-local stand-in holds two ports throughout. A refused same-process
    // claim and a child-process cancellation must both preserve the first owner.
    private static void coexist() throws Exception {
        InetAddress loopback=InetAddress.getByAddress(new byte[]{127,0,0,1});
        int first, second;
        try (var a=new ServerSocket(0,1,loopback); var b=new ServerSocket(0,1,loopback)){
            first=a.getLocalPort();
            second=b.getLocalPort();
        }
        Bridge.start(567,Bridge.Sample,Bridge.Pin,first,second,UUID.randomUUID().toString(),
                UUID.randomUUID().toString(),true,true);
        try {
            try {
                new TvLatencyCheck().measure(Bridge.Sample,Bridge.Pin,true,true);
                throw new AssertionError("overlapping owner accepted");
            } catch (IOException busy) {
                if (!"busy".equals(busy.getMessage())) throw busy;
            }
            Process child = new ProcessBuilder(Path.of(System.getProperty("java.home"),"bin","java").toString(),
                    "-cp",System.getProperty("java.class.path"),LatencyReceipt.class.getName(),"cancel").inheritIO().start();
            try {
                if (!child.waitFor(8,TimeUnit.SECONDS) || child.exitValue()!=0)
                    throw new AssertionError("second JVM did not finish");
            } finally {
                if (child.isAlive()) child.destroyForcibly();
            }
            if (Bridge.current!=567 || Bridge.starts!=1 || Bridge.stops!=0
                    || Bridge.socks.isClosed() || Bridge.http.isClosed() || receipts!=0)
                throw new AssertionError("outer owner changed");
        } finally {
            Bridge.stop(567);
        }
        if (!Bridge.socks.isClosed() || !Bridge.http.isClosed() || Bridge.stops!=1 || Bridge.current!=0)
            throw new AssertionError("outer owner not released");
        System.out.println("TV_LATENCY_parallel fixture: busy refused; separate JVM cancel preserved outer owner");
    }

    public static void main(String[] args) throws Exception {
        String mode=Bridge.scenario=args[0];
        if(mode.equals("parallel")){coexist();return;}
        var trial=new TvLatencyCheck();
        boolean starting=mode.equals("start-cancel");
        if(starting)Bridge.onStart=trial::cancel;
        boolean cancel=mode.equals("cancel"), stall=mode.equals("timeout");
        if(mode.equals("before"))trial.cancel();
        var work = new FutureTask<>(() -> {
            try {
                long value=trial.measure(Bridge.Sample,Bridge.Pin,true,true);
                return value>=0?"ok":"invalid";
            } catch (InterruptedIOException expired) {return "timeout";}
            catch (IOException expected) {return "error";}
        });
        Thread thread=new Thread(work);thread.setDaemon(true);
        long then=System.nanoTime();
        thread.start();
        String result;
        if(cancel||stall){
            if(!Bridge.bound.await(2,TimeUnit.SECONDS))throw new AssertionError("loopback bind");
            // The fixture does not read, copy, decrypt or forward a single byte.
            try(var peer=Bridge.http.accept()){
                if(!peer.getInetAddress().isLoopbackAddress())throw new AssertionError("non-local peer");
                if(cancel)trial.cancel();
                result=work.get(cancel?3:13,TimeUnit.SECONDS);
            }
        } else result=work.get(3,TimeUnit.SECONDS);
        long elapsed=TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-then);
        int starts=mode.equals("before")?0:1, stops=mode.equals("rejected")?0:starts;
        if(Bridge.current!=0 || Bridge.starts!=starts || Bridge.stops!=stops
                || (stops==1 && (!Bridge.socks.isClosed()||!Bridge.http.isClosed())))
            throw new AssertionError("unreleased test resources");
        if (receipts!=(cancel||stall||starting?0:stops))throw new AssertionError("request count");
        if (!result.equals(mode.equals("pass")?"ok":stall?"timeout":"error")
                || (stall && (elapsed<9500 || elapsed>14000)) || ((cancel||starting) && !trial.cancelled()))
            throw new AssertionError(mode+" unexpected "+result);
        System.out.println("TV_LATENCY_"+mode+" "+elapsed+"ms, synthetic JNI, stopped="+Bridge.stops);
    }
}
