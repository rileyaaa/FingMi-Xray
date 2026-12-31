#!/usr/bin/env python3
"""Current production inputs against pinned inert historical UI/provider contracts.
No Android, speech/DLNA service, media socket or external subtitle provider.
"""
from pathlib import Path
import hashlib,json,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
PINS={'live-catalog-ownership-check/check-browse-guide.py': '746e49fccc7913aebab2b0e6de7bc6a2aed7a23ecbe2345d2dc9cfff9bcd40a2', 'live-catalog-ownership-check/check-browse-selection.py': '024566ecbd08a938858f4b1d754b9c91c8eb97bfc2017f5cbee3ba8b75b3ae65', 'media-source/cast-binding-owner/Case.java.in': '4f247a1f7822c8d8a631a6e3fa42254bd2dce1c2481fe62553a5c8c1cbdb34be', 'media-source/cast-binding-owner/LaunchControls.java.in': 'e3f7aa438b45ade5f92447c6055430bbdd71042c18340cf26461f858a4c0dac2', 'media-source/cast-binding-owner/RenderingDoubles.py': 'a4d3c6c4908bde6bacbb3808aae526c926eeee7953ce8eb65eb18e128f38e9c8', 'media-source/cast-binding-owner/StatusControls.java.in': '4c5f75c0669caf6d7dd30d65c8164a58a298b8b769bfef5d136e2c17af4feec1', 'media-source/cast-binding-owner/check.py': 'c254f8f39000f60609cdecf6ede49092c710bc4e6e28dcec27354a320c8cef4f', 'media-source/search-input-owner/Journey.java.in': 'ec0df009563c4e2043443587ed33827cb7398c062f60e5b82a8634d6d43a1505', 'media-source/search-input-owner/check.py': '432a92712074b4ee5098061182a62e1fe224d16315aa198277fbd4c4bd8598c7', 'media-source/search-input-owner/speech_doubles.py': '2e88638ea83f6e88bc657bdefaad679f7eabc9ad5b3e42ee3c641c1e31ddcf18', 'vod-source-ownership-check/check-subtitle-pages.py': 'f4af4f9f997216d7e5a42b0b1217fb72d658a62462344ec2d79b186e597e63b5'}
JOBS=[('media-source/search-input-owner/check.py',['--root']),('vod-source-ownership-check/check-subtitle-pages.py',[]),('live-catalog-ownership-check/check-browse-guide.py',[]),('live-catalog-ownership-check/check-browse-selection.py',[]),('media-source/cast-binding-owner/check.py',['PROJECT'])]
with tempfile.TemporaryDirectory(prefix='tv598-expanded-owners-')as folder:
 stage=Path(folder)
 # Only actual current main/TV production Java; do not materialize old product
 # projection or mobile sources. All other boundaries come from pinned doubles.
 for relative in ['app/src/main/java','app/src/leanback/java']:
  for base in [ROOT,ROOT/'tv/overrides']:
   for source in (base/relative).rglob('*.java'):
    target=stage/source.relative_to(base);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 for name,pin in PINS.items():
  raw=(REF/'scripts'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
  text=raw.decode()
  def swap(before,after):
   global text
   assert text.count(before)==1,(name,before)
   text=text.replace(before,after)
  if name=='media-source/search-input-owner/check.py':
   # Canceled-event consumption has its own full KeyUtil tests. This legacy
   # search contract supplies only ordinary, uncanceled key events.
   swap('    with tempfile.TemporaryDirectory(prefix=', "    FILES['android/view/KeyEvent.java']=FILES['android/view/KeyEvent.java'].replace('public class KeyEvent {','public class KeyEvent {public boolean isCanceled(){return false;}')\n    with tempfile.TemporaryDirectory(prefix=")
  if name=='vod-source-ownership-check/check-subtitle-pages.py':
   # Current provider transport is request-scoped; no obsolete Strict singleton.
   # Retain the complete current SearchBatch and record, not the outer class brace.
   swap('api.index("    private static final class Strict")', 'api.rindex("\\n}")')
   # JSON/HTTP decoding is a declared fixture boundary in this pager test.
   # Real current pagination, filters, raw-id windows and dialog remain intact.
   swap('List<Subtitle> getSubtitles(){return entries;}', 'static AssrtResponse from(JsonObject o){return fixture;} List<Subtitle> getSubtitles(){return entries;}')
   swap('static AssrtResponse parse(String text){return fixture;}', 'static JsonObject readResult(Response r){return new JsonObject("fixture");} static JsonElement subtitleRows(JsonObject o){JsonArray a=new JsonArray();for(var row:fixture.getSubtitles())a.values.add(new JsonElement("row"));return a;}')
   swap('AssrtSource.parseSearch("inert",position)', 'AssrtSource.parseSearch(new Response(200),position)')
  if name=='live-catalog-ownership-check/check-browse-selection.py':
   # New current members remain real; framework/player/provider boundaries are
   # inert facades. This tests catalog handoff, not URI parsing or player failure.
   swap('static class History {','static class History { int getCid(){return 1;} String getVodRemarks(){return "Episode";}')
   swap('static class Binding {Runnable onReplaced(){throw new AssertionError();}}','static class Binding {java.util.function.Consumer<Boolean> onReplaced=x->{throw new AssertionError();};}')
   swap('int canceled;', 'int canceled; boolean running; void stopAndClear(){throw new AssertionError();}')
   swap('static class R {static class drawable', 'static class ResUtil {static String getString(int id){return "fixture";}}\n    static class UrlUtil {static boolean isWebView(String url){return false;}}\n    static class ConcatenatingUrl {static boolean isValid(String url){return "fixture".equals(url);}}\n    static class R {static class string {static final int error_play_url=1;} static class drawable')
   swap('static final int ERROR_UNKNOWN=-1;', 'static final int ERROR_UNKNOWN=-1,ERROR_NOT_SUPPORTED=-2;')
   swap('final AtomicInteger taskId=new AtomicInteger();','final AtomicInteger taskId=new AtomicInteger(); final Object loadLock=new Object(); Object loadSelection=new Object();')
  if name=='media-source/cast-binding-owner/check.py':
   swap("'private void validateURI','private void startCastActivity'", "'private void validateURI','private void startCastActivity','private boolean canLaunchCast()'")
   swap('import java.net.URI;import android.content.*;', 'import java.net.URI;import android.content.*;import android.os.Build;')
   swap('public class App{', 'public class App{public static Object activity(){return new Object();}')
   swap('public void setIntent(Intent i){intent=i;}', 'public void setIntent(Intent i){intent=i;}public void setPlaybackIntent(Intent i){setIntent(i);}')
   swap("names={", "names={'android/os/Build.java':'package android.os; public class Build{public static class VERSION {public static int SDK_INT=30;} public static class VERSION_CODES {public static final int Q=29;}}',")
  target=stage/'scripts'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
 failed=[]
 for name,args in JOBS:
  cmd=['python3','-I','-B',str(stage/'scripts'/name)]
  if args==['--root']:cmd+=['--root',str(stage)]
  elif args==['PROJECT']:cmd+=[str(stage)]
  result=sp.run(cmd,timeout=110)
  print('TV598_EXPANDED_OWNER',name,result.returncode,flush=True)
  if result.returncode:failed.append(name)
 assert not failed,failed
print('TV598_EXPANDED_OWNERS_CURRENT_METHODS_INERT_BOUNDARIES_ONLY')
