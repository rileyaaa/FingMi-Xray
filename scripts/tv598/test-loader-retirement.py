#!/usr/bin/env python3
"""Current bounded queue and real SpiderLoader; synthetic plugin latches, no Android."""
from pathlib import Path
import subprocess,tempfile
R=Path(__file__).resolve().parents[2]
loader=R/'tv/overrides/app/src/main/java/com/fongmi/android/tv/api/loader'
java=r'''
package com.fongmi.android.tv.api.loader;
import java.util.*;import java.util.concurrent.*;import java.util.concurrent.atomic.*;
import com.github.catvod.crawler.Spider;
public class RetirementHarness {
 static int checks;static void yes(boolean v){checks++;if(!v)throw new AssertionError("check="+checks);}
 static void await(CountDownLatch l)throws Exception{if(!l.await(4,TimeUnit.SECONDS))throw new AssertionError("latch timeout");}
 static void block(CountDownLatch l){boolean interrupted=false;for(;;)try{l.await();break;}catch(InterruptedException e){interrupted=true;}if(interrupted)Thread.currentThread().interrupt();}
 static class Loader extends SpiderLoader{Spider add(String key,Spider s){return load(key,null,"",()->s);}}
 static class Value extends Spider{AtomicInteger close=new AtomicInteger(),destroy=new AtomicInteger();public void close(){close.incrementAndGet();}public void destroy(){destroy.incrementAndGet();}}
 static void queue()throws Exception{
  var q=new TvLoaderRetirement();var release=new CountDownLatch(1);var entered=new CountDownLatch(2);var drained=new CountDownLatch(34);AtomicInteger swaps=new AtomicInteger();
  Runnable stuck=()->{entered.countDown();block(release);};yes(q.submit(List.of(stuck,stuck),false,swaps::incrementAndGet));await(entered);
  List<Runnable>batch=new ArrayList<>();for(int i=0;i<30;i++)batch.add(drained::countDown);yes(q.submit(batch,false,swaps::incrementAndGet));
  yes(!q.submit(List.of(()->{}),false,swaps::incrementAndGet));yes(swaps.get()==2);
  yes(q.submit(List.of(drained::countDown,drained::countDown,drained::countDown,drained::countDown),true,swaps::incrementAndGet));
  yes(!q.submit(List.of(()->{}),true,swaps::incrementAndGet));yes(swaps.get()==3);
  // An independent ordinary request executor remains usable while both cleanup workers are blocked.
  ExecutorService ordinary=Executors.newSingleThreadExecutor();try{yes(ordinary.submit(()->42).get(2,TimeUnit.SECONDS)==42);}finally{ordinary.shutdownNow();}
  release.countDown();await(drained);var finalJob=new CountDownLatch(1);yes(q.submit(List.of(finalJob::countDown),false,swaps::incrementAndGet));await(finalJob);
 }
 static void detach()throws Exception{
  var old=new Loader();var v=new Value();yes(old.add("old",v)==v);old.detachForRetirement();
  try{old.add("other",new Value());throw new AssertionError("old loader reopened");}catch(CancellationException expected){checks++;}
  yes(v.close.get()==0&&v.destroy.get()==0); // no plugin cleanup on detach caller
  old.destroy();yes(v.close.get()==1&&v.destroy.get()==1);old.destroy();yes(v.close.get()==1&&v.destroy.get()==1);
  var fresh=new Loader();Value n=new Value();yes(fresh.add("old",n)==n&&n.close.get()==0);fresh.destroy();
 }
 static void monitor()throws Exception{
  Loader old=new Loader();CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);
  Thread holder=new Thread(()->{synchronized(old){entered.countDown();block(release);}});holder.setDaemon(true);holder.start();await(entered);
  FutureTask<Void> detach=new FutureTask<>(()->{old.detachForRetirement();return null;});Thread caller=new Thread(detach);caller.setDaemon(true);caller.start();
  try{detach.get(1,TimeUnit.SECONDS);checks++;}finally{release.countDown();}holder.join(2000);caller.join(2000);old.destroy();
 }
 static void isolated()throws Exception{
  var q=new TvLoaderRetirement();var block=new CountDownLatch(1);var entered=new CountDownLatch(1);var otherDone=new CountDownLatch(1);var stuckDone=new CountDownLatch(1);
  var stuck=new Loader();var other=new Loader();Value one=new Value(){public void close(){super.close();entered.countDown();block(block);}};Value two=new Value();stuck.add("x",one);other.add("x",two);
  yes(q.submit(List.of(()->{stuck.destroy();stuckDone.countDown();},()->{other.destroy();otherDone.countDown();}),false,()->{stuck.detachForRetirement();other.detachForRetirement();}));
  await(entered);await(otherDone);yes(two.close.get()==1&&two.destroy.get()==1&&one.destroy.get()==0);block.countDown();await(stuckDone);yes(one.close.get()==1&&one.destroy.get()==1);
 }
 static void late()throws Exception{
  var old=new Loader();var entered=new CountDownLatch(1);var release=new CountDownLatch(1);var finished=new CountDownLatch(1);AtomicBoolean rejected=new AtomicBoolean();
  Value value=new Value(){public void init(android.content.Context c,String e){entered.countDown();block(release);}};
  Thread t=new Thread(()->{try{old.add("late",value);}catch(CancellationException expected){rejected.set(true);}finally{finished.countDown();}});t.setDaemon(true);t.start();await(entered);
  old.detachForRetirement();old.destroy();yes(value.close.get()==0&&value.destroy.get()==0);release.countDown();await(finished);yes(rejected.get()&&value.close.get()==1&&value.destroy.get()==1);
 }
 public static void main(String[]args)throws Exception{queue();detach();monitor();isolated();late();System.out.println("TV598_LOADER_RETIREMENT "+checks+" CHECKS REAL_THREADS_SYNTHETIC_PLUGINS_NOT_ANDROID");}
}
'''
with tempfile.TemporaryDirectory(prefix='tv598-retirement-')as folder:
 root=Path(folder);files=[]
 fixtures={'android/content/Context.java':'package android.content;public class Context{}',
 'com/fongmi/android/tv/exception/SpiderLoadException.java':'package com.fongmi.android.tv.exception;public class SpiderLoadException extends RuntimeException{public SpiderLoadException(Throwable t){super(t);}}',
 'com/github/catvod/crawler/Spider.java':'package com.github.catvod.crawler;public class Spider{public void init(android.content.Context c,String e)throws Exception{}public void close(){}public void destroy(){}}',
 'com/fongmi/android/tv/api/loader/RetirementHarness.java':java}
 for name,text in fixtures.items():
  p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);files.append(p)
 files+=[loader/'TvLoaderRetirement.java',loader/'SpiderLoader.java']
 subprocess.run(['javac','--release','21','-d',str(root/'classes'),*map(str,files)],check=True)
 subprocess.run(['java','-cp',str(root/'classes'),'com.fongmi.android.tv.api.loader.RetirementHarness'],check=True,timeout=25)
 # Removing immediate admission closure must reopen the stale generation and fail.
 actual=(loader/'SpiderLoader.java').read_text();before='        closed = true;\n    }\n\n    public final void clear()';assert actual.count(before)==1
 p=root/'SpiderLoader.java';p.write_text(actual.replace(before,'    }\n\n    public final void clear()'))
 subprocess.run(['javac','--release','21','-d',str(root/'bad'),*map(str,files[:-1]),str(p)],check=True)
 bad=subprocess.run(['java','-cp',str(root/'bad'),'com.fongmi.android.tv.api.loader.RetirementHarness'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25)
 assert bad.returncode and 'old loader reopened'in bad.stdout,bad.stdout
 print('TV598_LOADER_DETACH_NEGATIVE_REJECTED')
 actual=(loader/'TvLoaderRetirement.java').read_text();before='if (jobs.size() > limit - outstanding) return false;';assert actual.count(before)==1
 q=root/'TvLoaderRetirement.java';q.write_text(actual.replace(before,'if (false) return false;'))
 subprocess.run(['javac','--release','21','-d',str(root/'unbounded'),*map(str,files[:-2]),str(loader/'SpiderLoader.java'),str(q)],check=True)
 bad=subprocess.run(['java','-cp',str(root/'unbounded'),'com.fongmi.android.tv.api.loader.RetirementHarness'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=25)
 assert bad.returncode and 'AssertionError'in bad.stdout,bad.stdout
 print('TV598_LOADER_CAPACITY_NEGATIVE_REJECTED')
base=(loader/'BaseLoader.java').read_text()
assert 'Task.execute('not in base and 'retiredLoaders'not in base
assert 'retirement.submit(jobs, exiting,'in base and 'loader.detachForRetirement();'in base and 'loader.destroy();'in base
print('TV598_LOADER_WIRING_SOURCE_CHECK_ONLY')
