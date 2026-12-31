#!/usr/bin/env python3
"""Execute the actual TV bitmap request gate with inert Android/Future boundaries."""
from pathlib import Path
import subprocess,tempfile
R=Path(__file__).resolve().parents[2]
fixtures={
'android/graphics/Bitmap.java':'package android.graphics; public class Bitmap {}',
'android/net/Uri.java':'package android.net; public class Uri {private final String value; public Uri(String value){this.value=value;} public String getScheme(){int i=value.indexOf(\":\");return i<0?null:value.substring(0,i);}}',
'androidx/annotation/NonNull.java':'package androidx.annotation; public @interface NonNull {}',
'androidx/media3/common/util/BitmapLoader.java':'package androidx.media3.common.util; import android.graphics.Bitmap;import android.net.Uri;import com.google.common.util.concurrent.ListenableFuture;public interface BitmapLoader {boolean supportsMimeType(String type);ListenableFuture<Bitmap>decodeBitmap(byte[]b);ListenableFuture<Bitmap>loadBitmap(Uri u);}',
'com/google/common/util/concurrent/ListenableFuture.java':'package com.google.common.util.concurrent; public interface ListenableFuture<T> {boolean cancel(boolean interrupt);void addListener(Runnable r,java.util.concurrent.Executor e);}',
'com/google/common/util/concurrent/MoreExecutors.java':'package com.google.common.util.concurrent;public class MoreExecutors {public static java.util.concurrent.Executor directExecutor(){return Runnable::run;}}',
'com/google/common/util/concurrent/Futures.java':'package com.google.common.util.concurrent;public class Futures {public static<T>ListenableFuture<T>immediateFailedFuture(Throwable error){return new Refused<T>();}public static class Refused<T>implements ListenableFuture<T>{public boolean cancel(boolean i){return false;}public void addListener(Runnable r,java.util.concurrent.Executor e){e.execute(r);}}}',
'ArtworkChecks.java':r'''
import android.graphics.Bitmap;import android.net.Uri;import androidx.media3.common.util.BitmapLoader;
import com.google.common.util.concurrent.*;import com.fingmi593.tv.TvArtworkLoader;
import java.util.*;import java.util.concurrent.Executor;
public class ArtworkChecks {
 static int checks;static void yes(boolean v){checks++;if(!v)throw new AssertionError("check "+checks);}
 static class Pending implements ListenableFuture<Bitmap>{boolean done,cancelled;int cancels;List<Runnable>listeners=new ArrayList<>();Runnable onCancel;
  public boolean cancel(boolean interrupt){cancels++;if(done)return false;cancelled=done=true;var old=List.copyOf(listeners);listeners.clear();if(onCancel!=null)onCancel.run();old.forEach(Runnable::run);return true;}
  public void addListener(Runnable r,Executor e){if(done)e.execute(r);else listeners.add(()->e.execute(r));}
  void complete(){done=true;var old=List.copyOf(listeners);listeners.clear();old.forEach(Runnable::run);}
 }
 static class Loader implements BitmapLoader{int loads;List<Pending>all=new ArrayList<>();Runnable during;boolean completed;
  public boolean supportsMimeType(String s){return "image/png".equals(s);}
  public ListenableFuture<Bitmap>decodeBitmap(byte[]b){return new Pending();}
  public ListenableFuture<Bitmap>loadBitmap(Uri u){loads++;Pending p=new Pending();p.done=completed;all.add(p);if(during!=null)during.run();return p;}
  Pending last(){return all.get(all.size()-1);}
 }
 static Uri remote=new Uri("https://fixture.invalid/icon.png");
 static boolean refused(ListenableFuture<Bitmap>f){return f instanceof Futures.Refused;}
 public static void main(String[]args){
  Loader d=new Loader();TvArtworkLoader g=new TvArtworkLoader(d);Object a=new Object(),b=new Object(),route=new Object();
  yes(g.supportsMimeType("image/png"));yes(!g.supportsMimeType("text/plain"));yes(g.decodeBitmap(new byte[1])!=null);
  g.route(a,null);var first=(Pending)g.loadBitmap(remote);yes(d.loads==1&&!first.done);
  g.route(a,null);yes(!first.cancelled);g.route(a,route);yes(first.cancelled&&first.cancels==1);
  yes(refused(g.loadBitmap(remote))&&d.loads==1);yes(refused(g.loadBitmap(new Uri("HTTPS://fixture.invalid/x"))));
  yes(refused(g.loadBitmap(new Uri("ftp://fixture.invalid/x"))));
  for(String scheme:new String[]{"file","asset","content","data","rawresource","android.resource","FILE"})yes(!refused(g.loadBitmap(new Uri(scheme+":owned"))));
  yes(!refused(g.loadBitmap(new Uri("owned-local-icon"))));
  int before=d.loads;g.route(b,null);var second=(Pending)g.loadBitmap(remote);yes(d.loads==before+1);
  second.complete();g.retire();yes(second.cancels==0);yes(refused(g.loadBitmap(remote)));
  g.route(b,null);var third=(Pending)g.loadBitmap(remote);yes(!third.cancelled);g.retire();yes(third.cancelled);
  g.route(a,null);d.completed=true;var immediate=(Pending)g.loadBitmap(remote);g.retire();yes(immediate.cancels==0);d.completed=false;
  g.route(a,null);d.during=()->g.route(b,route);var reentrant=(Pending)g.loadBitmap(remote);yes(reentrant.cancelled&&reentrant.cancels==1);d.during=null;
  yes(refused(g.loadBitmap(remote)));
  g.route(a,null);var old=(Pending)g.loadBitmap(remote);Pending[]newer={null};old.onCancel=()->{g.route(b,null);newer[0]=(Pending)g.loadBitmap(remote);};g.retire();yes(old.cancelled&&newer[0]!=null&&!newer[0].cancelled);
  g.route(b,route);yes(newer[0].cancelled&&refused(g.loadBitmap(remote)));
  g.route(a,null);var closing=(Pending)g.loadBitmap(remote);g.close();yes(closing.cancelled);int after=d.loads;
  g.route(b,null);g.retire();g.close();yes(refused(g.loadBitmap(remote))&&refused(g.loadBitmap(new Uri("file:owned")))&&d.loads==after);
  System.out.println("TV598_ARTWORK_OWNER "+checks+" PASS_INERT_ONLY_NOT_ANDROID_NETWORK");
 }
}
'''}
with tempfile.TemporaryDirectory(prefix='tv598-artwork-')as temp:
 root=Path(temp);sources=[]
 for name,text in fixtures.items():
  p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);sources.append(p)
 sources.append(R/'tv/overrides/app/src/leanback/java/com/fingmi593/tv/TvArtworkLoader.java')
 subprocess.run(['javac','--release','21','-proc:none','-d',str(root/'classes'),*map(str,sources)],check=True)
 subprocess.run(['java','-cp',str(root/'classes'),'ArtworkChecks'],check=True)
 original=sources[-1].read_text()
 mutants=[('scoped', 'if (blocked) return refused();','if (false) return refused();'),
          ('late_registration','if (owner != revision || closed || blocked)','if (false)'),
          ('cancel','for (var request : previous) request.cancel(true);','for (var request : previous) {}')]
 for label,before,after in mutants:
  assert original.count(before)==1
  candidate=root/'mutant'/label/'com/fingmi593/tv/TvArtworkLoader.java';candidate.parent.mkdir(parents=True);candidate.write_text(original.replace(before,after))
  out=root/('negative-'+label)
  subprocess.run(['javac','--release','21','-proc:none','-d',str(out),*map(str,sources[:-1]),str(candidate)],check=True)
  failed=subprocess.run(['java','-cp',str(out),'ArtworkChecks'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
  assert failed.returncode and 'AssertionError: check 'in failed.stdout,label
 print('TV598_ARTWORK_OWNER 3_MUTATION_NEGATIVES_REJECTED')

# Hooks must precede source publication/session release, not a late onPrepare.
p=(R/'tv/overrides/app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java').read_text()
assert 'callback.onPlaybackArtworkRoute(spec, spec == null ? null : spec.getScopedCalls());\n        playbackSource' in p
s=(R/'tv/overrides/app/src/main/java/com/fongmi/android/tv/service/PlaybackService.java').read_text()
assert '.setBitmapLoader(artwork)'in s and 'artwork.route(source, calls)'in s
assert 'if (artwork != null) artwork.retire();\n        liveMetadata.cancel();'in s
assert s.index('if (artwork != null) artwork.close();')<s.index('releaseSession();',s.index('public void onDestroy()'))
print('TV598_ARTWORK_SERVICE_HOOKS SOURCE_ORDER_ONLY_NOT_ANDROID')
