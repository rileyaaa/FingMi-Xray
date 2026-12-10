package com.fingmi593.tv;

import androidx.media3.datasource.DataSpec;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.net.Proxy;
import java.net.UnknownHostException;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Pattern;

import okhttp3.Call;
import okhttp3.Interceptor;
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

public final class MpvOwnerHttpInputTest {
    // The fixture rejects every DNS lookup and intercepts all HTTP before transport.
    private static final String URL = "https://fixture.example.org/media";
    private static final String AUTH = "Basic Zml4dHVyZTppbnB1dA=="; // synthetic fixture value
    private static final Pattern RANGE = Pattern.compile("bytes=(\\d+)-(\\d+)");
    private static final MediaType OCTET = MediaType.get("application/octet-stream");
    private static final byte[] CONTENT = new byte[40];

    private static final class MemoryClient implements AutoCloseable {
        final CountDownLatch opening = new CountDownLatch(1), bodyRead = new CountDownLatch(1);
        final List<Request> requests = new CopyOnWriteArrayList<>();
        final List<Call> calls = new CopyOnWriteArrayList<>();
        final AtomicInteger dns = new AtomicInteger();
        final byte[] payload;
        MemoryClient() { this(CONTENT); }
        MemoryClient(byte[] payload) { this.payload=payload; }
        final OkHttpClient client = new OkHttpClient.Builder().proxy(Proxy.NO_PROXY)
                .dns(host -> { dns.incrementAndGet(); throw new UnknownHostException("fixture DNS denied"); })
                .addInterceptor(this::respond).build();
        final Call.Factory owned = request -> {
            Call call = client.newCall(request);
            calls.add(call);
            return call;
        };

        private Response respond(Interceptor.Chain chain) throws IOException {
            Request request = chain.request();
            requests.add(request);
            String path = request.url().encodedPath();
            if (path.equals("/open")) {
                opening.countDown();
                awaitCancel(chain.call());
                throw new IOException("INTERNAL-FIXTURE-OPEN-CANCELLED");
            }
            Response.Builder reply = new Response.Builder().request(request).protocol(Protocol.HTTP_1_1);
            if (path.equals("/fail")) {
                return reply.code(403).message("INTERNAL-FIXTURE-DENIED")
                        .body(ResponseBody.create("INTERNAL-FIXTURE-RESPONSE", OCTET)).build();
            }
            var range = RANGE.matcher(java.util.Objects.requireNonNullElse(request.header("Range"), ""));
            if (!range.matches()) throw new IOException("fixture structured Range required");
            int start = Integer.parseInt(range.group(1)), end = Integer.parseInt(range.group(2)) + 1;
            if (start < 0 || end <= start || end > payload.length) throw new IOException("bad fixture range");
            ResponseBody body;
            if (path.equals("/body")) {
                var source = new Source() {
                    @Override public long read(Buffer ignored, long count) throws IOException {
                        bodyRead.countDown();
                        awaitCancel(chain.call());
                        throw new IOException("INTERNAL-FIXTURE-BODY-CANCELLED");
                    }
                    @Override public Timeout timeout() { return Timeout.NONE; }
                    @Override public void close() {}
                };
                body = ResponseBody.create(Okio.buffer(source), OCTET, end - start);
            } else {
                body = ResponseBody.create(Arrays.copyOfRange(payload,start,end), OCTET);
            }
            return reply.code(206).message("Partial Content")
                    .header("Content-Range", "bytes " + start + "-" + (end-1) + "/" + payload.length)
                    .header("Content-Length",Integer.toString(end-start)).body(body).build();
        }

