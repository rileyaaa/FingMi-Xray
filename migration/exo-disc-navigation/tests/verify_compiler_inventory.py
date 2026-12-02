#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile the actual two HDMV classes; dependency signatures are test-only.
Never load the compiled classes or run native/disc code.
"""
import hashlib
from pathlib import Path
import subprocess
import tempfile

P = 'androidx.media3.'
ISO = P+'exoplayer.source.iso.'
FIXTURES = {
 'android.net.Uri': 'public class Uri { public static Uri fromFile(java.io.File f) { throw new AssertionError(); } }',
 P+'common.C': 'public class C { public static final long TIME_UNSET = -9223372036854775807L; }',
 P+'common.MediaItem': 'public class MediaItem { public LocalConfiguration localConfiguration; public ClippingConfiguration clippingConfiguration; public static class LocalConfiguration { public android.net.Uri uri; public Object drmConfiguration, adsConfiguration, customCacheKey; public java.util.List<Object> streamKeys, subtitleConfigurations; } public static class ClippingConfiguration { public static final ClippingConfiguration UNSET = null; } }',
 P+'common.util.TimestampAdjuster': 'public class TimestampAdjuster { public TimestampAdjuster(long x) {} public long getTimestampOffsetUs() { throw new AssertionError(); } }',
 P+'common.util.UnstableApi': 'public @interface UnstableApi {}',
 P+'exoplayer.source.MediaPeriod': 'public interface MediaPeriod {}',
 P+'exoplayer.upstream.Allocator': 'public interface Allocator {}',
 P+'exoplayer.upstream.LoadErrorHandlingPolicy': 'public interface LoadErrorHandlingPolicy { class LoadErrorInfo {} }',
 P+'exoplayer.upstream.DefaultLoadErrorHandlingPolicy': 'public class DefaultLoadErrorHandlingPolicy implements LoadErrorHandlingPolicy { public long getRetryDelayMsFor(LoadErrorInfo info) { throw new AssertionError(); } }',
 P+'exoplayer.source.WrappingMediaSource': 'public class WrappingMediaSource { public WrappingMediaSource(ProgressiveMediaSource child) {} public static class MediaPeriodId {} public MediaPeriod createPeriod(MediaPeriodId i, androidx.media3.exoplayer.upstream.Allocator a,long p) { throw new AssertionError(); } public void releasePeriod(MediaPeriod p) { throw new AssertionError(); } protected void releaseSourceInternal() { throw new AssertionError(); } public boolean canUpdateMediaItem(androidx.media3.common.MediaItem i) { throw new AssertionError(); } public void updateMediaItem(androidx.media3.common.MediaItem i) { throw new AssertionError(); } public androidx.media3.common.MediaItem getMediaItem() { throw new AssertionError(); } }',
 P+'exoplayer.source.ProgressiveMediaSource': 'public class ProgressiveMediaSource { public static class Factory { public Factory(java.util.function.Supplier<androidx.media3.exoplayer.source.iso.HdmvNavigationDataSource> f, androidx.media3.extractor.ExtractorsFactory e) {} public Factory setLoadErrorHandlingPolicy(androidx.media3.exoplayer.upstream.LoadErrorHandlingPolicy p) { throw new AssertionError(); } public ProgressiveMediaSource createMediaSource(androidx.media3.common.MediaItem i) { throw new AssertionError(); } } }',
 P+'extractor.Extractor': 'public interface Extractor {}',
 P+'extractor.ExtractorsFactory': 'public interface ExtractorsFactory { Extractor[] createExtractors(); }',
 P+'extractor.text.DefaultSubtitleParserFactory': 'public class DefaultSubtitleParserFactory { public static DefaultSubtitleParserFactory createForExtraction() { throw new AssertionError(); } }',
 P+'extractor.ts.DefaultTsPayloadReaderFactory': 'public class DefaultTsPayloadReaderFactory { public DefaultTsPayloadReaderFactory(int flags) {} }',
 P+'extractor.ts.TsExtractor': 'public class TsExtractor implements androidx.media3.extractor.Extractor { public static final int MODE_SINGLE_PMT=1, DEFAULT_TIMESTAMP_SEARCH_BYTES=1; public TsExtractor(int mode,int flags,androidx.media3.extractor.text.DefaultSubtitleParserFactory f,androidx.media3.common.util.TimestampAdjuster t,DefaultTsPayloadReaderFactory r,int size) {} }',
 ISO+'HdmvNavigationSession': 'public class HdmvNavigationSession { public HdmvNavigationSession(java.io.File f) throws java.io.IOException {} public java.io.File getSource() { throw new AssertionError(); } public boolean isClosed() { throw new AssertionError(); } public void close() { throw new AssertionError(); } public void discardPresentation() throws java.io.IOException { throw new AssertionError(); } public boolean seekPlaylistTimeUs(long t) throws java.io.IOException { throw new AssertionError(); } public void invalidateMenuFrame() { throw new AssertionError(); } public static class ReadResult { public int event, parameter, bytes; public boolean requiresDemuxReset() { throw new AssertionError(); } } }',
 ISO+'HdmvNavigationDataSource': 'public class HdmvNavigationDataSource { public HdmvNavigationDataSource(HdmvNavigationOwner o,java.io.File f,EventSink s) {} public interface EventSink { void onEvent(HdmvNavigationDataSource s,HdmvNavigationSession.ReadResult r); } public boolean isCancelled() { throw new AssertionError(); } public void retireFromOwner() { throw new AssertionError(); } public void cancel() { throw new AssertionError(); } public void periodReleased() { throw new AssertionError(); } public static class DiscontinuityException extends java.io.IOException {} }',
 ISO+'HdmvSourceClock': 'public class HdmvSourceClock { public static long rendererUsToPts90k(long a,long b) { throw new AssertionError(); } }',
}
EXPECTED = {'HdmvNavigationOwner.class','HdmvNavigationOwner$EventListener.class','HdmvNavigationOwner$Transition.class','HdmvPeriodMediaSource.class','HdmvPeriodMediaSource$NoReplayPolicy.class'}
EXTRAS = {'HdmvNavigationOwner$1.class','HdmvPeriodMediaSource$1.class'}
BEFORE = {'HdmvNavigationOwner.java':'0ad5795190bfe7ddf1b63dfa7f2c3e8b982d8d0b','HdmvPeriodMediaSource.java':'cc323f0299d87c1c6bf6a4cf6575a412a303c1cc'}
AFTER = {'HdmvNavigationOwner.java':'0c2ff257ff227b20b2cf3f9f969a3a3ae2108f95','HdmvPeriodMediaSource.java':'96e375e5f023a58b96dd4550e587be43bca5a032'}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def blob(s):
    raw=s.encode()
    return hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()


def compile_sources(sources, release):
    with tempfile.TemporaryDirectory(prefix='hdmv-class-inventory-') as d:
        root=Path(d); out=root/'classes'; out.mkdir()
        for name, body in FIXTURES.items():
            file=root/'src'/Path(*name.split('.')).with_suffix('.java'); file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text('package '+name.rsplit('.',1)[0]+';\n'+body+'\n', encoding='utf-8')
        for name, body in sources.items():
            file=root/'src'/Path(*ISO.rstrip('.').split('.'))/name
            file.write_text(body, encoding='utf-8')
        subprocess.run(['javac','--release',str(release),'-d',str(out),*map(str,sorted((root/'src').rglob('*.java')))],check=True)
        files={p.name for p in out.rglob('*.class') if p.name.startswith(('HdmvNavigationOwner','HdmvPeriodMediaSource'))}
        for name in files & EXTRAS:
            result=subprocess.check_output(['javap','-v',str(next(out.rglob(name)))],text=True)
            require('ACC_SYNTHETIC' in result, name)
        return files


def replace_once(text,old,new):
    require(text.count(old)==1, 'projection anchor '+old)
    return text.replace(old,new)


def verify(root):
    new={name:(root/name).read_text(encoding='utf-8') for name in AFTER}
    require({name:blob(s) for name,s in new.items()} == AFTER,'projected source drift')
    old=new.copy()
    old['HdmvNavigationOwner.java']=replace_once(old['HdmvNavigationOwner.java'],'pending = Transition.create(event, parameter, playlistTimeUs);','pending = new Transition(event, parameter, playlistTimeUs);')
    old['HdmvNavigationOwner.java']=replace_once(old['HdmvNavigationOwner.java'],'    static Transition create(int event, int parameter, long playlistTimeUs) {\n      return new Transition(event, parameter, playlistTimeUs);\n    }\n','')
    old['HdmvPeriodMediaSource.java']=replace_once(old['HdmvPeriodMediaSource.java'],'setLoadErrorHandlingPolicy(NoReplayPolicy.create())','setLoadErrorHandlingPolicy(new NoReplayPolicy())')
    old['HdmvPeriodMediaSource.java']=replace_once(old['HdmvPeriodMediaSource.java'],'    static NoReplayPolicy create() { return new NoReplayPolicy(); }\n','')
    require({name:blob(s) for name,s in old.items()} == BEFORE,'original source reconstruction drift')
    for label,sources,release,expected in [('original',old,8,EXPECTED|EXTRAS),('projected',new,8,EXPECTED),('original-modern',old,17,EXPECTED)]:
        classes=compile_sources(sources,release)
        print('HDMV_JAVAC_INVENTORY',label,release,sorted(classes),flush=True)
        require(classes==expected,'unexpected class family '+label)
    print('PASS_HDMV_JAVAC_CONSTRUCTOR_INVENTORY_COMPILE_ONLY_NO_AAR',flush=True)


if __name__=='__main__':
    verify(Path(__file__).resolve().parents[1]/'java')
