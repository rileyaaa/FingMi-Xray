"""Actual XrayService/GenerationGate JVM regression; Binder and native bridge are doubles."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "xray/src/main/java/com/fingmi/xray"
FIXTURES = {
    "android/app/Service.java": """package android.app;
public class Service {
 public void onCreate() {}
 public android.os.IBinder onBind(android.content.Intent intent) { return null; }
 public void onDestroy() {}
}""",
    "android/content/Intent.java": "package android.content; public class Intent {}",
    "android/os/IBinder.java": "package android.os; public interface IBinder {}",
    "android/os/RemoteException.java": "package android.os; public class RemoteException extends Exception {}",
    "android/os/Process.java": """package android.os;
public class Process { public static int kills; public static int myPid(){return 1;}
 public static void killProcess(int pid){kills++;} }""",
    "org/json/JSONObject.java": "package org.json; public class JSONObject {}",
    "com/fingmi/xray/core/LibXrayBridge.java": """package com.fingmi.xray.core;
import org.json.JSONObject;
public class LibXrayBridge {
 public static volatile boolean running;
 public static volatile int stops;
 public static volatile int port;
 public int getFreePort(){return port;}
 public void validateConfig(JSONObject config){}
 public long testLatency(JSONObject config,String tag){return 1;}
 public void run(JSONObject config){running=true;}
 public boolean isRunning(){return running;}
 public void stop(){stops++;running=false;}
}""",
    "com/fingmi/xray/security/XrayCertificatePins.java": """package com.fingmi.xray.security;
public class XrayCertificatePins {
 public static XrayCertificatePins remote(Object service){return new XrayCertificatePins();}
}""",
    "com/fingmi/xray/security/XraySecureClient.java": """package com.fingmi.xray.security;
public class XraySecureClient {
 public static void requireReady(Object service){}
 public static boolean ownsDelete(Object service,String token){throw new AssertionError("unexpected RESET_SECURITY in owner contract");}
 public static void completeDelete(Object service,String token){throw new AssertionError("unexpected deletion in owner contract");}
}""",
    "com/fingmi/xray/security/XrayShareLinkSecurity.java": """package com.fingmi.xray.security;
public class XrayShareLinkSecurity {
 public XrayShareLinkSecurity(com.fingmi.xray.core.LibXrayBridge bridge,XrayCertificatePins pins){}
}""",
    "com/fingmi/xray/config/XrayConfigFactory.java": """package com.fingmi.xray.config;
public class XrayConfigFactory {
 public static final String PROXY_TAG="fixture";
 public static int checks;
 public void checkForSave(String link,boolean udp,boolean fragment){checks++;if(link.equals("rejected"))throw new IllegalStateException("fixture invalid");}
 public XrayConfigFactory(com.fingmi.xray.core.LibXrayBridge bridge,com.fingmi.xray.security.XrayShareLinkSecurity security){}
 public PreparedConfig prepare(int port,String link,boolean udp,boolean fragment){return new PreparedConfig();}
 public static class PreparedConfig {
  public org.json.JSONObject config(){return new org.json.JSONObject();}
  public void commitTrust(){}
 }
}""",
    "com/fingmi/xray/service/ServiceOwnershipContract.java": """package com.fingmi.xray.service;
import com.fingmi.xray.core.LibXrayBridge;
import java.util.*;
import java.net.*;
import java.io.*;
import java.util.concurrent.*;

