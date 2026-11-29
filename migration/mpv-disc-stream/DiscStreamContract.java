// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import android.net.Uri;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.datasource.*;
import androidx.media3.datasource.cache.CacheDataSource;
import androidx.media3.mpvplayer.audio.MpvAudioFocusManager;
import androidx.media3.mpvplayer.core.MpvPlaybackState;
import androidx.media3.mpvplayer.media.MpvMediaLoader;
import androidx.media3.mpvplayer.media.MpvSubtitleController;
import is.xyz.mpv.MPVLib;
import static is.xyz.mpv.MPVLib.MpvEvent.*;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.*;

/** Unprotected synthetic file bytes; no disc decryptor, Android or libmpv. */
public final class DiscStreamContract {
  private static final int WINDOW=128*1024;
  private static final String SOURCE="https://fixture.invalid/video.ISO?opaque=one#edition=2";
  private static int checks;
  private static void check(boolean ok,String reason){if(!ok)throw new AssertionError(reason);checks++;}
  private static final class Source implements DataSource.Factory {
    final Path path;
    final List<DataSpec> opened=new ArrayList<>();
    int active,opens,closes,reads;
    boolean unknown,failOpen,shortRead,zeroRead,failClose;
    volatile CountDownLatch entered,proceed;
    volatile boolean blockProbe;
    Source(Path path){this.path=path;}
    @Override public DataSource createDataSource(){return new DataSource(){
      RandomAccessFile file;
      long left;
      public long open(DataSpec s)throws IOException{
        opened.add(s);opens++;active++;
        file=new RandomAccessFile(path.toFile(),"r");
        if(blockProbe&&s.length<0)block();
        if(failOpen)throw new IOException("fixture open");
        file.seek(s.position);left=s.length<0?file.length()-s.position:s.length;
        return unknown?-1:left;
      }
      private void block()throws IOException{CountDownLatch e=entered,p=proceed;if(e!=null){e.countDown();try{if(!p.await(5,TimeUnit.SECONDS))throw new IOException("fixture deadline");}catch(InterruptedException x){Thread.currentThread().interrupt();throw new IOException(x);}}}
      public int read(byte[] b,int off,int n)throws IOException{
        reads++;if(!blockProbe)block();
        if(zeroRead)return 0;if(shortRead)return -1;
        if(left==0)return -1;
        int r=file.read(b,off,(int)Math.min(Math.min(n,257),left));if(r>0)left-=r;return r;
      }
      public void close()throws IOException{closes++;active--;if(file!=null)file.close();if(failClose)throw new IOException("fixture close");}
    };}
  }
  private static final class Host implements MpvMediaLoader.Host {
    int failures;Uri optionUri;
    public boolean hasActiveMpvFile(){return false;}
    public void expectProgrammaticEndFile(){}
    public boolean isPlayWhenReady(){return false;}
    public void clearPlayerError(){}public void resetSeekState(){}public void resetCurrentMediaState(){}
    public void invalidatePlayerState(){}
    public void fail(PlaybackException e){failures++;}
  }
  private static MediaItem item(String uri,String mime,boolean drm){return new MediaItem(Uri.parse(uri),mime,drm);}
  private static String load(MpvMediaLoader loader,MediaItem item){loader.load(item,123);return MPVLib.lastLoad[1];}
  private static MPVLib.Stream open(String key){MPVLib.Stream c=MPVLib.openStream(key);check(c!=null,"native callback resolves registered factory");return c;}
  private static void bytes(ByteBuffer b,long start,int n,boolean second){b.flip();check(b.remaining()==n,"buffer count");for(int i=0;i<n;i++){byte want=(byte)((start+i)*17+(second?93:3));if(b.get()!=want)throw new AssertionError("actual file bytes at "+(start+i));}checks++;b.clear();}
  private static void write(Path f,long length,boolean second)throws IOException{try(RandomAccessFile out=new RandomAccessFile(f.toFile(),"rw")){out.setLength(length);for(long i=0;i<Math.min(length,2L*WINDOW+19);i++)out.write((byte)(i*17+(second?93:3)));if(length>Integer.MAX_VALUE){long at=length-19;out.seek(at);for(long i=at;i<length;i++)out.write((byte)(i*17+(second?93:3)));}}}
  private static void event(MpvClient c,int kind,long entry,int reason,long insert,int count,Runnable delivery){c.onFileEvent(new MpvFileEventOwner.Event(kind,entry,reason,0,null,insert,count,delivery));}
  private static void start(MpvClient c,long entry){long id=MPVLib.commandId;event(c,MPV_EVENT_START_FILE,entry,0,0,0,()->{});event(c,MPV_EVENT_FILE_LOADED,entry,0,0,0,()->{});c.onCommandReply(id,0,entry);}
  private static void end(MpvClient c,long entry,Runnable delivery){event(c,MPV_EVENT_END_FILE,entry,0,0,0,delivery);}
  private static boolean absent(String key){return !MPVLib.STREAMS.containsKey(key)&&MPVLib.openStream(key)==null;}
  public static void main(String[] args)throws Exception{
    Path root=Files.createTempDirectory("disc-stream-fixture-");
    Path a=root.resolve("a.iso"),b=root.resolve("b.iso"),large=root.resolve("large.iso");
    long size=2L*WINDOW+19, bigSize=(1L<<33)+19;
    write(a,size,false);write(b,size,true);write(large,bigSize,false);
    Source first=new Source(a),second=new Source(b),huge=new Source(large);
    CacheDataSource.Factory base=new CacheDataSource.Factory(first),base2=new CacheDataSource.Factory(second);
    DataSource.Factory one=ProgressiveIsoCache.withDiskCache(base,base.cache),two=ProgressiveIsoCache.withDiskCache(base2,base2.cache);
    MpvClient client=new MpvClient();Host host=new Host();MpvCommandDispatcher dispatcher=new MpvCommandDispatcher(client);
    MpvMediaLoader loader=new MpvMediaLoader(client,dispatcher,new MpvPlaybackState(),new MpvSubtitleController(),new MpvAudioFocusManager(),new MpvPlaybackErrorFactory(),(u,m,o)->host.optionUri=u,host);
    ExecutorService worker=Executors.newFixedThreadPool(2);
    try{
      loader.setDiscDataSourceFactory(one);
      String k=load(loader,item(SOURCE,null,false));long id=MPVLib.commandId;
      check(k.startsWith("media3iso://")&&k.endsWith("/disc.iso")&&!k.contains("fixture.invalid"),"opaque native ISO URI");
      check(host.optionUri.toString().equals(SOURCE)&&MPVLib.lastLoad[4].equals("%5%start=%3%123"),"original options use original URI");
      check(first.opens==0,"no IO on application load submission");
      MPVLib.Stream x=open(k),y=open(k);check(x!=y&&x.size()==size&&y.size()==size,"independent sized cursors");
      check(base.ordinary==0&&base.ranges==2,"length probe uses isolated ISO namespace");
      ByteBuffer buf=ByteBuffer.allocateDirect(65536);check(x.seek(0)==0&&x.read(buf)==65536,"native initial seek and read");bytes(buf,0,65536,false);
      int requests=first.opens;check(x.read(buf)==65536&&first.opens==requests,"sequential window reuse");bytes(buf,65536,65536,false);
      check(y.read(buf)==65536,"second cursor starts at zero");bytes(buf,0,65536,false);
      check(x.seek(WINDOW-7)==WINDOW-7&&x.read(buf)==7,"window boundary short read");bytes(buf,WINDOW-7,7,false);
      check(x.read(buf)==65536,"next window");bytes(buf,WINDOW,65536,false);
      check(x.seek(size-19)==size-19&&x.read(buf)==19,"exact final partial window");bytes(buf,size-19,19,false);
      check(x.read(buf)==0&&x.seek(size)==size&&x.read(buf)==0,"true EOF");
      check(x.seek(-1)<0&&x.seek(size+1)<0&&x.seek(Long.MAX_VALUE)<0,"invalid seek");
      check(x.seek(0)==0&&x.read(ByteBuffer.allocate(0))==0,"zero requested bytes");
      check(x.read(buf.asReadOnlyBuffer())<0&&x.read(buf)==65536,"read-only target does not advance");bytes(buf,0,65536,false);
      check(first.active==0&&first.opens==first.closes,"all DataSources closed after probe/window");
      check(first.opened.stream().allMatch(s->s.uri.toString().equals(SOURCE)),"exact original URI, no synthetic credentials");
      check(first.opened.stream().allMatch(s->s.length==-1||(s.length>0&&s.length<=WINDOW&&s.position+s.length<=size)),"bounded actual ranges");
      check(base.keys.stream().distinct().count()==1,"probe and ranges use same namespace");
      loader.setDiscDataSourceFactory(two);check(y.seek(0)==0&&y.read(buf)==65536,"active cursor retains original factory");bytes(buf,0,65536,false);
      String k2=load(loader,item(SOURCE,null,false));check(!k.equals(k2)&&absent(k),"old registration removed on same URL replacement");
      check(x.read(buf)<0&&y.seek(0)<0&&y.size()<0,"retired live cursors unusable");x.close();y.close();
      client.onCommandReply(id,0,19);check(!absent(k2),"old load ACK cannot revoke new owner");
      MPVLib.Stream z=open(k2);check(z.read(buf)==65536,"new factory actual read");bytes(buf,0,65536,true);
      check(base2.ordinary==0&&!base.keys.get(0).equals(base2.keys.get(0)),"same URL different factory cache isolation");
      start(client,20);event(client,MPV_EVENT_END_FILE,19,0,0,0,()->{});check(!absent(k2),"stale END ignored");
      event(client,MPV_EVENT_END_FILE,20,2,21,1,()->{});check(!absent(k2)&&z.size()==size,"verified redirect retains registration");
      event(client,MPV_EVENT_START_FILE,21,0,0,0,()->{});event(client,MPV_EVENT_FILE_LOADED,21,0,0,0,()->{});
      end(client,21,()->{});check(absent(k2)&&z.read(buf)<0,"terminal current END retires lease");z.close();
      String k3=load(loader,item(SOURCE,null,false));start(client,30);final String[] fresh=new String[1];
      end(client,30,()->fresh[0]=load(loader,item(SOURCE,null,false)));check(absent(k3)&&!absent(fresh[0]),"reentrant terminal callback cannot revoke successor");
      dispatcher.stop();check(absent(fresh[0]),"stop revokes pending load");
      String failed=load(loader,item(SOURCE,null,false));int prev=host.failures;client.onCommandReply(MPVLib.commandId,-12,0);check(absent(failed)&&host.failures==prev+1,"async command failure cleanup");
      MPVLib.loadError=-12;failed=load(loader,item(SOURCE,null,false));check(absent(failed)&&host.failures==prev+2,"immediate command failure cleanup");
      String missing=load(loader,item(SOURCE,null,false));client.onFileEventsLost();check(absent(missing),"queue overflow cleanup");
      String session=load(loader,item(SOURCE,null,false));client.destroy();check(absent(session),"native destroy cleanup");
      String shutdown=load(loader,item(SOURCE,null,false));client.clearPendingRequests();check(absent(shutdown),"session shutdown cleanup");
      String ordinary="https://fixture.invalid/video.mp4?x=.iso";check(load(loader,item(ordinary,null,false)).equals(ordinary)&&MPVLib.STREAMS.isEmpty(),"ordinary URI unchanged");
      String local="file:///fixture/disc.iso";check(load(loader,item(local,null,false)).equals(local)&&MPVLib.STREAMS.isEmpty(),"native local path unchanged");
      String edl="edl://abc.iso";check(load(loader,item(edl,null,false)).equals(edl),"non HTTP scheme unchanged");
      check(load(loader,item(SOURCE,null,true)).equals(SOURCE)&&MPVLib.STREAMS.isEmpty(),"DRM configured media not bridged");
      loader.setDiscDataSourceFactory(null);check(load(loader,item(SOURCE,null,false)).equals(SOURCE),"missing factory leaves old route");
      loader.setDiscDataSourceFactory(huge);String largeKey=load(loader,item("https://fixture.invalid/raw","video/x-iso",false));check(largeKey.startsWith("media3iso://"),"explicit ISO MIME without suffix");
      MPVLib.Stream h=open(largeKey);check(h.size()==bigSize&&h.seek(bigSize-19)==bigSize-19&&h.read(buf)==19,"64-bit size and seek");bytes(buf,bigSize-19,19,false);h.close();
      loader.setDiscDataSourceFactory(first);String errorKey=load(loader,item(SOURCE,null,false));
      first.unknown=true;check(MPVLib.openStream(errorKey)==null&&first.active==0,"unknown length rejects and closes");first.unknown=false;
      first.failOpen=true;check(MPVLib.openStream(errorKey)==null&&first.active==0,"probe failure closes");first.failOpen=false;
      MPVLib.Stream broken=open(errorKey);first.shortRead=true;check(broken.read(buf)<0&&buf.position()==0,"premature EOF is error");first.shortRead=false;
      first.zeroRead=true;check(broken.read(buf)<0&&first.active==0,"zero progress is error");first.zeroRead=false;
      first.failClose=true;check(broken.read(buf)<0&&first.active==0,"close failure does not publish window");first.failClose=false;
      check(broken.read(buf)==65536,"retry after failed IO has no offset advance");bytes(buf,0,65536,false);broken.close();
      MPVLib.Stream cancelled=open(errorKey);first.entered=new CountDownLatch(1);first.proceed=new CountDownLatch(1);
      Future<Integer> result=worker.submit(()->cancelled.read(buf));check(first.entered.await(2,TimeUnit.SECONDS),"actual read blocked");
      worker.submit(cancelled::cancel).get(1,TimeUnit.SECONDS);check(!result.isDone(),"cancel does not race close or wait for IO");first.proceed.countDown();check(result.get(2,TimeUnit.SECONDS)<0&&buf.position()==0&&first.active==0,"late read discarded and closed");cancelled.close();
      first.entered=new CountDownLatch(1);first.proceed=new CountDownLatch(1);first.blockProbe=true;
      java.util.function.Supplier<MPVLib.Stream> stale=MPVLib.STREAMS.get(errorKey);
      Future<MPVLib.Stream> pending=worker.submit(stale::get);check(first.entered.await(2,TimeUnit.SECONDS),"open in progress");
      loader.cancelFileEvents();check(absent(errorKey)&&stale.get()==null,"revoked captured supplier cannot open new cursor");first.proceed.countDown();check(pending.get(2,TimeUnit.SECONDS)==null&&first.active==0,"late open revoked and closed");
      check(MPVLib.STREAMS.isEmpty()&&first.opens==first.closes&&second.opens==second.closes&&huge.opens==huge.closes,"no registrations or open DataSources remain");
      System.out.println("PASS_MPV_DISC_STREAM checks="+checks);
    }finally{worker.shutdownNow();client.clearPendingRequests();Files.deleteIfExists(a);Files.deleteIfExists(b);Files.deleteIfExists(large);Files.deleteIfExists(root);}
  }
}
