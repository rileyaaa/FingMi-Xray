package com.fingmi593.tv;

import androidx.media3.common.MediaItem;
import androidx.media3.datasource.DataSpec;
import com.fingmi593.policy.RemoteMediaAddress;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BiFunction;
import java.util.function.BooleanSupplier;
import java.util.regex.Pattern;
import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.HttpUrl;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okio.Timeout;

/** Optional, exact-request progressive resume proof; no legacy App route currently invokes this path. */
final class MpvScopedResumeInput implements AutoCloseable {
    private static final Pattern RANGE = Pattern.compile("bytes=(\\d{1,19})-(\\d{1,19})");
    private static final Pattern CONTENT_RANGE = Pattern.compile("bytes (\\d{1,19})-(\\d{1,19})/(\\d{1,19})");
    private static final Pattern STRONG_TAG = Pattern.compile("\"[\\x21\\x23-\\x7e]{1,128}\"");
    private static final Set<String> FORMATS = Set.of("mkv","webm","mp4","m4v","m4a","mp3","wav");
    private static final Set<String> MIME = Set.of("video/x-matroska","video/webm","video/mp4","audio/mp4","audio/mpeg","audio/wav","audio/x-wav");
    private static final Set<String> RESERVED = Set.of("range","host","proxy-authorization","proxy-connection","connection",
            "upgrade","content-length","transfer-encoding","accept-encoding","if-match","if-range","if-none-match",
            "if-modified-since","if-unmodified-since");

    private final MediaItem exact;
    private final HttpUrl url;
    private final Map<String,String> headers;
    private final PlaybackNetworkScope scope;
    private final Call.Factory installed, authenticated;
    private final BooleanSupplier current;
    private final AtomicBoolean retired = new AtomicBoolean(), tested = new AtomicBoolean(), admitted = new AtomicBoolean();
    private final AtomicReference<Call> probe = new AtomicReference<>();
    private final AtomicReference<MpvProgressiveInput> input = new AtomicReference<>();
    private volatile Receipt receipt;

    private record Receipt(HttpUrl effectiveUrl, long extent, String tag) {}
    private record Range(long first,long last,long extent) {}

    static MpvScopedResumeInput reserve(MediaItem item, Call.Factory installed, BooleanSupplier current,
                                        BiFunction<Call.Factory,Auth.Context,Call.Factory> attachAuth) throws IOException {
        Objects.requireNonNull(current);
        var lc = item == null ? null : item.localConfiguration;
        if (lc == null || !(lc.tag instanceof PlaybackNetworkScope scope) || scope.calls() != installed
                || !current.getAsBoolean() || lc.drmConfiguration != null || lc.adsConfiguration != null
                || !lc.subtitleConfigurations.isEmpty() || !lc.streamKeys.isEmpty()
                || !item.clippingConfiguration.equals(MediaItem.ClippingConfiguration.UNSET)
                || !lc.uri.equals(item.requestMetadata.mediaUri) || OpticalPlaybackAdmission.optical(item,false))
            throw unavailable();
        // Exact existing TvPlaybackPipe client shape: neither a generic DataSource.Factory nor an
        // unverified Call.Factory. The actual owned interceptor consumes the exact-request tag.
        if (!(installed instanceof OkHttpClient client) || client.followRedirects() || client.followSslRedirects()
                || client.cache() != null || client.interceptors().size() != 1 || !(client.interceptors().get(0) instanceof ScopedHttpRequests))
            throw unavailable();
        var url = HttpUrl.parse(lc.uri.toString());
        var raw = lc.uri.getLastPathSegment();
        int dot = raw == null ? -1 : raw.lastIndexOf('.');
        if (!safe(url) || dot < 0 || !FORMATS.contains(raw.substring(dot+1).toLowerCase(Locale.ROOT)) ||
                (lc.mimeType != null && !MIME.contains(lc.mimeType.toLowerCase(Locale.ROOT)))) throw unavailable();
        try {
            Map<String,String> headers = new LinkedHashMap<>();
            var bundle = item.requestMetadata.extras;
            if (bundle != null) for (String k : bundle.keySet()) {
                String v = bundle.getString(k);
                if (v == null || RESERVED.contains(k.toLowerCase(Locale.ROOT))) throw unavailable();
                headers.put(k,v);
            }
            return new MpvScopedResumeInput(item,url,scope,installed,Map.copyOf(headers),current,
                    Objects.requireNonNull(attachAuth.apply(installed,scope.auth())));
        } catch (RuntimeException refused) {
            throw unavailable();
        }
    }

    private MpvScopedResumeInput(MediaItem item,HttpUrl url,PlaybackNetworkScope scope,Call.Factory installed,
                                 Map<String,String> headers,BooleanSupplier current,Call.Factory authenticated) {
        this.exact=item;this.url=url;this.scope=scope;this.installed=installed;this.headers=headers;
        this.current=current;this.authenticated=authenticated;
    }

