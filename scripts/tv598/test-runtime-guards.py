#!/usr/bin/env python3
"""Run exact timeout/cache policy sources with inert player/clock/cache boundaries."""
from pathlib import Path
import subprocess, tempfile

ROOT=Path(__file__).resolve().parents[2]
DOUBLES={
"androidx/media3/common/C.java": "package androidx.media3.common; public final class C { public static final int LENGTH_UNSET=-1; }",
"androidx/media3/common/MediaItem.java": "package androidx.media3.common; public final class MediaItem {}",
"androidx/media3/common/util/UnstableApi.java": "package androidx.media3.common.util; public @interface UnstableApi {}",
"androidx/media3/common/util/Clock.java": "package androidx.media3.common.util; public interface Clock { long elapsedRealtime(); HandlerWrapper createHandler(Object looper,Object callback); }",
"androidx/media3/common/util/HandlerWrapper.java": "package androidx.media3.common.util; public interface HandlerWrapper { void removeCallbacks(Runnable r); boolean postDelayed(Runnable r,long delay); }",
"androidx/media3/common/Player.java": """package androidx.media3.common;
public interface Player {
 int STATE_IDLE=1,STATE_BUFFERING=2,STATE_READY=3,STATE_ENDED=4,COMMAND_GET_CURRENT_MEDIA_ITEM=5,PLAYBACK_SUPPRESSION_REASON_NONE=0;
 interface Listener {default void onEvents(Player p,Events e){}} final class Events {}
 boolean isCommandAvailable(int command);MediaItem getCurrentMediaItem();int getCurrentMediaItemIndex();
 int getPlaybackState();Object getPlayerError();Object getApplicationLooper();boolean getPlayWhenReady();
 int getPlaybackSuppressionReason();long getContentPosition();long getContentBufferedPosition();
 void addListener(Listener l);void removeListener(Listener l);
}""",
"androidx/media3/datasource/cache/Cache.java": "package androidx.media3.datasource.cache; public interface Cache {void removeSpan(CacheSpan span);}",
"androidx/media3/datasource/cache/CacheSpan.java": """package androidx.media3.datasource.cache;
public final class CacheSpan implements Comparable<CacheSpan>{
 public final String key;public final long length,lastTouchTimestamp;
 public CacheSpan(String key,long length,long time){this.key=key;this.length=length;lastTouchTimestamp=time;}
 public int compareTo(CacheSpan o){return key.compareTo(o.key);}
}""",
"androidx/media3/datasource/cache/CacheEvictor.java": """package androidx.media3.datasource.cache;
public interface CacheEvictor {
boolean requiresCacheSpanTouches();void onCacheInitialized();void onStartFile(Cache c,String key,long pos,long len);
void onSpanAdded(Cache c,CacheSpan s);void onSpanRemoved(Cache c,CacheSpan s);void onSpanTouched(Cache c,CacheSpan old,CacheSpan next);
}""",
}
with tempfile.TemporaryDirectory(prefix="tv598-runtime-") as temp:
    work=Path(temp)
    for name,text in DOUBLES.items():
        p=work/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
    harness=work/"RuntimeGuardsContract.java"
    harness.write_text((ROOT/"scripts/tv598/RuntimeGuardsContract.java.in").read_text())
    source=ROOT/"tv/overrides/app/src/main/java/androidx/media3"
    files=[*work.rglob("*.java"),source/"common/PlaybackRebufferTimeout.java",source/"common/PlaybackPreparationTimeout.java",source/"datasource/cache/TvCacheEvictor.java"]
    subprocess.run(["javac","--release","17","-d",str(work/"classes"),*[str(x) for x in files]],check=True)
    subprocess.run(["java","-cp",str(work/"classes"),"RuntimeGuardsContract"],check=True)
