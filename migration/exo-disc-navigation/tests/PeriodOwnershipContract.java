// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import android.net.Uri;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.TransferListener;
import java.io.File;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Real native title transition on the authored unencrypted NOP BDMV. No Android playback. */
public final class PeriodOwnershipContract {
  private static int checks;
  private static void check(boolean ok, String why) { checks++; if (!ok) throw new AssertionError(why); }
  interface Op { void run() throws Exception; }
  private static void reject(Op op, String message) throws Exception {
    try { op.run(); throw new AssertionError("accepted: " + message); }
    catch (IOException e) { check(e.getMessage().contains(message), message+": "+e); }
  }
  public static void main(String[] args) throws Exception {
    File disc = new File(args[0]).getCanonicalFile();
    DataSpec spec = new DataSpec(Uri.fromFile(disc), 0, -1);
    try (HdmvNavigationOwner owner = new HdmvNavigationOwner(disc)) {
      List<Integer> titles = new ArrayList<>();
      List<Runnable> queued = new ArrayList<>();
      List<Integer> delivered = new ArrayList<>();
      HdmvNavigationDataSource.EventSink dispatch = owner.eventSink(queued::add,
          (source,event)->delivered.add(event.event));
      HdmvNavigationDataSource old = owner.initialTransport((source,event)->{
        check(owner.isCurrentTransport(source), "only current ordinary event");
        dispatch.onEvent(source,event);
        if (queued.size()==1 && delivered.isEmpty()) {
          queued.remove(0).run();
          check(delivered.size()==1,"current event delivered on consumer executor");
        }
        if (event.event == 5) {
          titles.add(event.parameter);
          if (titles.size() == 1) check(source.sendAtSourcePts(HdmvNavigationSession.Action.MENU,-1),
              "actual libbluray menu call accepted, not rendered");
        }
      });
      DataSourceContract.Transfers transfer = new DataSourceContract.Transfers();
      old.addTransferListener(transfer);
      old.open(spec);
      reject(()->owner.initialTransport((o,e)->{}), "DISC_INITIAL_PERIOD_ALREADY_ISSUED");
      try { old.read(new byte[188],0,188); throw new AssertionError("expected actual title transition"); }
      catch (HdmvNavigationDataSource.DiscontinuityException e) {
        check(e.event==5 && e.parameter==0, "actual Top Menu title transition");
      }
      check(!titles.isEmpty() && titles.get(0)==65535, "actual First Play title");
      HdmvNavigationOwner.Transition token=owner.getPendingTransition();
      check(token!=null && token.event==5 && token.parameter==0 && !token.isSeek(), "transition identity and native event");
      check(!owner.isClosed() && !owner.isCurrentTransport(old), "VM retained; old generation retired");
      check(!queued.isEmpty(),"actual old native events queued");
      for(Runnable task:queued)task.run();
      check(delivered.size()==1,"late actual old generation events dropped at consumption");
      reject(()->old.sendAtSourcePts(HdmvNavigationSession.Action.MENU,-1),"DISC_SOURCE_RETIRED");
      reject(()->owner.rebuildTransport(token,(o,e)->{}),"DISC_PREVIOUS_PERIOD_NOT_RELEASED");
      old.close();
      check(transfer.end==1 && !owner.isRebuildReady(token), "loader end alone insufficient");
      old.periodReleased();
      check(owner.isRebuildReady(token) && !owner.isClosed(), "both acknowledgements, same VM");
      List<Integer> nextTitles=new ArrayList<>();
      HdmvNavigationDataSource next=owner.rebuildTransport(token,(source,event)->{
        check(owner.isCurrentTransport(source), "new-generation event");
        if(event.event==5)nextTitles.add(event.parameter);
      });
      check(owner.isCurrentTransport(next) && !owner.isCurrentTransport(old), "fresh transport identity");
      reject(()->owner.rebuildTransport(token,(o,e)->{}),"DISC_STALE_TRANSITION");
      next.open(spec);
      for(Runnable task:queued)task.run();
      check(delivered.size()==1,"old event cannot enter new transport");
      reject(()->next.read(new byte[188],0,188),"DISC_NAVIGATION_READ_FAILED");
      check(nextTitles.isEmpty(), "same VM did not replay First Play or Top Menu title");
      check(owner.isClosed(), "real fatal read releases VM; no manufactured success");
      next.periodReleased();next.close();
      old.close();old.periodReleased();
      check(transfer.end==1,"retired transfer ends once");
    }
    // Explicit seek while an actual native event is being consumed. The old
    // library lacks the reviewed checked API; failure after BOTH acks is real.
    try (HdmvNavigationOwner owner = new HdmvNavigationOwner(disc)) {
      CountDownLatch entered=new CountDownLatch(1), go=new CountDownLatch(1);
      AtomicReference<Throwable> error=new AtomicReference<>();
      HdmvNavigationDataSource old=owner.initialTransport((s,e)->{
        entered.countDown();
        try { if(!go.await(5,TimeUnit.SECONDS))throw new AssertionError("controller blocked"); }
        catch(InterruptedException x){Thread.currentThread().interrupt();throw new InterruptedIOException();}
      });
      Thread loader=new Thread(()->{
        try {old.open(spec);old.read(new byte[188],0,188);error.set(new AssertionError("old read continued"));}
        catch(InterruptedIOException expected) {if(!expected.getMessage().contains("RETIRED"))error.set(expected);}
        catch(Throwable x){error.set(x);}finally{old.close();}
      });
      loader.start();
      HdmvNavigationOwner.Transition seek;
      try {
        check(entered.await(5,TimeUnit.SECONDS),"actual native event in flight");
        seek=owner.requestSeek(old,1000000);
        check(seek.isSeek() && seek.playlistTimeUs==1000000,"explicit playlist-relative time");
        old.periodReleased(); // must not block on the loader callback
        check(!owner.isRebuildReady(seek) && !owner.isClosed(),"period release alone insufficient");
        reject(()->owner.rebuildTransport(seek,(o,e)->{}),"DISC_PREVIOUS_PERIOD_NOT_RELEASED");
        reject(()->old.updateSourceClock(90000),"DISC_SOURCE_RETIRED");
      }finally{go.countDown();}
      loader.join(5000);
      check(!loader.isAlive()&&error.get()==null,"old loader terminated without late data: "+error.get());
      check(owner.isRebuildReady(seek),"both acknowledgements enable actual seek");
      // The fixture is a NOP disc, so even a backend with the new API cannot
      // seek an actual playlist. On installed 1.3.4 the checked API is absent.
      try {owner.rebuildTransport(seek,(o,e)->{});throw new AssertionError("NOP seek accepted");}
      catch(IOException expected){check(expected.getMessage().equals("DISC_CHECKED_SEEK_API_UNAVAILABLE") ||
          expected.getMessage().equals("DISC_NATIVE_SEEK_REJECTED"),"real checked seek rejection: "+expected);
        System.out.println("CHECKED_SEEK_NEGATIVE "+expected.getMessage());}
      check(owner.isClosed(),"rejected seek fails closed");
    }
    // Release before loading (real native VM, no DataSource.open).
    try (HdmvNavigationOwner owner=new HdmvNavigationOwner(disc)) {
      HdmvNavigationDataSource old=owner.initialTransport((o,e)->{});
      old.periodReleased();
      check(owner.isClosed(),"unopened period releases VM without waiting for absent loader");
      reject(()->old.open(spec),"DISC_SOURCE_ONE_SHOT");
    }
    // Ambiguous payload at the reset boundary must be rejected, not consumed.
    // Only this case injects a synthetic event into the owner; real VM above.
    try (HdmvNavigationOwner owner=new HdmvNavigationOwner(disc)) {
      HdmvNavigationDataSource source=owner.initialTransport((o,e)->{});
      reject(()->owner.observe(source,new HdmvNavigationSession.ReadResult(192,23,45),true),
          "DISC_AMBIGUOUS_RESET_PAYLOAD");
      check(owner.getPendingTransition()==null,"ambiguous bytes cannot authorize rebuild");
      source.periodReleased();
    }
    // A failed real BaseDataSource transfer-end callback cannot satisfy
    // either release order. The native VM is real; the listener failure is
    // injected, and no positive playlist seek or Android playback is claimed.
    for (boolean periodFirst : new boolean[] {false, true}) {
      try (HdmvNavigationOwner owner = new HdmvNavigationOwner(disc)) {
        HdmvNavigationDataSource old = owner.initialTransport((o,e)->{});
        RuntimeException expected = new IllegalStateException("injected transfer-end failure");
        int[] ends = {0};
        old.addTransferListener(new TransferListener() {
          public void onTransferInitializing(DataSource s, DataSpec d, boolean network) {}
          public void onTransferStart(DataSource s, DataSpec d, boolean network) {}
          public void onBytesTransferred(DataSource s, DataSpec d, boolean network, int bytes) {}
          public void onTransferEnd(DataSource s, DataSpec d, boolean network) {
            ends[0]++;
            throw expected;
          }
        });
        old.open(spec);
        HdmvNavigationOwner.Transition token = owner.requestSeek(old, 0);
        if (periodFirst) old.periodReleased();
        try {
          old.close();
          throw new AssertionError("transfer-end failure swallowed");
        } catch (RuntimeException actual) {
          check(actual == expected, "original transfer-end failure preserved");
        }
        check(owner.isClosed() && !owner.isRebuildReady(token)
            && owner.getPendingTransition() == null, "failed transfer-end cannot authorize rebuild");
        old.periodReleased();
        old.close();
        check(ends[0] == 1, "failed transfer-end is not retried");
        reject(()->owner.rebuildTransport(token,(o,e)->{}), "DISC_OWNER_CLOSED");
      }
    }
    // A seek can retire the loader while BaseDataSource is notifying its
    // initializing listeners. Normal cancellation preserves the pending VM;
    // an actual listener failure (RuntimeException or Error) must abort it.
    for (boolean periodFirst : new boolean[] {false, true}) {
      for (Throwable expected : new Throwable[] {null,
          new IllegalStateException("injected transfer-initializing failure"),
          new AssertionError("injected transfer-initializing error")}) {
        try (HdmvNavigationOwner owner = new HdmvNavigationOwner(disc)) {
          HdmvNavigationDataSource old = owner.initialTransport((o,e)->{});
          CountDownLatch entered = new CountDownLatch(1), resume = new CountDownLatch(1);
          AtomicReference<Throwable> actual = new AtomicReference<>(), cleanup = new AtomicReference<>();
          int[] callbacks = {0,0};
          old.addTransferListener(new TransferListener() {
            public void onTransferInitializing(DataSource s, DataSpec d, boolean network) {
              entered.countDown();
              try { if (!resume.await(5, TimeUnit.SECONDS)) throw new AssertionError("controller blocked"); }
              catch (InterruptedException e) { Thread.currentThread().interrupt(); throw new AssertionError(e); }
              if (expected instanceof RuntimeException) throw (RuntimeException) expected;
              if (expected instanceof Error) throw (Error) expected;
            }
            public void onTransferStart(DataSource s, DataSpec d, boolean network) { callbacks[0]++; }
            public void onBytesTransferred(DataSource s, DataSpec d, boolean network, int bytes) {
              throw new AssertionError("unexpected bytes");
            }
            public void onTransferEnd(DataSource s, DataSpec d, boolean network) { callbacks[1]++; }
          });
          Thread loader = new Thread(()->{
            try { old.open(spec); actual.set(new AssertionError("open accepted")); }
            catch (Throwable e) { actual.set(e); }
            finally { try { old.close(); } catch (Throwable e) { cleanup.set(e); } }
          });
          loader.start();
          HdmvNavigationOwner.Transition token;
          try {
            check(entered.await(5, TimeUnit.SECONDS), "initialization in flight");
            token = owner.requestSeek(old, 0);
            if (periodFirst) old.periodReleased();
            check(!owner.isClosed() && !owner.isRebuildReady(token), "initializing loader not released");
          } finally { resume.countDown(); }
          loader.join(5000);
          check(!loader.isAlive() && cleanup.get()==null, "initializing loader cleanup");
          old.periodReleased();
          check(callbacks[0]==0 && callbacks[1]==0, "no false start or end callbacks");
          if (expected == null) {
            check(actual.get() instanceof InterruptedIOException
                && "DISC_SOURCE_RETIRED".equals(actual.get().getMessage()), "normal initializing cancellation");
            check(!owner.isClosed() && owner.isRebuildReady(token)
                && owner.getPendingTransition()==token, "normal initialization handoff preserved");
          } else {
            check(actual.get()==expected, "original initializing failure preserved");
            check(owner.isClosed() && !owner.isRebuildReady(token)
                && owner.getPendingTransition()==null, "failed initialization cannot authorize rebuild");
            reject(()->owner.rebuildTransport(token,(o,e)->{}), "DISC_OWNER_CLOSED");
          }
        }
      }
    }
    // Repeated real VM allocate/release cycles exceed native registry capacity.
    for(int i=0;i<24;i++){
      try(HdmvNavigationOwner owner=new HdmvNavigationOwner(disc)){
        owner.initialTransport((o,e)->{}).periodReleased();
        check(owner.isClosed(),"native owner release cycle "+i);
      }
    }
    System.out.println("PASS_HDMV_PERIOD_OWNERSHIP checks="+checks+" REAL_NOP_TITLE_HANDOFF_CHECKED_SEEK_NEGATIVE_NOT_ANDROID");
  }
}