public final class ServiceOwnershipContract {
 record Event(long id,int op,boolean ok) {}
 static final class Callback implements IXrayCallback {
  final List<Event> events=new CopyOnWriteArrayList<>();
  public void onResult(long id,int op,boolean ok,int port,long latency,String message){
   events.add(new Event(id,op,ok));
  }
  long count(long id,int op,boolean ok){return events.stream().filter(e->e.equals(new Event(id,op,ok))).count();}
 }
 static void check(boolean ok,String message){if(!ok)throw new AssertionError(message);}
 static void drain(ScheduledExecutorService executor)throws Exception{
  executor.submit(()->{}).get(5,TimeUnit.SECONDS);
 }
 static final class LoopbackSocks implements AutoCloseable {
  final ServerSocket server=new ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"));
  final Thread worker;
  volatile boolean reject;
  LoopbackSocks()throws IOException {
   worker=new Thread(()->{
    while(!server.isClosed()){
     try(Socket peer=server.accept()){
      peer.setSoTimeout(500);
      byte[] hello=peer.getInputStream().readNBytes(3);
      if(Arrays.equals(hello,new byte[]{5,1,0}))peer.getOutputStream().write(new byte[]{5,(byte)(reject?255:0)});
     }catch(IOException ignored){if(server.isClosed())return;}
    }
   });
   worker.setDaemon(true);worker.start();
  }
  public void close()throws IOException{server.close();}
 }
 static void health(XrayService service,ScheduledExecutorService executor)throws Exception{
  var check=XrayService.class.getDeclaredMethod("checkCoreHealth");check.setAccessible(true);
  executor.submit(()->{try{check.invoke(service);}catch(ReflectiveOperationException e){throw new RuntimeException(e);}}).get(5,TimeUnit.SECONDS);
 }
 public static void main(String[] args)throws Exception{
  XrayService service=new XrayService();
  service.onCreate();
  var field=XrayService.class.getDeclaredField("executor");field.setAccessible(true);
  var executor=(ScheduledExecutorService)field.get(service);
  try(LoopbackSocks socks=new LoopbackSocks()){
   LibXrayBridge.port=socks.server.getLocalPort();
   var api=(IXrayService)service.onBind(null);
   Callback old=new Callback(), replacement=new Callback(), stop=new Callback(), settings=new Callback();
   api.start(10,"owned-fixture",false,false,old);drain(executor);
   check(old.count(10,XrayOperation.START,true)==1&&LibXrayBridge.running,"initial START");
   int stops=LibXrayBridge.stops;
   api.checkSave(11,"schema-fixture",false,false,settings);drain(executor);
   check(settings.count(11,XrayOperation.CHECK_SAVE,true)==1&&LibXrayBridge.running&&LibXrayBridge.stops==stops,"offline check interfered with active owner");
   api.checkSave(12,"rejected",false,false,settings);drain(executor);
   check(settings.count(12,XrayOperation.CHECK_SAVE,false)==1&&com.fingmi.xray.config.XrayConfigFactory.checks==2,"schema rejection or call missing");
   api.test(13,"owned-fixture",false,false,settings);
   api.cancel(XrayOperation.TEST,13);drain(executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==stops&&android.os.Process.kills==0,"settings cancelled live owner");
   // Hold the actual serial executor: the new START is admitted but cannot
   // execute before its own STOP is admitted. The physical Core is still 10.
   CountDownLatch entered=new CountDownLatch(1), release=new CountDownLatch(1);
   executor.execute(()->{entered.countDown();try{release.await(5,TimeUnit.SECONDS);}
       catch(InterruptedException e){Thread.currentThread().interrupt();}});
   check(entered.await(5,TimeUnit.SECONDS),"serial executor barrier");
   try{api.start(20,"owned-fixture",false,false,replacement);api.stop(21,20,stop);}
   finally{release.countDown();}
   drain(executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==stops&&stop.count(21,XrayOperation.STOP,true)==1,"queued STOP retired unrelated physical owner");
   check(replacement.count(20,XrayOperation.START,false)==1,"superseded START result");
   check(old.count(10,XrayOperation.CORE_LOST,false)==0,"queued STOP notified retained owner");
   health(service,executor);
   check(LibXrayBridge.running&&old.count(10,XrayOperation.CORE_LOST,false)==0,"healthy retained owner not preserved");
   api.cancel(XrayOperation.STOP,21);drain(executor);
   check(LibXrayBridge.running&&android.os.Process.kills==0,"cancelled queued STOP killed retained Core");
   api.stop(22,10,stop);drain(executor);
   check(!LibXrayBridge.running&&stop.count(22,XrayOperation.STOP,true)==1
       &&old.count(10,XrayOperation.CORE_LOST,false)==1,"retained original START token could not stop Core");
   Callback current=new Callback();
   api.start(30,"owned-fixture",false,false,current);drain(executor);
   int before=LibXrayBridge.stops;
   api.stop(31,10,stop);drain(executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==before&&stop.count(31,XrayOperation.STOP,true)==1,"stale STOP touched replacement");
   check(current.count(30,XrayOperation.CORE_LOST,false)==0,"stale STOP retired current callback");
   // Old physical A STOP admitted after newer START, but before its serial
   // execution, must not supersede that newer START.
   CountDownLatch entered2=new CountDownLatch(1), release2=new CountDownLatch(1);
   executor.execute(()->{entered2.countDown();try{release2.await(5,TimeUnit.SECONDS);}
       catch(InterruptedException e){Thread.currentThread().interrupt();}});
   check(entered2.await(5,TimeUnit.SECONDS),"second serial barrier");
   Callback next=new Callback();
   try{api.start(40,"owned-fixture",false,false,next);api.stop(41,30,stop);}
   finally{release2.countDown();}
   drain(executor);
   check(next.count(40,XrayOperation.START,true)==1&&LibXrayBridge.running
       &&next.count(40,XrayOperation.CORE_LOST,false)==0,"old STOP superseded queued replacement");
   // Binder still responds but native Core has died: no SOCKS grace period.
   int nativeStops=LibXrayBridge.stops;
   LibXrayBridge.running=false;health(service,executor);
   check(!LibXrayBridge.running&&LibXrayBridge.stops==nativeStops+1
       &&next.count(40,XrayOperation.CORE_LOST,false)==1,"live Binder native loss not notified");
   health(service,executor);
   check(LibXrayBridge.stops==nativeStops+1
       &&next.count(40,XrayOperation.CORE_LOST,false)==1,"duplicate native loss");
   Callback portOwner=new Callback();
   api.start(50,"owned-fixture",false,false,portOwner);drain(executor);
   int portStops=LibXrayBridge.stops;
   health(service,executor);
   check(LibXrayBridge.running&&portOwner.count(50,XrayOperation.CORE_LOST,false)==0,"healthy owned SOCKS retired");
   // The real loopback server rejects two greetings; neither may retire the Core.
   socks.reject=true;
   health(service,executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==portStops
       &&portOwner.count(50,XrayOperation.CORE_LOST,false)==0,"first SOCKS failure retired owner");
   health(service,executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==portStops
       &&portOwner.count(50,XrayOperation.CORE_LOST,false)==0,"second SOCKS failure retired owner");
   socks.reject=false;health(service,executor);
   socks.reject=true;health(service,executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==portStops
       &&portOwner.count(50,XrayOperation.CORE_LOST,false)==0,"successful SOCKS probe did not reset failures");
   health(service,executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==portStops
       &&portOwner.count(50,XrayOperation.CORE_LOST,false)==0,"second SOCKS failure after recovery retired owner");
   // Replace the owner with two failures pending, deliberately keeping the same port.
   Callback newPortOwner=new Callback();
   api.start(60,"owned-fixture",false,false,newPortOwner);drain(executor);
   check(LibXrayBridge.running&&newPortOwner.count(60,XrayOperation.START,true)==1
       &&portOwner.count(50,XrayOperation.CORE_LOST,false)==1,"SOCKS owner replacement failed");
   int newPortStops=LibXrayBridge.stops;
   health(service,executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==newPortStops
       &&newPortOwner.count(60,XrayOperation.CORE_LOST,false)==0,"new owner inherited SOCKS failures");
   health(service,executor);
   check(LibXrayBridge.running&&LibXrayBridge.stops==newPortStops
       &&newPortOwner.count(60,XrayOperation.CORE_LOST,false)==0,"second SOCKS failure retired replacement");
   // Third consecutive failure: the actual listener is now closed.
   socks.close();health(service,executor);
   check(!LibXrayBridge.running&&LibXrayBridge.stops==newPortStops+1
       &&newPortOwner.count(60,XrayOperation.CORE_LOST,false)==1,"live Core lost SOCKS not retired");
   health(service,executor);
   check(LibXrayBridge.stops==newPortStops+1
       &&newPortOwner.count(60,XrayOperation.CORE_LOST,false)==1
       &&portOwner.count(50,XrayOperation.CORE_LOST,false)==1,"duplicate SOCKS loss");
   check(android.os.Process.kills==0,"unrelated private process reset");
  }finally{executor.shutdownNow();}
  System.out.println("PASS_XRAY_ACTUAL_SERVICE_OWNER_STOP_SETTINGS_HEALTH_JVM_DOUBLES LOCAL_SOCKS_REAL_SOCKET");
 }
}""",
}


def compile_and_run(service_text, tmp):
    root = Path(tmp)
    files = dict(FIXTURES)
    # Derive the two simple Java fixture interfaces from the actual AIDL.
    # Real generated Binder/JNI still requires the Android build/device.
    aidl = SRC.parents[3] / "aidl/com/fingmi/xray/service"
    for name in ("IXrayCallback", "IXrayService"):
        data = (aidl / (name + ".aidl")).read_text(encoding="utf-8")
        anchor = "interface " + name + " {"
        assert data.count(anchor) == 1 and data.rstrip().endswith("}")
        suffix = (" extends android.os.IBinder {" if name == "IXrayService" else " {")
        data = data.replace(anchor, "public interface " + name + suffix)
        if name == "IXrayService":
            data = data.rstrip()[:-1] + "public abstract class Stub implements IXrayService {}\n}"
        files["com/fingmi/xray/service/" + name + ".java"] = data
    files["com/fingmi/xray/service/XrayService.java"] = service_text
    sources = []
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")
        sources.append(path)
    java = Path(os.environ["JAVA_HOME"]) / "bin"
    classes = root / "classes"
    classes.mkdir()
    subprocess.run([str(java / "javac"), "--release", "17", "-d", str(classes),
                    *map(str, sources), str(SRC / "service/XrayGenerationGate.java"),
                    str(SRC / "service/XrayOperation.java"), str(SRC / "util/XrayErrorSanitizer.java")],
                   check=True, timeout=40)
    return subprocess.run([str(java / "java"), "-ea", "-cp", str(classes),
                           "com.fingmi.xray.service.ServiceOwnershipContract"],
                          capture_output=True, text=True, timeout=25)


def main():
    source = (SRC / "service/XrayService.java").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="xray-actual-service-owner-") as tmp:
        result = compile_and_run(source, tmp)
        assert result.returncode == 0 and "PASS_XRAY_ACTUAL_SERVICE_OWNER_STOP_SETTINGS_HEALTH_JVM_DOUBLES" in result.stdout, result.stdout + result.stderr
        print(result.stdout.strip(), flush=True)
    for anchor, replacement, expected in (
            ("if (activeSessionId != expectedOwnerId) {", "if (false) {", "queued STOP retired unrelated physical owner"),
            ("!ownedSocksReady(activeSocksPort)", "false", "live Core lost SOCKS not retired"),
            ('stopCoreAndRetireOwner("Xray session stopped");', "stopCore();", "retained original START token could not stop Core")):
        assert source.count(anchor) == 1
        with tempfile.TemporaryDirectory(prefix="xray-owner-negative-") as tmp:
            result = compile_and_run(source.replace(anchor, replacement), tmp)
            assert result.returncode != 0 and "AssertionError: " + expected in result.stderr, result.stdout + result.stderr
    print("PASS_XRAY_ACTUAL_SERVICE_OWNER_NEGATIVE 3 JVM_DOUBLES_NO_DEVICE", flush=True)


if __name__ == "__main__":
    main()