    /** Opaque identity check for a future App-owned precommit window; no scope is inferred from a URL. */
    boolean isFor(MediaItem item, Call.Factory client){return live()&&item==exact&&client==installed;}
    boolean retainsPreparedSource(){
        var lease=input.get();
        return live()&&lease!=null&&lease.stillOwned();
    }

    private boolean live(){return !retired.get() && current.getAsBoolean();}
    private void ensureLive()throws IOException { if (!live()) throw new InterruptedIOException("Media input retired"); }

    /** Own worker only. Reads one byte from the existing installed scope, never returns a naked guessed length. */
    void discover() throws IOException {
        ensureLive();
        if (!tested.compareAndSet(false,true)) throw unavailable();
        Call active = null;
        try {
            var draft = new Request.Builder().url(url);
            headers.forEach(draft::header);
            var requested = exact(draft.get().header("Range","bytes=0-0").build(),null);
            active = authorized(requested,null);
            active.timeout().timeout(4,TimeUnit.SECONDS); // bounded metadata operation only, not player transport
            probe.set(active);
            if (!live()) { active.cancel(); ensureLive(); }
            try (var reply = active.execute()) {
                ensureLive();
                var found = validate(reply,active.request().url(),0,0,0,null);
                if (reply.body() == null || reply.body().byteStream().read() < 0) throw unavailable();
                ensureLive();
                receipt = new Receipt(active.request().url(),found.extent(),one(reply,"ETag"));
            }
        } catch (IOException | RuntimeException error) {
            ensureLive();
            throw unavailable();
        } finally {
            if (active != null) probe.compareAndSet(active,null);
        }
    }

    /** Exact original MediaItem; the actual bytes remain owner-scoped and validator-bound after this lease. */
    MpvProgressiveInput handoff(MediaItem item) throws IOException {
        return handoffWithOwner(item, this::live);
    }

    MpvProgressiveInput handoffWithin(MediaItem item, BooleanSupplier groupOwner) throws IOException {
        if (groupOwner != current) throw unavailable();
        return handoffWithOwner(item, groupOwner);
    }

    private MpvProgressiveInput handoffWithOwner(MediaItem item, BooleanSupplier ownerForNative) throws IOException {
        ensureLive();
        var proof = receipt;
        if (item != exact || proof == null || !admitted.compareAndSet(false,true)) throw unavailable();
        var base = new DataSpec.Builder().setUri(url.toString()).setLength(proof.extent())
                .setHttpRequestHeaders(headers).build();
        var progressive = MpvOwnerHttpInput.prepare(scope,installed,base,ownerForNative,true,
                (factory,auth) -> request -> {
                    try {
                        ensureLive();
                        if (!requestedWithOriginalAddress(request)) throw unavailable();
                        var span = span(request);
                        var bound = authorized(exact(request,proof.tag()),proof.effectiveUrl());
                        return new BoundCall(bound,proof,span);
                    } catch(IOException refused){
                        throw new IllegalStateException("Media input unavailable");
                    }
                });
        input.set(progressive);
        if (!live()) { progressive.cancel(); ensureLive(); }
        return progressive;
    }

    private boolean requestedWithOriginalAddress(Request r){return url.equals(r.url())&&"GET".equals(r.method())&&r.body()==null;}

    private Call authorized(Request r,HttpUrl expected) throws IOException {
        Call c = Objects.requireNonNull(authenticated.newCall(r));
        var effective = c.request();
        if (!safe(effective.url()) || !sameOrigin(url,effective.url())
               || (expected != null && !expected.equals(effective.url()))
               || effective.tag(ScopedHttpRequests.ExactRepresentation.class) != ScopedHttpRequests.ExactRepresentation.REQUIRED
               || !Objects.equals(r.header("Range"),effective.header("Range"))
               || !Objects.equals(r.header("If-Match"),effective.header("If-Match"))
               || !"identity".equals(effective.header("Accept-Encoding"))) {
            c.cancel();throw unavailable();
        }
        return c;
    }

    private static Request exact(Request r,String tag){
        var b=r.newBuilder().tag(ScopedHttpRequests.ExactRepresentation.class,ScopedHttpRequests.ExactRepresentation.REQUIRED)
                .header("Accept-Encoding","identity").header("Cache-Control","no-cache");
        if(tag!=null)b.header("If-Match",tag);
        return b.build();
    }

