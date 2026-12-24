import java.util.concurrent.*;
import com.fongmi.android.tv.bean.History;
class StoreLockHarness {
 static void check(boolean b,String s){if(!b)throw new AssertionError(s);}
 static void await(CountDownLatch l){try{if(!l.await(3,TimeUnit.SECONDS))throw new AssertionError("fixture timeout");}catch(InterruptedException e){throw new AssertionError(e);}}
 public static void main(String[] args)throws Exception{
  var owner=History.captureStoreAccess();
  CountDownLatch readStarted=new CountDownLatch(1),releaseRead=new CountDownLatch(1),writerStarted=new CountDownLatch(1),committed=new CountDownLatch(1);
  java.util.concurrent.atomic.AtomicReference<Throwable> error=new java.util.concurrent.atomic.AtomicReference<>();
  Thread reader=new Thread(()->{try{check(owner.use(()->{readStarted.countDown();await(releaseRead);return true;}),"reader rejected");}catch(Throwable e){error.set(e);}});
  Thread writer=new Thread(()->{try{writerStarted.countDown();History.restoreHistoryStore(committed::countDown);}catch(Throwable e){error.set(e);}});
  reader.start();await(readStarted);writer.start();await(writerStarted);
  check(!committed.await(100,TimeUnit.MILLISECONDS),"restore committed inside owned delete");
  releaseRead.countDown();reader.join(3000);writer.join(3000);check(!reader.isAlive()&&!writer.isAlive()&&error.get()==null&&committed.getCount()==0,"threads failed");
  check(!owner.isCurrent()&&!owner.use(()->{throw new AssertionError("retired owner executed");}),"old store survived restore");
  var fresh=History.captureStoreAccess();check(fresh.isCurrent()&&fresh.use(()->true),"new store unavailable");
  try{History.restoreHistoryStore(()->{throw new IllegalStateException("simulated transaction failure");});}catch(IllegalStateException expected){}
  check(fresh.isCurrent()&&fresh.use(()->true),"rolled-back restore retired valid store");
  System.out.println("TV_CONFIG_HISTORY_REAL_STORE_LOCK 4/4");
 }
}
