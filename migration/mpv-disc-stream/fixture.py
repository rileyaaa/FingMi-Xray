# SPDX-License-Identifier: GPL-3.0-only
# Isolated host APIs for full production Java source compilation.
import hashlib
from pathlib import Path
import runpy

MPV='androidx/media3/mpvplayer/'

def stubs(here):
    old=here.parent/'mpv-surface-attachment/local-contract.py'
    raw=old.read_bytes()
    assert hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()=='f6a6cd8ab3b9364f10f0105a0787f43781a91617'
    s=runpy.run_path(str(old))['JAVA_STUBS'].copy()
    del s[MPV+'nativebridge/MpvFileEventOwner.java']
    s['androidx/media3/common/util/UnstableApi.java']='public @interface UnstableApi {}'
    s['androidx/annotation/RestrictTo.java']='public @interface RestrictTo {Scope value(); enum Scope {LIBRARY_GROUP}}'
    s['android/net/Uri.java']='''public final class Uri {
 private final String raw; private final java.net.URI uri;
 private Uri(String raw){this.raw=raw;uri=java.net.URI.create(raw);}
 public static Uri parse(String s){return new Uri(s);}public String getScheme(){return uri.getScheme();}
 public boolean isHierarchical(){return !uri.isOpaque();}public String getEncodedPath(){return uri.getRawPath();}
 @Override public String toString(){return raw;}
}'''
    s['android/text/TextUtils.java']='''public class TextUtils {public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}public static String join(CharSequence d,Iterable<?> values){StringBuilder b=new StringBuilder();for(Object o:values){if(b.length()>0)b.append(d);b.append(o);}return b.toString();}}'''
    s['androidx/media3/common/C.java']='public final class C {public static final int RESULT_END_OF_INPUT=-1,SELECTION_FLAG_DEFAULT=1,SELECTION_FLAG_FORCED=2;public @interface SelectionFlags {}}'
    s['androidx/media3/common/MediaItem.java']='''public final class MediaItem {
 public final LocalConfiguration localConfiguration;
 public MediaItem(android.net.Uri uri,String mime,boolean drm){localConfiguration=new LocalConfiguration(uri,mime,drm);}
 public static final class LocalConfiguration {public final android.net.Uri uri;public final String mimeType;public final Object drmConfiguration;LocalConfiguration(android.net.Uri uri,String mime,boolean drm){this.uri=uri;mimeType=mime;drmConfiguration=drm?new Object():null;}}
 public static final class SubtitleConfiguration{public int selectionFlags;public String label,language;public android.net.Uri uri;}
}'''
    s['androidx/media3/common/PlaybackException.java']='public class PlaybackException extends Exception {private static final long serialVersionUID=1L;public static final int ERROR_CODE_BAD_VALUE=1;}'
    s['androidx/media3/common/util/Util.java']='public class Util {public static byte[] getUtf8Bytes(String s){return s.getBytes(java.nio.charset.StandardCharsets.UTF_8);}}'
    s['androidx/media3/datasource/DataSource.java']='''public interface DataSource {
 long open(DataSpec spec)throws java.io.IOException;int read(byte[] data,int offset,int count)throws java.io.IOException;void close()throws java.io.IOException;
 interface Factory {DataSource createDataSource();}
}'''
    s['androidx/media3/datasource/DataSpec.java']='''public final class DataSpec {
 public final android.net.Uri uri;public final long position,length;
 private DataSpec(android.net.Uri u,long p,long l){uri=u;position=p;length=l;}
 public static final class Builder {private android.net.Uri uri;private long pos,len=-1;public Builder setUri(android.net.Uri u){uri=u;return this;}public Builder setPosition(long p){pos=p;return this;}public Builder setLength(long l){len=l;return this;}public DataSpec build(){return new DataSpec(uri,pos,len);}}
}'''
    s['androidx/media3/datasource/cache/Cache.java']='public interface Cache {}'
    s['androidx/media3/datasource/cache/CacheDataSource.java']='''import androidx.media3.datasource.*;
public final class CacheDataSource {public static final class Factory implements DataSource.Factory {
 public final Cache cache=new Cache(){};public final DataSource.Factory upstream;public int ordinary,ranges;public final java.util.List<String> keys=new java.util.ArrayList<>();
 public Factory(DataSource.Factory f){upstream=f;}public Cache getCache(){return cache;}public DataSource createDataSource(){ordinary++;return upstream.createDataSource();}
 public DataSource createDataSourceForIsoRanges(java.util.function.Function<DataSpec,String> key){ranges++;DataSource d=upstream.createDataSource();return new DataSource(){public long open(DataSpec s)throws java.io.IOException{keys.add(key.apply(s));return d.open(s);}public int read(byte[] b,int o,int n)throws java.io.IOException{return d.read(b,o,n);}public void close()throws java.io.IOException{d.close();}};}
}}'''
    s[MPV+'audio/MpvAudioFocusManager.java']='public class MpvAudioFocusManager {public void requestForPlayback(){}}'
    s[MPV+'audio/MpvAudioFilterCommand.java']='public class MpvAudioFilterCommand {public String getLabel(){return "";}public String getCommand(){return "";}public String getArgument(){return "";}public String getTarget(){return "";}}'
    s[MPV+'core/MpvPlaybackState.java']='public class MpvPlaybackState {public void startLoading(long a,long b,long c){}public void clearPendingSeek(){}}'
    s[MPV+'nativebridge/MpvPlaybackErrorFactory.java']='public class MpvPlaybackErrorFactory {public androidx.media3.common.PlaybackException create(String s,Object e,int n){return new androidx.media3.common.PlaybackException();}public androidx.media3.common.PlaybackException createLoadFailure(android.net.Uri u){return new androidx.media3.common.PlaybackException();}}'
    s[MPV+'nativebridge/MpvConstants.java']='''public final class MpvConstants {public static final String OPT_FORCE_WINDOW="force-window",PROP_ANDROID_SURFACE_SIZE="android-surface-size",VALUE_YES="yes",CMD_AUDIO_FILTER="af",CMD_AUDIO_FILTER_COMMAND="af-command",CMD_LOAD_FILE="loadfile",CMD_SCRIPT_BINDING="script-binding",CMD_STOP="stop",CMD_SUB_ADD="sub-add",FILTER_OPERATION_ADD="add",FILTER_OPERATION_REMOVE="remove",PROP_TIME_POS="time-pos",STATS_GENERAL_PAGE_TOGGLE="stats",VALUE_AUTO="auto",VALUE_CACHED="cached",VALUE_REPLACE="replace";}'''
    s[MPV+'media/MpvSubtitleController.java']='public class MpvSubtitleController {public void resetFor(androidx.media3.common.MediaItem item){}}'
    s[MPV+'media/MpvMediaItems.java']='''final class MpvMediaItems {static android.net.Uri getUri(androidx.media3.common.MediaItem i){return i.localConfiguration.uri;}static boolean isIsoMimeType(androidx.media3.common.MediaItem i){return "video/x-iso".equals(i.localConfiguration.mimeType);}}'''
    s[MPV+'media/MpvLoadOptions.java']='''final class MpvLoadOptions {private final java.util.List<String> opts;MpvLoadOptions(java.util.List<String> opts){this.opts=opts;}long sourceStartPositionMs(){return 0;}long sourceEndPositionMs(){return Long.MIN_VALUE;}java.util.List<String> perFileOptions(){return opts;}}'''
    s[MPV+'media/MpvLoadOptionsFactory.java']='''final class MpvLoadOptionsFactory {private final MpvMediaLoader.PerFileOptionsProvider provider;MpvLoadOptionsFactory(MpvMediaLoader.PerFileOptionsProvider p){provider=p;}MpvLoadOptions create(androidx.media3.common.MediaItem i,android.net.Uri u,long start){provider.add(u,i.localConfiguration.mimeType,new androidx.media3.mpvplayer.options.MpvPerFileOptions());return new MpvLoadOptions(java.util.Collections.singletonList("start="+start));}}'''
    p='is/xyz/mpv/MPVLib.java'
    s[p]=s[p].replace(' public static long surfaceId,commandId;', ''' public static final java.util.concurrent.ConcurrentHashMap<String,java.util.function.Supplier<Stream>> STREAMS=new java.util.concurrent.ConcurrentHashMap<>();
 public interface Stream {int read(java.nio.ByteBuffer target);long seek(long pos);long size();void cancel();void close();}
 public static void registerStream(String uri,java.util.function.Supplier<Stream> f){STREAMS.put(uri,f);}public static void unregisterStream(String uri){STREAMS.remove(uri);}public static Stream openStream(String uri){java.util.function.Supplier<Stream> f=STREAMS.get(uri);return f==null?null:f.get();}
 public static String[] lastLoad;public static int loadError;
 public static int enqueueVideoFrame(long id,long attach,long wid,long entry,long token,int w,int h){return 0;}
 public static int enqueueVideoGeometryFrame(long id,long attach,long wid,long entry,long token,int w,int h,int vw,int vh,int l,int t,int r,int b,double aspect){return 0;}
 public static final class MpvEvent{public static final int MPV_EVENT_START_FILE=6,MPV_EVENT_END_FILE=7,MPV_EVENT_FILE_LOADED=8,MPV_EVENT_SEEK=20,MPV_EVENT_PLAYBACK_RESTART=21;}
 public static final class MpvEndFileReason{public static final int MPV_END_FILE_REASON_REDIRECT=2;}
 public static final class MpvFormat{public static final int MPV_FORMAT_STRING=1;}
 public static long surfaceId,commandId;''').replace('public static int enqueueCommandLongResult(long id,String key,String[] cmd){commandId=id;return 0;}','public static int enqueueCommandLongResult(long id,String key,String[] cmd){commandId=id;lastLoad=cmd.clone();int result=loadError;loadError=0;return result;}')
    return {p:'package '+p.rsplit('/',1)[0].replace('/','.')+';\n'+v+'\n' for p,v in s.items()}
