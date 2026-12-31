// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.ui.danmaku;

import android.net.Uri;
import android.os.Handler;
import android.os.SystemClock;
import androidx.media3.ui.danmaku.fetcher.Fetcher;
import java.io.IOException;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.*;
import okhttp3.Dispatcher;
import okhttp3.OkHttpClient;

/** Bounded window loader. Every session owns its dispatcher, futures and publication.
 * Main-thread methods; network parsing stays on the provided worker. */
final class SegmentedDanmakuLoader implements AutoCloseable {
    private final Handler main;
    private final ExecutorService worker;
    private final OkHttpClient client;
    private final LongSupplier position;
    private final Consumer<List<Danmaku>> deliver;
    private final Consumer<Exception> errors;
    private final TreeMap<Integer,List<Danmaku>> cache = new TreeMap<>();
    private final Map<Integer,Long> retryAt = new HashMap<>();
    private final Runnable tick = this::pump;
    private volatile boolean closed;
    private Fetcher.Session session;
    private Future<?> pending;
    private int count, duration, loading = -1;
    private final Object lock = new Object();

    SegmentedDanmakuLoader(Handler main, ExecutorService worker, OkHttpClient client,
            LongSupplier position, Consumer<List<Danmaku>> deliver, Consumer<Exception> errors) {
        this.main=main;this.worker=worker;
        // Never cancel a playback request sharing the caller's dispatcher.
        this.client=client.newBuilder().dispatcher(new Dispatcher()).build();
        this.position=position;this.deliver=deliver;this.errors=errors;
    }

    void start(Fetcher fetcher,Uri uri,long durationMs) {
        pending=worker.submit(()->{
            Fetcher.Session created=null;
            try {
                created=fetcher.prepare(uri,client,durationMs);
                if(created==null||created.segmentCount()<1||created.segmentCount()>10000
                        ||created.segmentDurationMs()<1)
                    throw new IOException("Invalid comment segment bounds");
                synchronized(lock){
                    if(closed){created.release();return;}
                    session=created;
                }
                int total=created.segmentCount(),length=created.segmentDurationMs();
                main.post(()->{
                    if(closed)return;
                    count=total;duration=length;pending=null;pump();
                });
            }catch(IOException|RuntimeException e){
                if(created!=null)created.release();
                main.post(()->{if(!closed){pending=null;errors.accept(e);}});
            }
        });
    }

    private int at(long timeMs) {
        return (int)Math.max(1,Math.min(count,Math.max(0,timeMs)/duration+1));
    }
    private void pump(){
        main.removeCallbacks(tick);
        if(closed||duration<=0||pending!=null)return;
        int now=at(position.getAsLong());
        int chosen=-1;
        for(int n:new int[]{now,now+1,now+2,now-1})
            if(n>=1&&n<=count&&!cache.containsKey(n)&&retryAt.getOrDefault(n,0L)<=SystemClock.uptimeMillis()){
                chosen=n;break;
            }
        if(chosen<0){main.postDelayed(tick,800);return;}
        final int number=chosen;loading=number;
        Fetcher.Session owner;
        synchronized(lock){owner=session;}
        if(owner==null)return;
        pending=worker.submit(()->{
            List<Danmaku> data=null;Exception failure=null;
            try{
                data=owner.fetchSegment(number);
                if(data==null||data.size()>100000)throw new IOException("Invalid comment segment size");
                data=List.copyOf(data);
            }catch(IOException|RuntimeException e){failure=e;}
            List<Danmaku> result=data;Exception error=failure;
            main.post(()->{
                if(closed||loading!=number)return;
                pending=null;loading=-1;
                if(error!=null){
                    retryAt.put(number,SystemClock.uptimeMillis()+30_000);
                    errors.accept(error);
                }else{
                    cache.put(number,result);retryAt.remove(number);
                    int current=at(position.getAsLong());
                    while(cache.size()>8||cache.values().stream().mapToLong(List::size).sum()>100000){
                        int low=cache.firstKey(),high=cache.lastKey();
                        // Retain the current window in preference to distant seek history.
                        cache.remove(Math.abs(low-current)>Math.abs(high-current)?low:high);
                    }
                    ArrayList<Danmaku> joined=new ArrayList<>();
                    for(var rows:cache.values())joined.addAll(rows);
                    joined.sort(Comparator.comparingLong(row->row.timeMs));
                    deliver.accept(List.copyOf(joined));
                }
                if(!closed)pump();
            });
        });
    }

    @Override public void close(){
        Fetcher.Session old;
        synchronized(lock){if(closed)return;closed=true;old=session;session=null;}
        main.removeCallbacks(tick);
        if(pending!=null)pending.cancel(true);
        pending=null;client.dispatcher().cancelAll();
        if(old!=null)old.release();
        cache.clear();retryAt.clear();
    }
}
