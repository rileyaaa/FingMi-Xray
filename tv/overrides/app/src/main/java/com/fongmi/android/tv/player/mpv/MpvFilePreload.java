// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player.mpv;

import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.source.preload.TvPreCacheHelper;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.player.exo.ExoMediaSourceFactory;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.player.media.PlaySpec;
import com.fongmi.android.tv.player.media.PlaybackCacheKey;
import com.fongmi.android.tv.setting.PreloadSetting;
import java.io.IOException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Direct-source next-item byte preload only; no native playlist/decoder handoff claim. */
final class MpvFilePreload implements AutoCloseable {
    private final Player player;
    private final ExecutorService pool=Executors.newSingleThreadExecutor();
    private TvPreCacheHelper helper;
    private MediaItem item;
    private long startMs;
    private boolean closed;

    MpvFilePreload(Player player){this.player=player;}

    boolean start(PlaySpec spec,long start,Runnable failed){
        clear();
        if(closed||!PreloadSetting.isEnabled()||spec.getScopedCalls()!=null||spec.getSabr()!=null
                ||spec.getDrm()!=null||!spec.getSegments(spec.getUri()).isEmpty())return false;
        String scheme=spec.getUri().getScheme();
        if(!"http".equalsIgnoreCase(scheme)&&!"https".equalsIgnoreCase(scheme))return false;
        MediaItem request=MediaItemFactory.from(spec);
        if(androidx.media3.exoplayer.iso.IsoDiscPreparation.isIso(request))return false;
        item=request;startMs=Math.max(0,start);
        helper=new TvPreCacheHelper.Factory(ExoMediaSourceFactory.getCache(),
                ExoMediaSourceFactory.createUpstreamDataSourceFactory(spec.getHeaders(),spec.getAuth()),
                new DefaultRenderersFactory(App.get()),player.getApplicationLooper())
                .setCacheKeyFactory(PlaybackCacheKey.create(spec.getHeaders(),spec.getAuth()))
                .setTrackSelectionParameters(player.getTrackSelectionParameters())
                .setDownloadExecutor(pool).setListener(new TvPreCacheHelper.Listener(){
                    private void failure(MediaItem who){
                        if(closed||item!=request||who!=request)return;
                        clear();failed.run();
                    }
                    @Override public void onPrepareError(MediaItem who,IOException error){failure(who);}
                    @Override public void onDownloadError(MediaItem who,IOException error){failure(who);}
                }).create(request);
        helper.preCache(startMs,PreloadSetting.getDurationMs());
        return true;
    }

    boolean updateStart(long next){
        if(helper==null||next<0)return false;
        startMs=next;helper.preCache(startMs,PreloadSetting.getDurationMs());return true;
    }

    void clear(){
        item=null;
        TvPreCacheHelper previous=helper;helper=null;
        if(previous!=null)previous.release(false);
    }
    @Override public void close(){
        if(closed)return;closed=true;clear();
        new android.os.Handler(player.getApplicationLooper()).post(pool::shutdown);
    }
}
