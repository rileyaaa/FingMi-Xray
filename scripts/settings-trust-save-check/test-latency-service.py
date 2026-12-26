"""Host-only lifecycle checks of the actual service/client with in-process messenger doubles."""
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy,subprocess

HERE=Path(__file__).resolve().parent
checks=runpy.run_path(str(HERE/"check-latency.py"))
checks["verify_boundary"]()
src=(checks["TV"]/"TvLatencyService.java").read_text()
src="\n".join(l for l in src.splitlines() if not l.startswith(("package ","import android.")))
host=r"""
import java.util.*;
import java.util.concurrent.*;
import java.io.*;

class Process {static int myUid(){return 42;}}
class RemoteException extends Exception {}
class ComponentName {}
class Intent {Intent(Context app,Class<?> type){if(type!=TvLatencyService.class)throw new AssertionError();}}
class Looper {
    static final Looper main=new Looper();
    static Looper getMainLooper(){return main;}
    static Looper myLooper(){return null;}
}
class Handler {
    interface Callback {boolean handle(Message m);}
    Callback callback;
    Handler(Looper l){}
    Handler(Looper l,Callback callback){this.callback=callback;}
    static final ExecutorService loop=Executors.newSingleThreadExecutor();
    void post(Runnable r){loop.execute(r);}
}
class Bundle {
    Map<String,Object> values=new HashMap<>();
    void putString(String name,String s){values.put(name,s);}
    void putBoolean(String name,boolean b){values.put(name,b);}
    String getString(String k){return (String)values.get(k);}
    boolean getBoolean(String k){return (Boolean)values.get(k);}
}
class Message {
    int sendingUid=42,what,arg1;
    Messenger replyTo;
    Bundle data=new Bundle();
    Bundle getData(){return data;}
    static Message obtain(Object h,int w){return obtain(h,w,0,0);}
    static Message obtain(Object h,int w,int a,int b){Message m=new Message();m.what=w;m.arg1=a;return m;}
}
class IBinder {
    Handler handler;
    interface DeathRecipient {void binderDied();}
    volatile DeathRecipient death;
    void linkToDeath(DeathRecipient d,int f)throws RemoteException {death=d;}
    boolean unlinkToDeath(DeathRecipient d,int f){if(death!=d)throw new AssertionError();death=null;return true;}
}
class Messenger {
    IBinder binder;
    Messenger(Handler h){binder=new IBinder();binder.handler=h;}
    Messenger(IBinder b){binder=b;}
    IBinder getBinder(){return binder;}
    void send(Message m)throws RemoteException {
        if(m.replyTo!=null)Context.reply=m.replyTo.getBinder();
        Handler h=binder.handler; h.post(()->h.callback.handle(m));
    }
}
interface ServiceConnection {
    void onServiceConnected(ComponentName n,IBinder b);
    void onServiceDisconnected(ComponentName n);
    void onBindingDied(ComponentName n);
    void onNullBinding(ComponentName n);
}
class Service {
    public IBinder onBind(Intent i){return null;}
    public boolean onUnbind(Intent i){return false;}
    public void onDestroy(){}
}
class Context {
    static final int BIND_AUTO_CREATE=1;
    static volatile IBinder reply;
    volatile ServiceConnection client;
    TvLatencyService service=new TvLatencyService();
    CountDownLatch unbound=new CountDownLatch(1);
    Context getApplicationContext(){return this;}
    boolean bindService(Intent i,ServiceConnection c,int flags){
        client=c;
        Handler.loop.execute(()->{
            if(Main.mode.equals("died"))c.onBindingDied(null);
            else if(Main.mode.equals("null"))c.onNullBinding(null);
            else c.onServiceConnected(null,service.onBind(i));
        });return true;
    }
    void unbindService(ServiceConnection c){
        if(client!=c)throw new AssertionError();
        service.onUnbind(null);service.onDestroy();unbound.countDown();
    }
}
class TvXraySettings {
    interface Measurement {long measure(String l,String p,boolean u,boolean f)throws Exception;void cancel();boolean cancelled();}
}
class TvLatencyCheck {
    static CountDownLatch entered=new CountDownLatch(1),cancelled=new CountDownLatch(1);
    void cancel(){cancelled.countDown();}
    long measure(String link,String pin,boolean udp,boolean fragment)throws Exception {
        if(!"draft".equals(link)||!"pin".equals(pin)||!udp||fragment)throw new AssertionError();
        entered.countDown();
        return switch(Main.mode){
            case "pass" -> 27;
            case "zero" -> 0;
            case "oversize" -> 10000;
            case "timeout" -> throw new InterruptedIOException();
            case "native" -> throw new UnsatisfiedLinkError();
            case "cancel","death","disconnect" -> {Main.waitFor(cancelled);yield 81;}
            default -> throw new AssertionError();
        };
    }
}
class Main {
    static String mode;
    static void waitFor(CountDownLatch latch)throws Exception {if(!latch.await(3,TimeUnit.SECONDS))throw new AssertionError(mode);}
    public static void main(String[] a)throws Exception {
        mode=a[0];Context c=new Context();var task=new TvLatencyService.Request(c);
        if(mode.equals("before"))task.cancel();
        var result=CompletableFuture.supplyAsync(()->{
            try{return task.measure("draft","pin",true,false);}
            catch(InterruptedIOException timeout){return -2L;}
            catch(IOException lost){return -1L;}
        });
        if(Set.of("cancel","death","disconnect").contains(mode)){
            waitFor(TvLatencyCheck.entered);
            if(mode.equals("cancel"))task.cancel();
            if(mode.equals("disconnect"))c.client.onServiceDisconnected(null);
            if(mode.equals("death")){Context.reply.death.binderDied();waitFor(TvLatencyCheck.cancelled);task.cancel();}
            waitFor(TvLatencyCheck.cancelled);
        }
        long expected=switch(mode){case "pass"->27; case "zero"->0; case "timeout"->-2; default->-1;};
        if(result.get(4,TimeUnit.SECONDS)!=expected)throw new AssertionError(mode);
        if(mode.equals("before")){if(c.client!=null)throw new AssertionError();}
        else waitFor(c.unbound);
        if(Set.of("before","died","null").contains(mode)&&TvLatencyCheck.entered.getCount()==0)throw new AssertionError();
        System.exit(0);
    }
}
"""
cases="pass zero oversize timeout native cancel death disconnect before died null".split()
with TemporaryDirectory() as td:
    p=Path(td)/"TvLatencyService.java"
    imports,doubles=host.split("class Process",1)
    p.write_text(imports+src+"\nclass Process"+doubles)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
    for case in cases:
        subprocess.run(["java","-cp",td,"Main",case],check=True,timeout=8)
print("TV_LATENCY_SERVICE host only",len(cases))
