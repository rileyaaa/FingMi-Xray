// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;
import android.net.Uri;
import androidx.media3.datasource.*;
import java.io.*;
import java.util.*;

public final class DataSourceContract {
  static int checks;
  static void check(boolean value,String text){checks++;if(!value)throw new AssertionError(text);}
  interface Op {void run()throws Exception;}
  static void reject(Op op,String message)throws Exception{try{op.run();throw new AssertionError(message);}catch(IOException e){check(e.getMessage().contains(message),message);}}
  static final class Transfers implements TransferListener {
    int init,start,bytes,end;
    public void onTransferInitializing(DataSource s,DataSpec d,boolean n){check(!n,"local source");init++;}
    public void onTransferStart(DataSource s,DataSpec d,boolean n){start++;}
    public void onBytesTransferred(DataSource s,DataSpec d,boolean n,int b){bytes+=b;}
    public void onTransferEnd(DataSource s,DataSpec d,boolean n){end++;}
  }
  public static void main(String[] args)throws Exception {
    File disc=new File(args[0]).getCanonicalFile(); DataSpec spec=new DataSpec(Uri.fromFile(disc),0,-1);
    Transfers transfers=new Transfers(); Set<Integer> events=new HashSet<>();
    HdmvNavigationDataSource source=new HdmvNavigationDataSource(disc,(owner,event)->events.add(event.event));
    source.addTransferListener(transfers);
    check(source.open(spec)==-1,"real unknown navigation length");
    check(source.getUri().equals(spec.uri),"same authorized URI");
    check(source.read(new byte[1],0,0)==0,"zero length read");
    reject(()->source.read(new byte[188],0,188),"DISC_NAVIGATION_READ_FAILED");
    check(events.contains(5),"native title event traversed Exo adapter");
    check(transfers.init==1&&transfers.start==1&&transfers.bytes==0,"no invented transfer payload");
    reject(()->source.read(new byte[188],0,188),"DISC_NAVIGATION_READ_FAILED");
    source.close();source.close();check(transfers.end==1&&source.getUri()==null,"exactly once transfer end");
    reject(()->source.open(spec),"DISC_SOURCE_ONE_SHOT");
    HdmvNavigationDataSource wrong=new HdmvNavigationDataSource(disc,(owner,event)->{});
    reject(()->wrong.open(new DataSpec(Uri.fromFile(new File(disc,"different")),0,-1)),"DISC_SOURCE_URI_MISMATCH");wrong.close();
    HdmvNavigationDataSource seek=new HdmvNavigationDataSource(disc,(owner,event)->{});
    reject(()->seek.open(new DataSpec(spec.uri,188,-1)),"DISC_BYTE_SEEK_REQUIRES_NAVIGATION_HANDOFF");seek.close();
    Transfers reentrant=new Transfers();
    HdmvNavigationDataSource retired=new HdmvNavigationDataSource(disc,(owner,event)->owner.close());
    retired.addTransferListener(reentrant);retired.open(spec);
    reject(()->retired.read(new byte[188],0,188),"DISC_SOURCE_RETIRED");retired.close();
    check(reentrant.end==1,"callback retirement closes native owner and transfer once");
    check(new HdmvNavigationSession.ReadResult(0,23,45).requiresDemuxReset(),"discontinuity barrier");
    check(new HdmvNavigationSession.ReadResult(0,22,0).requiresDemuxReset(),"playlist stop barrier");
    check(new HdmvNavigationSession.ReadResult(0,24,90).requiresDemuxReset(),"seek barrier");
    check(!new HdmvNavigationSession.ReadResult(0,28,0).requiresDemuxReset(),"idle is not fake EOF/reset");
    System.out.println("PASS_DISC_DATASOURCE checks="+checks+" ACTUAL_JNI_WITH_ANDROID_API_FIXTURES_NOT_ANDROID_RUNTIME");
  }
}