        @Override public void close() {
            client.dispatcher().cancelAll();
            client.connectionPool().evictAll();
            client.dispatcher().executorService().shutdownNow();
            check(dns.get()==0, "fixture had no DNS or transport fallback");
        }
    }

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        for (int i=0;i<CONTENT.length;i++) CONTENT[i]=(byte)i;
        rangeAndActualAuth();
        wrongOwnerAndBadRouteRejected();
        retiringBeforePublishDoesNotEnqueue();
        cancelOpenDoesNotCancelSibling();
        cancelBodyDoesNotExposeByte();
        responseFailureDoesNotRetryAnotherTransport();
        System.out.println("PASS 6 owned HTTP cases: real Media3 HTTP and OkHttp; no DNS/network traffic");
        if (args.length == 2) {
            System.load(args[1]);
            actualLibmpvThroughOwnedHttp();
            System.out.println("PASS real Linux libmpv WAV/seek over native and typed TV Media3 HTTP bridges; IP sockets blocked");
        }
    }

    private static DataSpec spec(String path, long start, long length) {
        return new DataSpec.Builder().setUri("https://fixture.example.org"+path)
                .setPosition(start).setLength(length).setHttpRequestHeaders(Map.of("X-Playback-Fixture","marker")).build();
    }

    private static Auth.Context fixtureAuth() {
        Auth.Context context = Auth.capture(URL,Map.of("Authorization",AUTH),URL,AUTH);
        check(context!=null, "actual project auth context");
        return context;
    }

    private static Call.Factory testAttachAuth(Call.Factory calls, Auth.Context context) {
        // Capture uses the actual project Auth.Context. The production seam supplies
        // OkHttp::withPlaybackAuth, not a duplicate auth implementation.
        if (context == null) return calls;
        return request -> {
            Request.Builder b = request.newBuilder();
            context.getHeaders(request.url().toString(),Map.of()).forEach(b::header);
            return calls.newCall(b.build());
        };
    }

    private static MpvProgressiveInput item(Call.Factory calls, DataSpec s, AtomicBoolean current) throws IOException {
        return MpvOwnerHttpInput.prepare(new PlaybackNetworkScope(fixtureAuth(),calls),calls,s,current::get,
                true,MpvOwnerHttpInputTest::testAttachAuth);
    }

    private static void rangeAndActualAuth() throws Exception {
        try (MemoryClient f = new MemoryClient();
             MpvProgressiveInput item = item(f.owned,spec("/media",3,8),new AtomicBoolean(true))) {
            item.open();
            eq(item.size(),8);
            byte[] data = new byte[4]; eq(item.read(data,0,4),4);
            check(Arrays.equals(data,new byte[]{3,4,5,6}),"initial response bytes");
            eq(item.seek(6),6); eq(item.read(data,0,4),2);
            check(data[0]==9&&data[1]==10,"range reopen bytes");
            eq(f.requests.size(),2);
            check(f.requests.get(0).header("Range").equals("bytes=3-10"),"exact first Range");
            check(f.requests.get(1).header("Range").equals("bytes=9-10"),"exact second Range");
            for (Request sent:f.requests) {
                check(AUTH.equals(sent.header("Authorization")),"captured auth preserved");
                check("marker".equals(sent.header("X-Playback-Fixture")),"playback header preserved");
                check("identity".equals(sent.header("Accept-Encoding")),"byte ranges not compressed");
            }
        }
    }

    private static void wrongOwnerAndBadRouteRejected() throws Exception {
        try (MemoryClient f=new MemoryClient()) {
            var owner=new PlaybackNetworkScope(null,f.owned);
            var attached=new AtomicInteger();
            java.util.function.BiFunction<Call.Factory,Auth.Context,Call.Factory> mark=(c,a)->{attached.incrementAndGet();return c;};
            fail(() -> MpvOwnerHttpInput.prepare(owner, f.client, spec("/media",0,4),()->true,true,mark));
            fail(() -> MpvOwnerHttpInput.prepare(owner, f.owned, spec("/media",0,4),()->false,true,mark));
            for (String bad:List.of("file:///not-media","https://127.0.0.1/","https://fixture.example.invalid/",
                    "https://name:pass@fixture.example.org/","https://fixture.example.org/#not-a-resource")) {
                fail(() -> MpvOwnerHttpInput.prepare(owner,f.owned,
                        spec("/media",0,4).buildUpon().setUri(bad).build(),()->true,true,mark));
            }
            for (String header:List.of("Host","rAnGe","PROXY-AUTHORIZATION")) {
                fail(() -> MpvOwnerHttpInput.prepare(owner,f.owned,
                        spec("/media",0,4).buildUpon().setHttpRequestHeaders(Map.of(header,"test")).build(),
                        ()->true,true,mark));
            }
            eq(attached.get(),0); eq(f.calls.size(),0);
        }
    }

    private static void retiringBeforePublishDoesNotEnqueue() throws Exception {
        try (MemoryClient f=new MemoryClient()) {
            var acquired = new CountDownLatch(1); var proceed = new CountDownLatch(1);
            var candidate = new AtomicReference<Call>();
            Call.Factory delayed = request -> {
                var call = f.owned.newCall(request);
                candidate.set(call);
                acquired.countDown();
                try { if (!proceed.await(3,TimeUnit.SECONDS)) throw new IllegalStateException("fixture timeout"); }
                catch (InterruptedException e) { Thread.currentThread().interrupt(); throw new IllegalStateException("fixture interrupted"); }
                return call;
            };
            try (MpvProgressiveInput item=item(delayed,spec("/media",0,4),new AtomicBoolean(true))) {
                FutureTask<Void> opening=work(()->{item.open();return null;});
                within(acquired);
                item.cancel();
                proceed.countDown();
                interrupted(opening);
                check(candidate.get().isCanceled() && !candidate.get().isExecuted(),"retired call never enqueued");
                eq(f.requests.size(),0);
            }
        }
    }

    private static void cancelOpenDoesNotCancelSibling() throws Exception {
        try (MemoryClient f=new MemoryClient();
             MpvProgressiveInput blocked=item(f.owned,spec("/open",0,4),new AtomicBoolean(true));
             MpvProgressiveInput alive=item(f.owned,spec("/media",4,4),new AtomicBoolean(true))) {
            FutureTask<Void> opening=work(()->{blocked.open();return null;});
            within(f.opening);
            alive.open();
            blocked.cancel();
            interrupted(opening);
            check(f.calls.get(0).isCanceled() && !f.calls.get(1).isCanceled(),"cancel only the blocked call");
            byte[] target=new byte[4];eq(alive.read(target,0,4),4);
            check(Arrays.equals(target,new byte[]{4,5,6,7}),"sibling retains its own stream");
        }
    }

    private static void cancelBodyDoesNotExposeByte() throws Exception {
        try (MemoryClient f=new MemoryClient();
             MpvProgressiveInput item=item(f.owned,spec("/body",4,4),new AtomicBoolean(true))) {
            item.open();
            byte[] untouched=new byte[]{99,99};
            FutureTask<Integer> read=work(()->item.read(untouched,0,untouched.length));
            within(f.bodyRead);
            item.cancel();
            interrupted(read);
            check(f.calls.get(0).isCanceled(),"the real body Call is cancelled");
            check(Arrays.equals(untouched,new byte[]{99,99}),"retired body bytes never delivered");
        }
    }

    private static void responseFailureDoesNotRetryAnotherTransport() throws Exception {
        try (MemoryClient f=new MemoryClient();
             MpvProgressiveInput item=item(f.owned,spec("/fail",0,4),new AtomicBoolean(true))) {
            try { item.open();throw new AssertionError("expected rejected response"); }
            catch (IOException e) {check(e.getMessage().equals("Media input unavailable") && e.getCause()==null,
                    "no HTTP failure details escape");}
            fail(item::size);
            eq(f.requests.size(),1);eq(f.calls.size(),1);
        }
    }

    private static void actualLibmpvThroughOwnedHttp() throws Exception {
        byte[] wav=MpvProgressiveStreamHostTest.wave();
        for (boolean typed : new boolean[]{false, true}) {
            try (MemoryClient f = new MemoryClient(wav);
                 MpvProgressiveInput item=item(f.owned,spec("/media",0,wav.length),new AtomicBoolean(true))) {
                java.util.function.BooleanSupplier sawRange = () -> f.requests.stream().anyMatch(r -> {
                    String value=r.header("Range");
                    if(value==null)return false;
                    var match=RANGE.matcher(value);
                    return match.matches() && Long.parseLong(match.group(1)) > 640000;
                });
                if (typed) MpvProgressiveStreamHostTest.playTypedOwnedHttp(item,wav.length,sawRange);
                else MpvProgressiveStreamHostTest.playOwnedHttp(item,wav.length,sawRange);
                check(f.requests.size()>=2 && f.requests.stream().allMatch(r ->
                        AUTH.equals(r.header("Authorization")) && "marker".equals(r.header("X-Playback-Fixture"))),
                        "actual mpv reads preserved app-owned authorizer across seek");
            }
        }
    }

    @FunctionalInterface interface OwnedFixture { void read(MpvProgressiveInput input) throws Exception; }

    static void withOwnedBytes(byte[] media, OwnedFixture operation) throws Exception {
        try (var client = new MemoryClient(media);
             var input = item(client.owned, spec("/media",0,media.length),new AtomicBoolean(true))) {
            operation.read(input);
            check(!client.requests.isEmpty() && client.requests.stream().allMatch(request ->
                    AUTH.equals(request.header("Authorization")) &&
                    "marker".equals(request.header("X-Playback-Fixture"))),
                    "owned rendering observed its exact authorized HTTP client");
        }
    }

    @FunctionalInterface private interface Check {void run() throws IOException;}
    private static void fail(Check attempt) throws IOException {
        try { attempt.run();throw new AssertionError("expected denial"); }
        catch (IOException expected) {check(expected.getMessage().startsWith("Media input "),"sanitized denial");}
    }

    private static void within(CountDownLatch latch) throws InterruptedException {
        check(latch.await(2,TimeUnit.SECONDS),"fixture synchronization timed out");
    }
    private static void awaitCancel(Call call) throws IOException {
        long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(3);
        while (!call.isCanceled() && System.nanoTime()<deadline) {
            try {Thread.sleep(5);}catch(InterruptedException e){Thread.currentThread().interrupt();throw new InterruptedIOException();}
        }
        if (!call.isCanceled()) throw new IOException("fixture failed to cancel");
    }

    private static <V> FutureTask<V> work(java.util.concurrent.Callable<V> body) {
        FutureTask<V> result=new FutureTask<>(body);
        Thread t=new Thread(result,"mpv-owned-http-test"); t.setDaemon(true);t.start();
        return result;
    }
    private static void interrupted(FutureTask<?> result) throws Exception {
        try {result.get(2,TimeUnit.SECONDS);throw new AssertionError("expected cancellation");}
        catch(ExecutionException e) {check(e.getCause() instanceof InterruptedIOException,"owned cancellation type");}
    }
    private static void eq(long actual,long expected){if(actual!=expected) throw new AssertionError(actual+" != "+expected);}
    private static void check(boolean good,String name){if(!good) throw new AssertionError(name);}
}
