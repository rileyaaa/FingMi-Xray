#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Test real candidate Java policy and selector with explicit JVM boundary fixtures."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

STUBS = {
    'android/content/Context.java': 'package android.content; public class Context {}',
    'android/os/Looper.java': 'package android.os; public class Looper { private static final Looper L = new Looper(); public static Looper myLooper(){return L;} }',
    'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
    'androidx/media3/common/util/UnstableApi.java': 'package androidx.media3.common.util; public @interface UnstableApi {}',
    'androidx/media3/common/C.java': '''package androidx.media3.common; public class C {
      public @interface TrackType {} public @interface FormatSupport {} public @interface DecodeMode {}
      public static final int TRACK_TYPE_AUDIO=1, TRACK_TYPE_VIDEO=2, TRACK_TYPE_TEXT=3,
          FORMAT_HANDLED=4, FORMAT_EXCEEDS_CAPABILITIES=3, FORMAT_UNSUPPORTED_DRM=2,
          DECODE_HARDWARE=1, DECODE_SOFTWARE=0; }''',
    'androidx/media3/common/Format.java': '''package androidx.media3.common; public class Format {
      String mime; public static class Builder { Format f=new Format(); public Builder setSampleMimeType(String m){f.mime=m;return this;} public Format build(){return f;} } }''',
    'androidx/media3/common/TrackGroup.java': '''package androidx.media3.common; public class TrackGroup {
      public final int type; public TrackGroup(String id, Format f){type=f.mime.startsWith("audio/")?1:f.mime.startsWith("video/")?2:3;} }''',
    'androidx/media3/common/TrackSelectionParameters.java': 'package androidx.media3.common; public class TrackSelectionParameters {}',
    'androidx/media3/common/Player.java': 'package androidx.media3.common; public interface Player {int STATE_IDLE=1, STATE_READY=3, STATE_ENDED=4;}',
    'androidx/media3/exoplayer/Renderer.java': 'package androidx.media3.exoplayer; public interface Renderer {}',
    'androidx/media3/exoplayer/RendererCapabilities.java': 'package androidx.media3.exoplayer; public interface RendererCapabilities {String getName(); int getTrackType();}',
    'androidx/media3/exoplayer/ExoPlayer.java': '''package androidx.media3.exoplayer; public interface ExoPlayer extends androidx.media3.common.Player {
      android.os.Looper getApplicationLooper(); int getPlaybackState(); int getRendererCount(); int getRendererType(int i); Renderer getRenderer(int i); }''',
    'androidx/media3/exoplayer/mediacodec/MediaCodecInfo.java': '''package androidx.media3.exoplayer.mediacodec; public class MediaCodecInfo {
      public boolean hardwareAccelerated, softwareOnly; public static MediaCodecInfo newInstance(String n,String m,String c,Object caps,boolean hw,boolean sw,boolean v,boolean a,boolean s){MediaCodecInfo i=new MediaCodecInfo();i.hardwareAccelerated=hw;i.softwareOnly=sw;return i;} }''',
    'androidx/media3/exoplayer/mediacodec/MediaCodecUtil.java': 'package androidx.media3.exoplayer.mediacodec; public class MediaCodecUtil {public static class DecoderQueryException extends Exception {}}',
    'androidx/media3/exoplayer/mediacodec/MediaCodecSelector.java': '''package androidx.media3.exoplayer.mediacodec; public interface MediaCodecSelector {
      java.util.List<MediaCodecInfo> getDecoderInfos(String m,boolean s,boolean t) throws MediaCodecUtil.DecoderQueryException; }''',
    'androidx/media3/exoplayer/upstream/BandwidthMeter.java': 'package androidx.media3.exoplayer.upstream; public interface BandwidthMeter {BandwidthMeter NO_OP=new BandwidthMeter(){};}',
    'androidx/media3/exoplayer/trackselection/ExoTrackSelection.java': 'package androidx.media3.exoplayer.trackselection; public interface ExoTrackSelection {interface Factory {}}',
    'androidx/media3/exoplayer/trackselection/TrackSelector.java': '''package androidx.media3.exoplayer.trackselection;
      import androidx.media3.common.TrackSelectionParameters; import androidx.media3.exoplayer.Renderer; import androidx.media3.exoplayer.upstream.BandwidthMeter;
      public class TrackSelector { public interface InvalidationListener {void onTrackSelectionsInvalidated(TrackSelectionParameters p); default void onRendererCapabilitiesChanged(Renderer r){} }
      private InvalidationListener listener; public void init(InvalidationListener l,BandwidthMeter b){listener=l;} public void release(){listener=null;}
      protected final void invalidate(TrackSelectionParameters p){if(listener!=null)listener.onTrackSelectionsInvalidated(p);}
      protected final void invalidateForRendererCapabilitiesChange(Renderer r){if(listener!=null)listener.onRendererCapabilitiesChanged(r);} }''',
    'androidx/media3/exoplayer/trackselection/DefaultTrackSelector.java': '''package androidx.media3.exoplayer.trackselection;
      import android.content.Context; import androidx.media3.common.*; import androidx.media3.exoplayer.RendererCapabilities;
      public class DefaultTrackSelector extends TrackSelector {
      public DefaultTrackSelector(Context c){} public DefaultTrackSelector(Context c,ExoTrackSelection.Factory f){} public DefaultTrackSelector(Context c,TrackSelectionParameters p){} public DefaultTrackSelector(TrackSelectionParameters p,ExoTrackSelection.Factory f){} public DefaultTrackSelector(Context c,TrackSelectionParameters p,ExoTrackSelection.Factory f){}
      protected boolean isRendererAllowed(RendererCapabilities c,TrackGroup g){return true;} protected boolean isPreferredRenderer(RendererCapabilities c,TrackGroup g,int s){return false;} }''',
    'Main.java': '''public class Main {public static void main(String[] args) throws Exception {
      System.out.println("PASS_EXO_DECODER_LOCAL_BOUNDARY " + androidx.media3.exoplayer.trackselection.DecoderContract.run(new android.content.Context()));}}''',
}
EXO = 'androidx/media3/exoplayer/'


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def run(common, selector, base):
    source = { 'androidx/media3/common/DecoderMode.java': (common, '3422b3d57144be00e2d592ebbe99d046d861198f'),
               EXO+'trackselection/DecodeTrackSelector.java': (selector, 'da22373a70ef46a94ea1c4a11116f836358499ed'),
               EXO+'DecoderMode.java': (base/'DecoderMode.java', 'f32dce99be63eeca19a1b7bdc11289de8323c63f'),
               EXO+'DecoderManager.java': (base/'DecoderManager.java', 'b91f1f8f5ee893992ab2c9ae5f695f48936dcd08'),
               EXO+'trackselection/DecoderContract.java': (base/'DecoderContract.java', '358819159aa1f9bef400780885313fb0f8e1bcd3') }
    originals = {}
    for name,(path,expected) in source.items():
        raw = path.read_bytes()
        if blob(raw) != expected: raise RuntimeError('source drift: '+str(path))
        originals[name] = raw.decode()
    mutants = [
        (EXO+'DecoderMode.java','this == HARDWARE && hardwareAccelerated && !softwareOnly','this == HARDWARE', 'hardware only'),
        (EXO+'DecoderMode.java','this == FFMPEG ? ffmpeg : platform','this == FFMPEG ? platform : platform','strict FFmpeg renderer'),
        (EXO+'trackselection/DecodeTrackSelector.java','if (renderer != null) invalidateForRendererCapabilitiesChange(renderer);','if (renderer != null) { /* omitted */ }','actual renderer refresh requested'),
    ]
    for variant in [None, *mutants]:
        with tempfile.TemporaryDirectory(prefix='exo-decoder-jvm-') as tmp:
            root = Path(tmp); src = root/'src'; out = root/'classes'; out.mkdir()
            data = dict(originals)
            if variant:
                name,old,new,label=variant
                if data[name].count(old)!=1: raise RuntimeError('mutant anchor drift')
                data[name]=data[name].replace(old,new)
            for name,txt in {**STUBS,**data}.items():
                path=src/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(txt)
            subprocess.run(['javac','--release','8','-d',str(out),*map(str,sorted(src.rglob('*.java')))],check=True)
            p=subprocess.run(['java','-cp',str(out),'Main'],capture_output=True,text=True)
            if not variant:
                if p.returncode or 'PASS_EXO_DECODER_LOCAL_BOUNDARY ' not in p.stdout: raise RuntimeError(p.stdout+p.stderr)
                print(p.stdout.strip(),flush=True)
            else:
                if p.returncode==0 or ('AssertionError: '+label) not in p.stderr: raise RuntimeError('mutant not rejected: '+label+'\n'+p.stdout+p.stderr)
                print('PASS_NEGATIVE_CONTROL '+label,flush=True)


if __name__ == '__main__':
    if len(sys.argv)!=3: raise SystemExit('usage: local-contract.py <common enum source> <projected DecodeTrackSelector.java>')
    run(Path(sys.argv[1]),Path(sys.argv[2]),Path(__file__).resolve().parent)
