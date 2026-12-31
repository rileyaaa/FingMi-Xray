package com.fingmi593.tv;

import android.net.Uri;
import android.os.Bundle;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaSegment;
import com.fongmi.android.tv.player.media.ConcatenatingUrl;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import java.util.function.BiFunction;
import okhttp3.Call;
import okhttp3.HttpUrl;

/** Private preparation only. Nothing here selects MPV, modifies Exo, or issues loadfile. */
final class MpvScopedEdlPreparation implements AutoCloseable {
    private static final long MAX_TOTAL_MS = (1L << 42) - 1;
    private record Part(MediaItem item,MpvScopedResumeInput reserve) {}
    record Prepared(MpvOwnedBridge.Edl group,long originalStartMs) {}

    private final AtomicBoolean retired = new AtomicBoolean();
    private final AtomicBoolean once = new AtomicBoolean();
    private final MediaItem original;
    private final Call.Factory installed;
    private final BooleanSupplier sourceCurrent;
    private final BooleanSupplier groupIdentity = this::live;
    private final List<Part> parts = new ArrayList<>();
    private final long[] durations;
    private final long originalStartMs;

    static MpvScopedEdlPreparation prepare(MediaItem item, Call.Factory installed, BooleanSupplier sourceCurrent,
                  BiFunction<Call.Factory,Auth.Context,Call.Factory> attachAuth, long originalStartMs) throws IOException {
        var lc=item==null?null:item.localConfiguration;
        if (lc==null || !(lc.tag instanceof PlaybackNetworkScope tag) || installed==null || tag.calls()!=installed ||
                sourceCurrent==null || !sourceCurrent.getAsBoolean() || !lc.uri.equals(item.requestMetadata.mediaUri) ||
                lc.drmConfiguration!=null || lc.adsConfiguration!=null || !lc.subtitleConfigurations.isEmpty() ||
                !lc.streamKeys.isEmpty() || !item.clippingConfiguration.equals(MediaItem.ClippingConfiguration.UNSET) ||
                OpticalPlaybackAdmission.optical(item,false)) throw unavailable();
        List<MediaSegment> segments;
        try { segments=ConcatenatingUrl.parse(lc.uri.toString(), Uri::parse); }
        catch (IllegalArgumentException malformed) { throw unavailable(); }
        if (segments.size()<2 || segments.size()>MpvOwnedBridge.Edl.MAX_PARTS) throw unavailable();
        long total=0;
        HttpUrl first=null;
        for (var part:segments) {
            var url=HttpUrl.parse(part.uri.toString());
            if (url==null || first!=null&&(!url.scheme().equals(first.scheme())||!url.host().equals(first.host())||url.port()!=first.port())
                    || part.durationMs<=0 || part.durationMs>MAX_TOTAL_MS-total) throw unavailable();
            if(first==null) first=url;
            total+=part.durationMs;
        }
        if (originalStartMs!=C.TIME_UNSET && (originalStartMs<0 || originalStartMs>=total)) throw unavailable();
        var state=new MpvScopedEdlPreparation(item,installed,sourceCurrent,new long[segments.size()],originalStartMs);
        try {
            var metadata=item.requestMetadata;
            // Freeze once: each child receives exactly this snapshot, never per-part external credentials.
            var extras=metadata.extras==null?null:new Bundle(metadata.extras);
            for (int i=0;i<segments.size();i++) {
                var one=segments.get(i);
                var childUri=one.uri;
                var child=item.buildUpon().setUri(childUri).setRequestMetadata(
                    metadata.buildUpon().setMediaUri(childUri).setExtras(extras).build()).build();
                var p=MpvScopedResumeInput.reserve(child,installed,state.groupIdentity,attachAuth);
                state.parts.add(new Part(child,p));
                state.durations[i]=one.durationMs;
            }
            if(!state.live())throw unavailable();
            return state;
        } catch(IOException|RuntimeException failed) {
            state.close();
            throw unavailable();
        }
    }

    private MpvScopedEdlPreparation(MediaItem original,Call.Factory installed,BooleanSupplier sourceCurrent,
                                    long[] durations,long originalStartMs) {
        this.original=original; this.installed=installed;this.sourceCurrent=sourceCurrent;
        this.durations=durations;this.originalStartMs=originalStartMs;
    }
    boolean live(){return !retired.get()&&sourceCurrent.getAsBoolean();}

    /** Same exact item/factory and live lifetime. No playable group is returned until every proof succeeds. */
    Prepared probeAll(MediaItem item,Call.Factory client) throws IOException {
        if (item!=original || client!=installed || !live() ||
                !once.compareAndSet(false,true)) throw unavailable();
        try {
            for (var one:parts) one.reserve().discover();
            var sources=new MpvProgressiveInput[parts.size()];
            for (int i=0;i<sources.length;i++) {
                var one=parts.get(i);
                sources[i]=one.reserve().handoffWithin(one.item(),groupIdentity);
            }
            var result=new MpvOwnedBridge.Edl(sources,durations,groupIdentity);
            if(!live())throw unavailable();
            return new Prepared(result,originalStartMs);
        }catch(IOException|RuntimeException failed){
            close(); throw unavailable();
        }
    }
    @Override public void close(){
        if(!retired.compareAndSet(false,true))return;
        // Preparation builds parts before publishing the object. The array is thereafter immutable.
        for(var part:parts) part.reserve().close();
    }
    private static IOException unavailable(){return new IOException("Media input unavailable");}
}
