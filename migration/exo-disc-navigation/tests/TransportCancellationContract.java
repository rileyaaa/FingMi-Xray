// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import android.net.Uri;
import androidx.media3.datasource.DataSpec;
import java.io.File;
import java.io.InterruptedIOException;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Real JNI, authored disc; cancel on another thread never touches loader callbacks. */
public final class TransportCancellationContract {
  private static int checks;
  private static void check(boolean ok, String why) {
    checks++;
    if (!ok) throw new AssertionError(why);
  }
  public static void main(String[] args) throws Exception {
    File disc = new File(args[0]).getCanonicalFile();
    DataSpec spec = new DataSpec(Uri.fromFile(disc), 0, -1);
    HdmvNavigationDataSource unopened = new HdmvNavigationDataSource(disc, (o,e)->{});
    unopened.cancel();
    try { unopened.open(spec); throw new AssertionError("cancel before open accepted"); }
    catch (InterruptedIOException expected) { check(true, "pre-open cancellation"); }
    unopened.close();
    CountDownLatch entered = new CountDownLatch(1), retired = new CountDownLatch(1);
    AtomicReference<Throwable> failure = new AtomicReference<>();
    HdmvNavigationDataSource source = new HdmvNavigationDataSource(disc, (owner,event)->{
      entered.countDown();
      try {
        if (!retired.await(5, TimeUnit.SECONDS)) throw new AssertionError("cancel blocked");
      } catch (InterruptedException e) { throw new InterruptedIOException("fixture interrupted"); }
    });
    DataSourceContract.Transfers transfer = new DataSourceContract.Transfers();
    source.addTransferListener(transfer);
    Thread loader = new Thread(()->{
      try {
        source.open(spec);
        source.read(new byte[188], 0, 188);
        failure.set(new AssertionError("retired read returned bytes"));
      } catch (InterruptedIOException expected) {
        if (!expected.getMessage().contains("RETIRED")) failure.set(expected);
      } catch (Throwable e) { failure.set(e); }
      finally { source.close(); }
    });
    loader.start();
    try {
      check(entered.await(5, TimeUnit.SECONDS), "actual event before cancellation");
      source.cancel();
      check(transfer.end == 0, "no foreign-thread transfer end");
      try { source.send(HdmvNavigationSession.Action.MENU, 0); throw new AssertionError("retired command accepted"); }
      catch (InterruptedIOException expected) { check(true, "retired command rejected"); }
    } finally { retired.countDown(); }
    loader.join(5000);
    check(!loader.isAlive() && failure.get() == null, "loader retirement: " + failure.get());
    check(transfer.start == 1 && transfer.end == 1 && transfer.bytes == 0, "exact loader-owned transfer end");
    source.cancel();
    source.close();
    check(transfer.end == 1, "idempotent retirement");
    System.out.println("PASS_HDMV_CROSS_THREAD_CANCELLATION checks="+checks+" ACTUAL_LINUX_JNI_NOT_ANDROID");
  }
}