    private final class BoundCall implements Call {
        private final Call actual;
        private final Receipt proof;
        private final Range wanted;
        BoundCall(Call actual, Receipt proof, Range wanted){this.actual=actual;this.proof=proof;this.wanted=wanted;}
        private Response checked(Response reply)throws IOException{
            try{
                ensureLive();
                validate(reply,proof.effectiveUrl(),wanted.first(),wanted.last(),proof.extent(),proof.tag());
                ensureLive();
                return reply;
            }catch(IOException | RuntimeException refused){
                reply.close();
                ensureLive();
                throw unavailable();
            }
        }
        @Override public Request request(){return actual.request();}
        @Override public Response execute()throws IOException{ ensureLive();return checked(actual.execute()); }
        @Override public void enqueue(Callback callback){
            actual.enqueue(new Callback(){
                @Override public void onFailure(Call c,IOException e){callback.onFailure(BoundCall.this,unavailable());}
                @Override public void onResponse(Call c,Response response)throws IOException{
                    final Response safe;
                    try{ safe=checked(response); }
                    catch(IOException bad){callback.onFailure(BoundCall.this,bad);return;}
                    callback.onResponse(BoundCall.this,safe);
                }
            });
        }
        @Override public void cancel(){actual.cancel();}
        @Override public boolean isExecuted(){return actual.isExecuted();}
        @Override public boolean isCanceled(){return actual.isCanceled();}
        @Override public Timeout timeout(){return actual.timeout();}
        @Override public void addEventListener(okhttp3.EventListener value){actual.addEventListener(value);}
        @Override public <T> T tag(kotlin.reflect.KClass<T> key){return actual.tag(key);}
        @Override public <T> T tag(Class<? extends T> key){return actual.tag(key);}
        @Override public <T> T tag(kotlin.reflect.KClass<T> key,kotlin.jvm.functions.Function0<? extends T> toAdd){
            return actual.tag(key,toAdd);
        }
        @Override public <T> T tag(Class<T> key,kotlin.jvm.functions.Function0<? extends T> toAdd){
            return actual.tag(key,toAdd);
        }
        @Override public Call clone(){return new BoundCall(actual.clone(),proof,wanted);}
    }

    @Override public void close(){
        if (!retired.compareAndSet(false,true)) return;
        Call pending=probe.get();if(pending!=null)pending.cancel();
        MpvProgressiveInput owned=input.get();if(owned!=null)owned.cancel();
    }

    private static Range span(Request request)throws IOException {
        String raw=request.header("Range");
        if(raw==null)throw unavailable();
        var range=RANGE.matcher(raw);
        if(!range.matches())throw unavailable();
        try {
            long first=Long.parseLong(range.group(1)),last=Long.parseLong(range.group(2));
            if(first>last)throw unavailable();
            return new Range(first,last,0);
        }catch(NumberFormatException invalid){throw unavailable();}
    }

    private static Range validate(Response reply,HttpUrl effective,long first,long last,long extent,String tag)throws IOException{
        if (reply.code()!=206 || reply.priorResponse()!=null || !effective.equals(reply.request().url())
                || reply.request().tag(ScopedHttpRequests.ExactRepresentation.class)!=ScopedHttpRequests.ExactRepresentation.REQUIRED)
            throw unavailable();
        String etag=one(reply,"ETag");
        String content=one(reply,"Content-Range");
        String type=one(reply,"Content-Encoding");
        if(etag==null || !STRONG_TAG.matcher(etag).matches() || (tag!=null&&!tag.equals(etag)) ||
                content==null || content.length()>100 || (type!=null&&!"identity".equalsIgnoreCase(type)))throw unavailable();
        var match=CONTENT_RANGE.matcher(content);
        if(!match.matches())throw unavailable();
        try{
            long a=Long.parseLong(match.group(1)),b=Long.parseLong(match.group(2)),size=Long.parseLong(match.group(3));
            if(a!=first||b!=last||a>b||size<=b||(extent>0&&size!=extent))throw unavailable();
            String length=one(reply,"Content-Length");
            if((extent==0&&length==null)||(length!=null&&(!length.matches("[0-9]{1,19}")||Long.parseLong(length)!=b-a+1)))
                throw unavailable();
            return new Range(a,b,size);
        }catch(NumberFormatException invalid){throw unavailable();}
    }

    private static String one(Response reply,String name)throws IOException{
        var values=reply.headers(name);
        if(values.size()>1)throw unavailable();
        return values.isEmpty()?null:values.get(0);
    }
    private static boolean safe(HttpUrl url){
        return url!=null&&url.encodedUsername().isEmpty()&&url.encodedPassword().isEmpty()&&url.fragment()==null
                &&RemoteMediaAddress.isPublicTarget(url.host());
    }
    private static boolean sameOrigin(HttpUrl a,HttpUrl b){return a.scheme().equals(b.scheme())&&a.host().equals(b.host())&&a.port()==b.port();}
    private static IOException unavailable(){return new IOException("Media input unavailable");}
}
