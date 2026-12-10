// SPDX-License-Identifier: GPL-3.0-only
package android.os;
public final class Looper {
    private record Entry(long at,long id,Runnable action) {}
    private static final java.util.PriorityQueue<Entry> work=new java.util.PriorityQueue<>(
        java.util.Comparator.comparingLong(Entry::at).thenComparingLong(Entry::id));
    private static final Looper MAIN=new Looper();
    private final Thread thread=Thread.currentThread();
    public Thread getThread(){return thread;}
    public static Looper myLooper(){return Thread.currentThread()==MAIN.thread?MAIN:null;}
    private static long now,id;
    public static Looper getMainLooper(){return MAIN;}
    public static long now(){return now;}
    static void post(Runnable action,long ms){work.add(new Entry(now+ms,++id,action));}
    static void remove(Runnable action){work.removeIf(entry->entry.action==action);}
    public static void to(long until){
        if(until<now) throw new AssertionError("clock went backwards: "+until);
        int delivered=0;
        while(!work.isEmpty() && work.peek().at<=until){
            if(++delivered>1000) throw new AssertionError("unbounded callback scheduling");
            var entry=work.remove(); now=entry.at;
            entry.action.run();
        }
        now=until;
    }
    public static int queued(){return work.size();}
}
