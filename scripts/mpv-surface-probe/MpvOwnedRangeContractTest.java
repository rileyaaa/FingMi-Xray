// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import androidx.media3.common.C;
import androidx.media3.datasource.DataSpec;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import okhttp3.Call;
import okhttp3.Headers;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Protocol;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;
import okio.Buffer;
import okio.Okio;
import okio.Source;
import okio.Timeout;

import java.io.IOException;
import java.net.Proxy;
import java.net.UnknownHostException;
import java.util.Arrays;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;

public final class MpvOwnedRangeContractTest {
    private static final String URI = "https://fixture.example.org/local-witness";
    private static final MediaType OCTETS = MediaType.get("application/octet-stream");

    // In-memory simulated media only. DNS is externally denied and no call ever reaches a network interceptor.
    private record Reply(int code, Headers headers, byte[] payload) {}

    private static final class Fixture implements AutoCloseable {
        final AtomicInteger read = new AtomicInteger(), closed = new AtomicInteger(), network = new AtomicInteger();
        final CopyOnWriteArrayList<Request> received = new CopyOnWriteArrayList<>();
        final Reply[] replies;
        final OkHttpClient client = new OkHttpClient.Builder().proxy(Proxy.NO_PROXY).dns(host -> {
            network.incrementAndGet();
            throw new UnknownHostException("fixture");
        }).addInterceptor(chain -> {
            Request request = chain.request();
            int index = received.size();
            received.add(request);
            if (index >= repliesCount()) throw new IOException("unexpected additional call");
            Reply reply = next(index);
            Buffer payload = new Buffer().write(reply.payload());
            var source = new Source() {
                @Override public long read(Buffer target, long n) {
                    read.incrementAndGet();
                    return payload.read(target, n);
                }
                @Override public Timeout timeout() { return Timeout.NONE; }
                @Override public void close() { closed.incrementAndGet(); }
            };
            return new Response.Builder().request(request).protocol(Protocol.HTTP_1_1)
                    .code(reply.code()).message("synthetic playback").headers(reply.headers())
                    .body(ResponseBody.create(Okio.buffer(source), OCTETS, reply.payload().length)).build();
        }).build();
        final Call.Factory installed = client::newCall;
        Fixture(Reply... replies) { this.replies = replies; }
        int repliesCount() { return replies.length; }
        Reply next(int index) { return replies[index]; }
        MpvProgressiveInput input(long position, long count, long offset) throws IOException {
            var spec = new DataSpec.Builder().setUri(URI).setPosition(position).setLength(count)
                    .setUriPositionOffset(offset).setHttpRequestHeaders(Map.of("X-Fixture-Playback","test-only")).build();
            return MpvOwnerHttpInput.prepare(new PlaybackNetworkScope(null, installed), installed, spec, () -> true,
                    true, (factory, auth) -> factory);
        }
        @Override public void close() {
            client.dispatcher().cancelAll();
            client.connectionPool().evictAll();
            client.dispatcher().executorService().shutdownNow();
            check(network.get() == 0, "network forbidden");
        }
    }

    private static Reply range(String span, String count, int start, int length) {
        Headers.Builder head = new Headers.Builder();
        if (span != null) head.add("Content-Range", span);
        if (count != null) head.add("Content-Length", count);
        return new Reply(206, head.build(), snippet(start,length));
    }

    private static byte[] snippet(int start, int length) {
        byte[] data = new byte[length];
        for (int i = 0; i < length; i++) data[i] = (byte) (start+i);
        return data;
    }

    public static void main(String[] argv) throws IOException {
        System.load(argv[0]);
        try (var f = new Fixture(range("bytes 3-10/40","8",3,8), range("bytes 9-10/40","2",9,2));
             var in = f.input(3,8,100)) {
            in.open();
            check(in.size() == 8, "known range");
            var a = new byte[4];
            check(in.read(a,0,4) == 4 && Arrays.equals(a,snippet(3,4)), "first bytes");
            check(in.seek(6) == 6 && in.read(a,0,4) == 2 && a[0] == 9 && a[1] == 10, "new seek bytes");
            check("bytes=3-10".equals(f.received.get(0).header("Range")) &&
                    "bytes=9-10".equals(f.received.get(1).header("Range")), "wire offsets ignore uriPositionOffset");
        }

        try (var f = new Fixture(range("Bytes 5-7/*",null,5,3)); var in = f.input(5,C.LENGTH_UNSET,0)) {
            in.open();
            var a = new byte[3];
            check(in.read(a,0,3) == 3 && Arrays.equals(a,snippet(5,3)), "open-ended 206 with valid unknown representation length");
        }

        // A non-seek-aware server's ordinary 200 still has its original Media3 skip path.
        try (var f = new Fixture(new Reply(200,Headers.of("Content-Length","16"),snippet(0,16)));
             var in = f.input(3,8,0)) {
            in.open();
            var a = new byte[8];
            check(in.read(a,0,8) == 8 && Arrays.equals(a,snippet(3,8)), "legacy 200 preserved");
        }

        // A consistent length alone must not make a stale server range valid after a seek.
        try (var f = new Fixture(range("bytes 3-10/40","8",3,8), range("bytes 3-4/40","2",3,2));
             var in = f.input(3,8,0)) {
            in.open();
            byte[] untouched = new byte[8];
            fails(() -> in.seek(6), "inconsistent 206 must reject before handing bytes to the demuxer");
            fails(() -> in.read(untouched,0,8), "failed seek retired");
            check(f.read.get() == 0 && f.closed.get() == 2 && f.received.size() == 2
                    && Arrays.equals(untouched,new byte[8]), "no data exposed, both sources closed, no fallback");
        }

        for (Reply reply : new Reply[] { range(null,"8",3,8), range("octets 3-10/40","8",3,8),
                range("bytes 3-2/40","8",3,8), range("bytes 3-10/10","8",3,8),
                range("bytes 3-10/9223372036854775808","8",3,8), range("bytes 3-9/40","7",3,7),
                range("bytes 3-10/40","7",3,8),
                new Reply(206,new Headers.Builder().add("Content-Range","bytes 3-10/40")
                        .add("Content-Range","bytes 3-10/40").build(),snippet(3,8)) }) {
            try (var f = new Fixture(reply); var in = f.input(3,8,0)) {
                fails(in::open, "unproven partial range denied");
                check(f.read.get() == 0 && f.closed.get() == 1 && f.received.size() == 1, "read-free, no retry");
            }
        }
        System.out.println("PASS 12 Media3/OkHttp owned HTTP range contracts: exact bytes, 200 compatibility, invalid 206 read-free");
    }

    @FunctionalInterface private interface Operation { void execute() throws IOException; }
    private static void fails(Operation run, String label) throws IOException {
        try { run.execute(); } catch (IOException e) {
            check("Media input unavailable".equals(e.getMessage()), "sanitized owned input failure");
            return;
        }
        throw new AssertionError(label);
    }
    private static void check(boolean ok, String detail) { if (!ok) throw new AssertionError(detail); }
}
