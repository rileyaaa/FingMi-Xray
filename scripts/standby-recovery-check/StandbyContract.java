// SPDX-License-Identifier: GPL-3.0-only
import android.app.Activity;
import android.content.Intent;
import android.net.*;
import android.os.*;
import com.fingmi593.tv.TvNetworkRecovery;
import com.fingmi593.policy.WarmResume;
import java.net.InetAddress;
import java.util.*;
import static com.fingmi593.policy.WarmResume.Surface.*;

public final class StandbyContract {
    private static final Network WIFI=new Network(1), ETHERNET=new Network(2);
    private static final ConnectivityManager cm=new ConnectivityManager();
    private static final PowerManager power=new PowerManager();
    private static final List<String> calls=new ArrayList<>();
    private static final List<Long> probes=new ArrayList<>();
    private static int checks;
    private static boolean ready=true;

    private static void check(boolean passed,String why){checks++; if(!passed) throw new AssertionError(Looper.now()+": "+why+", calls="+calls+", probes="+probes);}
    private static InetAddress ip(int a,int b,int c,int d) throws Exception{
        return InetAddress.getByAddress(new byte[]{(byte)a,(byte)b,(byte)c,(byte)d});
    }
    private static LinkProperties shape(int dns,boolean reverse,boolean cosmetic) throws Exception {
        InetAddress a=ip(192,0,2,dns), b=ip(192,0,2,4);
        var routes=new ArrayList<RouteInfo>();
        routes.add(new RouteInfo(true,new IpPrefix("0.0.0.0/0"),ip(192,0,2,1)));
        if(cosmetic) {
            routes.add(new RouteInfo(true,new IpPrefix("0.0.0.0/0"),ip(169,254,1,1)));
            routes.add(new RouteInfo(false,new IpPrefix("203.0.113.0/24"),ip(192,0,2,5)));
        }
        return new LinkProperties(reverse?List.of(b,a):List.of(a,b),routes,"net-fixture",List.of(new LinkAddress(ip(192,0,2,10))));
    }
    private static void to(long ms){Looper.to(ms);}
    private static void exact(String... expected){check(calls.equals(List.of(expected)),"exact observable recovery order");}

    private static void resume(Activity activity,WarmResume.Surface target,String owner){
        TvNetworkRecovery.resumed(activity,target,()->{probes.add(Looper.now());return ready;},
          ()->calls.add(owner+"@"+Looper.now()+":"+(cm.active==null?"OFFLINE":cm.active.networkId())));
    }
    private static void off(Activity activity){
        power.interactive=false;
        activity.screen(Intent.ACTION_SCREEN_OFF);
        activity.screen(Intent.ACTION_SCREEN_OFF);
    }
    private static void on(Activity activity){
        power.interactive=true;
        activity.screen(Intent.ACTION_SCREEN_ON);
        activity.screen(Intent.ACTION_SCREEN_ON);
    }
    private static Activity first(WarmResume.Surface surface,String owner) throws Exception{
        Activity a=new Activity(cm,power);
        cm.active=WIFI; cm.links=shape(2,false,false);
        check(cm.callback==null&&a.receiver==null&&Looper.queued()==0,"no adapter work without a resumed owner");
        resume(a,surface,owner);
        check(cm.registered==1 && a.receiversRegistered==1
            && a.receiverFlags==(Build.VERSION.SDK_INT>=33?4:0),"exact one screen and default network registration");
        return a;
    }
    private static void liveWindow() throws Exception {
        var a=first(LIVE,"screen");
        Object first=com.fingmi593.tv.LiveVisit.current(a);
        check(first!=null && first==com.fingmi593.tv.LiveVisit.current(a),"stable active visit");
        var other=new Activity(cm,power);
        check(com.fingmi593.tv.LiveVisit.current(other)==null,"wrong Activity");
        cm.activeFailures=1;
        check(com.fingmi593.tv.LiveVisit.current(a)==null,"binder failed");
        cm.active=ETHERNET;
        check(com.fingmi593.tv.LiveVisit.current(a)==null,"callback still in flight");
        cm.callback.onAvailable(ETHERNET);to(10);
        Object second=com.fingmi593.tv.LiveVisit.current(a);
        check(second!=null && second!=first,"default network changed");
        off(a);to(20);
        check(com.fingmi593.tv.LiveVisit.current(a)==null,"screen off");
        on(a);to(1000);
        Object third=com.fingmi593.tv.LiveVisit.current(a);
        check(third!=null && third!=second,"screen returned");
        // A retune can precede the queued link notification on the same Network.
        // A connected interface can lose default status while its properties are still visible.
        cm.secondary=ETHERNET; cm.afterNextRead=WIFI;
        check(com.fingmi593.tv.LiveVisit.current(a)==null,"default changed during property sampling");
        cm.active=ETHERNET; cm.secondary=null;
        var original=cm.links;
        cm.links=shape(2,true,true);
        check(com.fingmi593.tv.LiveVisit.current(a)==third,"cosmetic differences keep the same visit");
        cm.links=null;
        check(com.fingmi593.tv.LiveVisit.current(a)==null,"unknown link must not allow reuse");
        cm.links=original; cm.linkFailures=1;
        check(com.fingmi593.tv.LiveVisit.current(a)==null,"failed link read must not allow reuse");
        var dns=original.getDnsServers();
        var routes=original.getRoutes();
        var ips=original.getLinkAddresses();
        var iface=original.getInterfaceName();
        for(var changed:List.of(new LinkProperties(dns,routes,iface,List.of()),
                new LinkProperties(dns,routes,"other",ips),new LinkProperties(dns,List.of(),iface,ips),shape(3,false,false))){
            cm.links=changed;
            check(com.fingmi593.tv.LiveVisit.current(a)==null,"unconfirmed link change must not allow reuse");
        }
        cm.callback.onLinkPropertiesChanged(ETHERNET,cm.links);to(1000);
        var confirmed=com.fingmi593.tv.LiveVisit.current(a);
        check(confirmed!=null && confirmed!=third,"only the observer advances the visit");
        TvNetworkRecovery.paused(a);
        check(com.fingmi593.tv.LiveVisit.current(a)==null,"paused");
        to(1200);resume(a,LIVE,"again");
        Object fourth=com.fingmi593.tv.LiveVisit.current(a);
        check(fourth!=null && fourth!=third,"fresh foreground");
        to(1350);resume(other,VIDEO,"video");
        check(com.fingmi593.tv.LiveVisit.current(a)==null && com.fingmi593.tv.LiveVisit.current(other)==null,
            "no video or replaced owner");
        TvNetworkRecovery.paused(other);
    }
    private static void ordinary() throws Exception{
        var a=first(HOME,"first");
        to(10000); exact();
        TvNetworkRecovery.paused(a);
        to(10200); resume(a,HOME,"short-task-switch");
        to(15000); exact();
        TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(15300); resume(a,HOME,"ordinary-back");
        to(15649); exact();
        to(15650); exact("ordinary-back@15650:1");
        to(50000); exact("ordinary-back@15650:1");
        check(probes.equals(List.of(15650L)),"no readiness/refresh gating synchronous re-entry");
        check(cm.registered==3&&cm.unregistered==2,"ordinary re-entry uses existing process with one registration");
    }
    private static void playerToHome(WarmResume.Surface target,String transition) throws Exception {
        var home=first(HOME,"home");
        to(10); TvNetworkRecovery.paused(home);
        var player=new Activity(cm,power);
        to(20); resume(player,target,"player");
        to(50);
        boolean screen=transition.equals("screen"), idle=transition.equals("idle");
        boolean ordinary=transition.equals("back");
        if (screen) off(player);
        else {
            if (ordinary) TvNetworkRecovery.ordinaryBack(player);
            TvNetworkRecovery.paused(player);
        }
        long at=50+(idle?90000:transition.equals("short")?89999:100);
        to(at);
        if (screen) on(player);
        else resume(player,target,"player");
        String playback="player@"+(at+350)+":1", refreshed="home@"+(at+2050)+":1";
        to(at+400);
        if (screen || idle || ordinary) exact(playback); else exact();
        TvNetworkRecovery.paused(player);
        to(at+500); ready=false; resume(home,HOME,"home");
        to(at+900); ready=true; TvNetworkRecovery.ownerReady(home);
        to(at+2050);
        // Playback only retires idle media connections. The Home API/Spider
        // must reset independently after a real wake even on unchanged Wi-Fi.
        if (screen || idle) exact(playback,refreshed);
        else if (ordinary) exact(playback);
        else exact();
        TvNetworkRecovery.ownerReady(home);
        TvNetworkRecovery.paused(home);
        to(at+2100); resume(home,HOME,"home");
        to(at+20000);
        check(probes.equals(screen || idle ? List.of(at+350,at+850,at+2050)
                : ordinary ? List.of(at+350) : List.of()),"single deferred Home recovery, no synthetic network change");
    }
    private static void standbyLate() throws Exception{
        var a=first(LIVE,"live");
        to(232); off(a);
        to(90050);
        ready=false;
        a.screen(Intent.ACTION_SCREEN_ON); // Android says display-on before interactive is true
        to(90250); exact();
        to(90251); power.interactive=true;
        to(90650); exact();
        to(90999); exact();
        to(91000); check(probes.equals(List.of(91000L)),"first recovery waits for actual interactive");
        to(92200); exact();
        check(probes.equals(List.of(91000L,92200L)),"second deferred ownership check");
        to(94000); ready=true;
        to(95700); exact("live@95700:1");
        on(a);
        to(120000); exact("live@95700:1");
        check(probes.equals(List.of(91000L,92200L,95700L)),"last bounded retry handles delayed binding and wakes once");
    }
    private static void networkHandover() throws Exception{
        var a=first(VIDEO,"video");
        to(50); cm.active=null; cm.callback.onLost(WIFI); to(50);
        to(100); cm.active=ETHERNET; cm.callback.onAvailable(ETHERNET); to(100);
        to(200); cm.links=shape(3,false,false); cm.callback.onLinkPropertiesChanged(ETHERNET,cm.links); to(200);
        to(449); exact();
        to(450); exact(); // earlier handover's candidate has been superseded by changed DNS
        to(550); exact("video@550:2");
        to(560); cm.links=shape(3,true,true); cm.callback.onLinkPropertiesChanged(ETHERNET,cm.links); to(560);
        to(570); var links=cm.links; cm.links=null; cm.callback.onLinkPropertiesChanged(ETHERNET,null); to(570);
        to(600); cm.links=links; cm.callback.onLinkPropertiesChanged(ETHERNET,links); to(600);
        to(10000); exact("video@550:2");
        check(cm.callback!=null&&a.receiver!=null,"owner stays resumed without reset");
    }
    private static void retiringMonitor(String mode) throws Exception {
        var a=first(LIVE,"old");
        var old=cm.callback;
        var b=new Activity(cm,power);
        to(100);
        cm.unregistrationDenied=mode.equals("denied");
        cm.unregistrationFailures=switch(mode){
            case "staggered" -> 3;
            case "cancel" -> 99;
            case "denied" -> 0;
            default -> 1;
        };
        if(!mode.equals("replace")) {
            TvNetworkRecovery.paused(a);
            check(cm.callback==old && cm.registrationAttempts==1,"uncertain old unregister is not a completed release");
            check(com.fingmi593.tv.LiveVisit.current(a)==null && Looper.queued()==0,"paused owner leaves no monitor retry in background");
        }
        resume(b,LIVE,"next");
        if(mode.equals("staggered")||mode.equals("cancel")||mode.equals("denied")){
            check(cm.callback==old&&cm.registrationAttempts==1,"never register while the old callback may still exist");
            check(com.fingmi593.tv.LiveVisit.current(b)==null,"no retained local transport while retirement is unconfirmed");
            old.onAvailable(WIFI);
            to(100);
            exact();
        }
        if(mode.equals("staggered")){
            to(449);check(cm.unregistrationAttempts==2,"honour first foreground delay");
            to(450);check(cm.unregistrationAttempts==3&&cm.callback==old,"failed retry leaves one inert monitor");
            to(1649);exact();check(cm.registrationAttempts==1,"no attempted second monitor during backoff");
            to(1650);
        } else if(mode.equals("cancel")){
            to(120);TvNetworkRecovery.paused(b);
            int count=cm.unregistrationAttempts;
            to(10_000);exact();
            check(cm.unregistrationAttempts==count && Looper.queued()==0,"no retries once the foreground owner leaves");
            cm.unregistrationFailures=0;
            resume(b,LIVE,"next");
        } else if(mode.equals("denied")){
            int count=cm.unregistrationAttempts;
            to(10_000);exact();
            check(cm.unregistrationAttempts==count && Looper.queued()==0,"do not retry a denied unregister for the same owner");
            cm.unregistrationDenied=false;
            TvNetworkRecovery.paused(b);
            resume(b,LIVE,"next");
        }
        check(cm.callback!=null&&cm.callback!=old&&cm.registered==2&&cm.registrationAttempts==2&&cm.unregistered==1,
                "exactly one successful old unregister precedes the replacement register");
        check(com.fingmi593.tv.LiveVisit.current(a)==null&&com.fingmi593.tv.LiveVisit.current(b)!=null,
                "network ownership returns only to the active TV");
        TvNetworkRecovery.paused(a);
        old.onAvailable(WIFI);
        long now=Looper.now();
        to(now);
        exact();
        cm.active=ETHERNET;
        cm.callback.onAvailable(ETHERNET);
        to(now+349);exact();
        to(now+350);exact("next@"+(now+350)+":2");
        TvNetworkRecovery.paused(b);
        check(cm.callback==null && cm.registered==cm.unregistered,"both monitor lifetimes closed");
    }

    private static void teardown() throws Exception{
        var a=first(LIVE,"old");
        to(100); cm.active=ETHERNET; cm.callback.onAvailable(ETHERNET); to(100);
        var oldNetwork=cm.callback; var oldScreen=a.receiver;
        to(200); var b=new Activity(cm,power); resume(b,LIVE,"new");
        TvNetworkRecovery.paused(a); a.destroyed=true;
        oldNetwork.onAvailable(WIFI); oldScreen.onReceive(a,new Intent(Intent.ACTION_SCREEN_OFF));
        to(450); exact();
        to(550); exact("new@550:2");
        check(a.receiver==null&&a.receiversUnregistered==1&&cm.unregistered==1,"same-surface replacement detaches old owner");
        to(600); off(b); ready=false; on(b);
        to(950); exact("new@550:2");
        var lateNetwork=cm.callback; var lateScreen=b.receiver;
        to(1000); TvNetworkRecovery.paused(b); b.destroyed=true; ready=true;
        cm.active=WIFI; lateNetwork.onAvailable(WIFI); lateScreen.onReceive(b,new Intent(Intent.ACTION_SCREEN_ON));
        to(30000); exact("new@550:2");
        check(cm.callback==null&&b.receiver==null&&cm.unregistered==2&&b.receiversUnregistered==1,"teardown detaches both entry points");
        check(Looper.queued()==0,"no periodic keepalive or further delivery after permitted queue drains");
    }
    private static void exhaustedBinding() throws Exception{
        var a=first(LIVE,"live");
        to(100); off(a); ready=false;
        to(1000); on(a);
        to(6050); exact();
        check(probes.equals(List.of(1350L,2550L,6050L)),"current code bounded binding wait");
        to(7000); ready=true;
        cm.callback.onCapabilitiesChanged(WIFI,new NetworkCapabilities()); to(30000); exact();
        check(probes.size()==3,"same-network capabilities event does not speculatively loop");
        TvNetworkRecovery.ownerReady(new Activity(cm,power)); // stale, not this foreground owner
        to(30500); exact();
        TvNetworkRecovery.ownerReady(a);
        TvNetworkRecovery.ownerReady(a); // duplicate ready callback must coalesce
        to(30849); exact();
        to(30850); exact("live@30850:1");
        check(probes.equals(List.of(1350L,2550L,6050L,30850L)),"one bounded callback after actual binding completion");
        to(30900); TvNetworkRecovery.ownerReady(a);
        to(31000); TvNetworkRecovery.paused(a);
        TvNetworkRecovery.ownerReady(a);
        to(60000); exact("live@30850:1");
        check(cm.callback==null&&a.receiver==null&&Looper.queued()==0,"ready hint must not poll after owner teardown");
        System.out.println("FIX_LATE_BIND same_default=1 ready_callbacks=1 no_stale_or_duplicate=1");
    }
    private static void graceOffline() throws Exception{
        var a=first(HOME,"home");
        to(100); TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(200); resume(a,HOME,"back");
        to(300); cm.active=null; cm.callback.onLost(WIFI); to(300);
        to(550); exact();
        to(600); cm.active=WIFI; cm.callback.onAvailable(WIFI); to(600);
        to(1750); exact("back@1750:1");
        to(10000); exact("back@1750:1");
        System.out.println("FIX_LOSS_GRACE early_offline=0 same_network_recovered_once=1");
    }
    private static void graceLast() throws Exception{
        var a=first(HOME,"home");
        to(100); TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(200); ready=false; resume(a,HOME,"back");
        to(1750); exact();
        check(probes.equals(List.of(550L,1750L)),"first two checks are not ready");
        to(5000); ready=true; cm.active=null; cm.callback.onLost(WIFI); to(5000);
        to(5250); exact(); // third and last attempt lands while actually offline
        to(5400); cm.active=WIFI; cm.callback.onAvailable(WIFI); to(5400);
        to(5749); exact();
        to(5750); exact("back@5750:1");
        to(10000); exact("back@5750:1");
        check(probes.equals(List.of(550L,1750L,5250L,5750L)),"same-network grace return re-arms only the still owed recovery");
        to(10001); cm.active=null; cm.callback.onLost(WIFI); to(10001);
        to(10201); cm.active=WIFI; cm.callback.onAvailable(WIFI); to(10201);
        to(20000); exact("back@5750:1"); // no churn on a healthy flap
        System.out.println("FIX_LOSS_GRACE last_attempt_offline=0 same_network_rearmed=1 healthy_flap_not_recovered=1");
    }
    private static void missingLostCallback() throws Exception {
        var a=first(HOME,"home");
        to(100); TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(200); ready=false; resume(a,HOME,"back");
        to(1750); exact();
        to(5000); ready=true; cm.active=null; // The network observer has not reported loss.
        to(5250); exact(); // Last retry must recognize absence and retain the ticket.
        to(5400); cm.active=WIFI; cm.callback.onAvailable(WIFI); to(5400);
        to(5749); exact();
        to(5750); exact("back@5750:1");
        to(10000); exact("back@5750:1");
        check(probes.equals(List.of(550L,1750L,5250L,5750L)),"same-network return can recover without onLost");
        System.out.println("FIX_LOSS_WITHOUT_CALLBACK last_attempt_offline=0 same_network_rearmed=1");
    }

    private static void delayedPause(long idle, WarmResume.Surface target, boolean replaceFirst, boolean admitted) throws Exception {
        var a=first(VIDEO,"video");
        to(100); off(a);
        to(60100); off(a); // duplicate broadcasts must not restart the idle clock
        to(80100); if (!replaceFirst) TvNetworkRecovery.paused(a);
        to(100+idle);
        power.interactive=true; cm.active=null;
        var current=target==VIDEO&&!replaceFirst?a:new Activity(cm,power);
        resume(current,target,"resumed");
        if (replaceFirst) {
            TvNetworkRecovery.paused(a); // late callback from the previous instance
            check(a.receiver==null && current.receiver!=null && cm.registered==2 && cm.unregistered==1,
                "replacement owns the only active registration");
            check(!TvNetworkRecovery.deferTerminalNetworkError(a),"old instance cannot defer a replacement error");
        }
        check(TvNetworkRecovery.deferTerminalNetworkError(current)==admitted,
            "terminal window uses first observed suspend and only the returning surface");
        to(200+idle); cm.active=WIFI; cm.callback.onAvailable(WIFI);
        to(550+idle); exact("resumed@"+(550+idle)+":1");
        to(12101+idle); cm.active=null;
        check(!TvNetworkRecovery.deferTerminalNetworkError(current),"terminal window remains bounded");
        check(Looper.queued()==0,"no work beyond the foreground recovery");
    }

    private static void completedWakeThenPause() throws Exception {
        var a=first(LIVE,"live");
        to(100); off(a);
        to(90100); on(a);
        to(90450); exact("live@90450:1");
        to(91000); TvNetworkRecovery.paused(a);
        to(91100); cm.active=null; resume(a,LIVE,"short");
        check(!TvNetworkRecovery.deferTerminalNetworkError(a),"completed screen cycle cannot lengthen a later task switch");
    }

    private static void terminalReturn(boolean betweenSamples) throws Exception {
        var a=first(LIVE,"live");
        to(100); off(a);
        to(200); on(a);
        to(550); exact("live@550:1");
        to(700); cm.active=null;
        if (betweenSamples) cm.afterNextRead=WIFI;
        check(TvNetworkRecovery.deferTerminalNetworkError(a),"independent loss inside the terminal wake window");
        if (!betweenSamples) {
            to(800); cm.active=WIFI; // no loss or availability callback; loss grace observes the return
        }
        long delivery=betweenSamples?1050L:1900L;
        to(delivery-1); exact("live@550:1");
        to(delivery); exact("live@550:1","live@"+delivery+":1");
        cm.callback.onCapabilitiesChanged(WIFI,new NetworkCapabilities());
        to(12201); cm.active=null;
        check(!TvNetworkRecovery.deferTerminalNetworkError(a),"late link return cannot extend the original wake window");
        to(20000); exact("live@550:1","live@"+delivery+":1");
        check(Looper.queued()==0&&probes.equals(List.of(550L,delivery)),"no additional callbacks or polling");
        suspendedTerminal(a,betweenSamples?LIVE:VIDEO,betweenSamples);
    }

    private static void suspendedTerminal(Activity prior,WarmResume.Surface surface,boolean between) {
        TvNetworkRecovery.paused(prior);
        int passed=0;
        for(String mode:List.of("normal","power-lag","ready-late","different","handoff","expiry","expired","no-error")){
            long at=Looper.now()+100;
            int before=calls.size(),samples=probes.size();
            var a=new Activity(cm,power);
            cm.active=WIFI;
            power.interactive=true;
            ready=true;
            resume(a,surface,"original");
            to(at);
            off(a);
            cm.active=null;
            if(!mode.equals("no-error")){
                if(between)cm.afterNextRead=WIFI;
                check(TvNetworkRecovery.deferTerminalNetworkError(a),"error observed after SCREEN_OFF before onPause");
            }
            var old=cm.callback;
            to(at+50);
            TvNetworkRecovery.paused(a);
            // Return before a loss callback or a SCREEN_ON broadcast can reach the old registration.
            long reenter=at+(mode.equals("expired")?12010:mode.equals("expiry")?11900:300);
            to(reenter);
            cm.active=WIFI;
            power.interactive=!mode.equals("power-lag");
            ready=!mode.equals("ready-late");
            Activity current=mode.equals("different")?new Activity(cm,power):a;
            resume(current,surface,mode);
            old.onLost(WIFI);
            to(reenter+100);
            power.interactive=true;
            if(mode.equals("handoff")){
                current=new Activity(cm,power);
                resume(current,surface,"replacement");
                TvNetworkRecovery.paused(a);
            }
            to(reenter+5200);
            ready=true;
            TvNetworkRecovery.ownerReady(current);
            to(reenter+6000);
            TvNetworkRecovery.ownerReady(current);
            cm.callback.onAvailable(WIFI);
            to(reenter+6500);
            long delay=switch(mode){
                case "normal" -> 350;
                case "power-lag" -> 550;
                case "ready-late" -> 5550;
                default -> 0;
            };
            boolean ok=delay==0?calls.size()==before&&samples==probes.size():
                calls.subList(before,calls.size()).equals(List.of(mode+"@"+(reenter+delay)+":1"));
            cm.active=null;
            check(!TvNetworkRecovery.deferTerminalNetworkError(current),"short reattach opens no new error window");
            check(Looper.queued()==0,"no additional callback after a short reattach");
            if(ok)passed++;else System.err.println("FAIL suspended "+surface+" "+mode+" calls="+calls.subList(before,calls.size()));
            TvNetworkRecovery.paused(current);
        }
        System.out.println("TV_SUSPENDED_ERROR "+surface+" "+passed+"/8 API="+Build.VERSION.SDK_INT);
        check(passed==8,"same owner reattachment with a deferred network error");
    }

    private static InetAddress v6(int high,int low,int tail) throws Exception {
        byte[] addr=new byte[16];
        addr[0]=(byte)high; addr[1]=(byte)low; addr[15]=(byte)tail;
        if(high==0x20) {addr[2]=0x0d; addr[3]=(byte)0xb8;}
        return InetAddress.getByAddress(addr);
    }

    private static void addresses(long when, InetAddress... addrs) throws Exception {
        to(when);
        var base=shape(2,false,false);
        var values=Arrays.stream(addrs).map(LinkAddress::new).toList();
        cm.links=new LinkProperties(base.getDnsServers(),base.getRoutes(),base.getInterfaceName(),values);
        cm.callback.onLinkPropertiesChanged(WIFI,cm.links);
        to(when);
    }

    private static void familyChanged(WarmResume.Surface surface) throws Exception {
        first(surface,"owner");
        var a=ip(192,0,2,15);
        var b=v6(0x20,1,1);
        var c=v6(0x20,1,2);
        addresses(100,a,ip(169,254,1,1),ip(127,0,0,1),v6(0xfe,0x80,3),v6(0,0,0),v6(0,0,1),v6(0xff,2,4));
        to(500); exact(); // DHCP renewal and unusable local addresses
        addresses(510,a,b);
        addresses(600,c,a,b);
        to(859); exact();
        to(860); exact("owner@860:1");
        to(870); cm.links=null; cm.callback.onLinkPropertiesChanged(WIFI,null); to(870);
        addresses(880,c,a);
        to(1500); exact("owner@860:1");
        addresses(1600,c,ip(169,254,1,1),ip(224,0,0,1),ip(0,0,0,0),ip(127,0,0,2));
        to(1950); exact("owner@860:1","owner@1950:1");
        addresses(2000,a);
        to(2350); exact("owner@860:1","owner@1950:1","owner@2350:1");
        check(probes.equals(List.of(860L,1950L,2350L)),"usable family changes, not IP churn");
    }

    private static void linksLate() throws Exception {
        var a=first(HOME,"home");
        to(100); TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(200); resume(a,HOME,"back");
        to(500); cm.links=shape(3,false,false); // same Network, new DNS, callback still queued
        to(550);
        to(600); cm.callback.onLinkPropertiesChanged(WIFI,cm.links); to(600);
        to(10000); exact("back@900:1");
        check(probes.equals(List.of(550L,900L)),"only the stable DNS epoch refreshes Home");
    }

    private static void linksCosmetic() throws Exception {
        var a=first(VIDEO,"video");
        to(100); TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(200); resume(a,VIDEO,"back");
        to(500); cm.links=shape(2,true,true);
        to(550); exact("back@550:1");
        to(600); cm.callback.onLinkPropertiesChanged(WIFI,cm.links); to(600);
        to(10000); exact("back@550:1");
        check(probes.equals(List.of(550L)),"cosmetic changes cannot delay the original ticket");
    }

    private static void linksUnavailable() throws Exception {
        var a=first(LIVE,"live");
        to(100); TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(200); resume(a,LIVE,"back");
        to(500); cm.links=null;
        to(550); exact("back@550:1");
        to(600); cm.links=shape(3,false,false);
        cm.callback.onLinkPropertiesChanged(WIFI,cm.links); to(600);
        to(10000); exact("back@550:1","back@950:1");
        check(probes.equals(List.of(550L,950L)),"temporary absence must not erase the last known DNS");
    }

    private static void observerLate() throws Exception{
        var a=first(VIDEO,"video");
        to(100); TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
        to(200); resume(a,VIDEO,"back");
        to(500); cm.active=ETHERNET; // actual platform default changes before its queued signal
        to(550); exact();
        to(600); cm.callback.onAvailable(ETHERNET); to(600);
        to(900); exact("back@900:2");
        to(10000); exact("back@900:2");
        check(probes.equals(List.of(550L,900L)),"the old ticket observes identity, but only the new ticket reports recovery");
    }

    private static Activity warmReturn(boolean interactiveAtAttach) throws Exception {
        var previous=first(HOME,"previous");
        to(100);
        TvNetworkRecovery.ordinaryBack(previous);
        TvNetworkRecovery.paused(previous);
        to(200);
        power.interactive=interactiveAtAttach;
        var resumed=new Activity(cm,power);
        resume(resumed,HOME,"back");
        check(previous.receiver==null&&resumed.receiversRegistered==1&&cm.registered==2&&cm.unregistered==1,
            "only current resumed registration may recover");
        return resumed;
    }

    private static void transientInteractiveHint() throws Exception {
        var a=warmReturn(true);
        to(549); power.interactive=false; // no SCREEN_OFF; a recovery ticket is already owed
        to(550); exact();
        check(probes.isEmpty(),"power hint does not run the owned recovery while non-interactive");
        to(700); power.interactive=true; cm.callback.onAvailable(WIFI); to(700);
        to(1749); exact();
        to(1750); exact("back@1750:1");
        cm.callback.onCapabilitiesChanged(WIFI,new NetworkCapabilities());
        to(10000); exact("back@1750:1");
        check(probes.equals(List.of(1750L))&&a.receiver!=null&&Looper.queued()==0,
            "a false power sample neither retires the ticket nor adds a polling loop");
    }

    private static void attachPowerChange(WarmResume.Surface surface,boolean cancel) throws Exception {
        var previous=first(surface,"previous");
        to(100); TvNetworkRecovery.ordinaryBack(previous); TvNetworkRecovery.paused(previous);
        to(200); power.dropAfterNextSample=true;
        var a=new Activity(cm,power); resume(a,surface,"reentry");
        check(!power.interactive,"power changed after the initial attach sample");
        to(550); exact();
        check(probes.isEmpty(),"no readiness probe during the power gap");
        if(cancel) TvNetworkRecovery.paused(a);
        to(700); power.interactive=true;
        TvNetworkRecovery.ownerReady(a);
        to(1749); exact();
        if(cancel) {
            to(9000); exact();
            check(probes.isEmpty() && Looper.queued()==0,"detached Back must not refresh");
        } else {
            to(1750); exact("reentry@1750:1");
            TvNetworkRecovery.ownerReady(a); to(9000); exact("reentry@1750:1");
            check(probes.equals(List.of(1750L)) && Looper.queued()==0,"one eligible foreground return");
        }
    }

    private static void wakePowerChange(boolean delayedAttach) throws Exception {
        if(delayedAttach) {
            warmReturn(false); // initial Back check is pending
            to(300);
            power.interactive=true; power.dropAfterNextSample=true;
            to(400); // first delayed sample is positive; power then lags again
        } else {
            var a=first(LIVE,"live");
            to(100); off(a); to(400);
            power.interactive=true; power.dropAfterNextSample=true;
            a.screen(Intent.ACTION_SCREEN_ON);
        }
        to(750); exact();
        check(!power.interactive && probes.isEmpty(),"never refresh while power is unavailable");
        to(800); power.interactive=true;
        to(1949); exact();
        to(1950); exact((delayedAttach?"back":"live")+"@1950:1");
        check(probes.equals(List.of(1950L)) && Looper.queued()==0,"one bounded stability retry");
    }

    private static void coldPowerChange() throws Exception {
        power.dropAfterNextSample=true;
        first(HOME,"cold");
        to(800); exact();
        check(!power.interactive && probes.isEmpty(),"no synthetic recovery on a cold attach");
        power.interactive=true; cm.active=ETHERNET; cm.callback.onAvailable(ETHERNET);
        to(1149); exact();
        to(1150); exact("cold@1150:2");
        check(probes.equals(List.of(1150L)),"replacement belongs to the initialized foreground");
    }

    private static void attachLag(WarmResume.Surface surface,String owner) throws Exception {
        var a=first(surface,owner);
        to(100); TvNetworkRecovery.paused(a);
        power.interactive=false; // SCREEN_ON happened before onResume; no receiver was attached
        to(90100); resume(a,surface,owner); TvNetworkRecovery.ownerReady(a);
        to(90350); exact(); check(probes.isEmpty(),"not interactive yet");
        power.interactive=true; // no new network signal or binding event on the same Wi-Fi
        to(91049); exact();
        to(91050); exact(owner+"@91050:1");
        to(95000); exact(owner+"@91050:1");
        check(probes.equals(List.of(91050L))&&Looper.queued()==0,"one bounded foreground confirmation");
    }

    private static void attachGuards() throws Exception {
        var a=warmReturn(false);
        to(300); TvNetworkRecovery.paused(a); power.interactive=true;
        to(3000); exact();
        check(Looper.queued()==0 && probes.isEmpty(),"no prior owner on delayed power return");
        power.interactive=false;
        to(3100); resume(a,HOME,"dark"); off(a); power.interactive=true;
        to(6000); exact();
        check(Looper.queued()==0 && probes.isEmpty(),"cannot override explicit SCREEN_OFF");
        on(a); to(6350); exact("dark@6350:1");
        check(probes.equals(List.of(6350L)),"real screen-on still restores once");
    }

    private static void attachBack() throws Exception {
        var a=warmReturn(false);
        to(300); power.interactive=true;
        to(749); exact();
        to(750); exact("back@750:1");
        to(1600); TvNetworkRecovery.ownerReady(a); cm.callback.onAvailable(WIFI);
        to(3000); exact("back@750:1");
        check(probes.equals(List.of(750L))&&Looper.queued()==0,"Back eligibility survives first noninteractive sample");
    }

    private static void attachCold() throws Exception {
        power.interactive=false;
        var a=first(HOME,"cold");
        to(100); power.interactive=true;
        to(1800); exact();
        check(Looper.queued()==0 && probes.isEmpty(),"no synthetic recovery on cold attach");
        cm.active=ETHERNET; cm.callback.onAvailable(ETHERNET);
        to(2150); exact("cold@2150:2");
        check(probes.equals(List.of(2150L)),"new network is not mistaken for cold baseline");
    }

    private static void firstRegistrationWithoutScreenOn() throws Exception {
        var a=warmReturn(false); // missed SCREEN_ON before the receiver existed; no simulated replay
        to(2600); exact();
        check(probes.isEmpty()&&Looper.queued()==0,"unconfirmed attach does not create polling or a wake response");
        power.interactive=true;
        cm.callback.onAvailable(WIFI);
        cm.callback.onCapabilitiesChanged(WIFI,new NetworkCapabilities());
        to(2949); exact();
        to(2950); exact("back@2950:1");
        TvNetworkRecovery.ownerReady(a);
        cm.callback.onAvailable(WIFI);
        to(10000); exact("back@2950:1");
        check(probes.equals(List.of(2950L))&&Looper.queued()==0,"eligible Back re-entry is admitted once, by the current receiver");
    }

    private static Activity delayedWake(WarmResume.Surface surface,String owner) throws Exception {
        var a=first(surface,owner);
        to(100); off(a);
        to(200); a.screen(Intent.ACTION_SCREEN_ON); // power state still lags the broadcast
        to(400); TvNetworkRecovery.ownerReady(a);
        to(1400); exact();
        check(Looper.queued()==0&&probes.isEmpty(),"the bounded power checks drained without a false refresh");
        return a;
    }

    private static void lateWakeReady() throws Exception {
        var a=delayedWake(LIVE,"live");
        to(1500); power.interactive=true;
        TvNetworkRecovery.ownerReady(new Activity(cm,power));
        to(2000); exact();
        check(Looper.queued()==0,"a stale owner cannot confirm the pending wake");
        // No fresh network callback on unchanged Wi-Fi. Service binding is the only new event.
        TvNetworkRecovery.ownerReady(a);
        TvNetworkRecovery.ownerReady(a);
        to(2349); exact();
        to(2350); exact("live@2350:1");
        TvNetworkRecovery.ownerReady(a);
        cm.callback.onCapabilitiesChanged(WIFI,new NetworkCapabilities());
        to(20000); exact("live@2350:1");
        check(probes.equals(List.of(2350L))&&Looper.queued()==0,"only one recovery even after a late network hint");
    }

    private static void lateWakeCancelled() throws Exception {
        var a=delayedWake(VIDEO,"video");
        to(1500); off(a);
        to(1600); power.interactive=true; // never saw another SCREEN_ON
        TvNetworkRecovery.ownerReady(a);
        cm.callback.onAvailable(WIFI);
        to(5000); exact();
        check(probes.isEmpty()&&Looper.queued()==0,"power alone cannot revive a cancelled wake");
        on(a);
        to(5350); exact("video@5350:1");
        TvNetworkRecovery.paused(a);
        TvNetworkRecovery.ownerReady(a);
        to(20000); exact("video@5350:1");
        check(Looper.queued()==0,"detached owner remains silent");
    }

    private static void lateWakeNetwork() throws Exception {
        var a=delayedWake(HOME,"home");
        to(1500); power.interactive=true;
        cm.active=ETHERNET;
        cm.callback.onAvailable(ETHERNET);
        to(1500); TvNetworkRecovery.ownerReady(a);
        to(1849); exact();
        to(1850); exact("home@1850:2");
        to(20000); exact("home@1850:2");
        check(probes.equals(List.of(1850L))&&Looper.queued()==0,"network confirmation coalesces with late ready");
    }

    private static void sampler(String phase) throws Exception {
        if(phase.equals("first"))cm.activeFailures=1;
        var a=first(HOME,"home");
        to(100);
        switch(phase){
            case "first" -> {
                to(5000); exact();
                check(probes.isEmpty(),"no synthetic recovery upon missing cold sample");
            }
            case "short" -> {
                TvNetworkRecovery.paused(a);
                cm.active=ETHERNET; cm.linkFailures=1;
                resume(a,HOME,"home");
                to(799); exact();
                to(800); exact("home@800:2");
            }
            case "resume" -> {
                TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
                cm.linkFailures=1;
                resume(a,HOME,"home");
                to(449); exact();
                to(450); exact("home@450:1");
            }
            case "wake" -> {
                off(a); cm.activeFailures=1; on(a);
                to(449); exact();
                to(450); exact("home@450:1");
            }
            case "loss","lost-switch" -> {
                cm.active=null; cm.callback.onLost(WIFI); to(100);
                boolean switched=phase.equals("lost-switch");
                to(900); cm.active=switched?ETHERNET:WIFI; cm.linkFailures=1;
                to(1649); exact();
                if(switched){to(1650);exact("home@1650:2");}
                else check(probes.isEmpty(),"failed sample was not an observed loss");
            }
            default -> {
                int reads=cm.activeReads;
                if(phase.equals("links")){
                    cm.links=shape(5,false,false); cm.linkFailures=1;
                    cm.callback.onLinkPropertiesChanged(WIFI,cm.links);
                }else{
                    cm.active=ETHERNET; cm.activeFailures=phase.equals("exhaust")?3:1;
                    cm.denied=phase.equals("denied");
                    cm.callback.onAvailable(ETHERNET);
                }
                to(100); exact();
                switch(phase){
                    case "duplicate" -> {
                        to(150); cm.callback.onAvailable(ETHERNET);
                        to(499); exact(); to(500); exact("home@500:2");
                        check(cm.activeReads==reads+3,"good notification retires the extra sample");
                    }
                    case "cancel","screen" -> {
                        if(phase.equals("cancel"))TvNetworkRecovery.paused(a); else off(a);
                        to(10000); exact();
                        check(cm.activeReads==reads+1,"no delayed reads for a retired surface");
                    }
                    case "exhaust","denied" -> {
                        to(10000); exact();
                        check(cm.activeReads==reads+(cm.denied?1:2),"permission or sample failure cannot poll");
                        cm.denied=false; cm.activeFailures=0;
                        cm.callback.onAvailable(ETHERNET);
                        to(10350); exact("home@10350:2");
                    }
                    default -> {
                        to(799); exact();
                        to(800); exact("home@800:"+cm.active.networkId());
                    }
                }
            }
        }
        int delivered=calls.size();
        to(30000);
        check(calls.size()==delivered&&Looper.queued()==0,"no repeat recovery or remaining task");
    }

    private static void powerUnavailable(String phase) throws Exception {
        if(phase.equals("cold")) power.failures=2;
        var a=first(LIVE,"live");
        to(100);
        switch(phase){
            case "cold" -> {
                to(10000); exact();
                check(probes.isEmpty(),"a recovered cold power sample is not a wake");
                cm.active=ETHERNET; cm.callback.onAvailable(ETHERNET);
                to(10350); exact("live@10350:2");
            }
            case "attach" -> {
                TvNetworkRecovery.ordinaryBack(a); TvNetworkRecovery.paused(a);
                power.failures=2;
                resume(a,LIVE,"live");
                to(649); exact();
                to(650); exact("live@650:1");
            }
            case "wake" -> {
                off(a); power.interactive=true; power.failures=1;
                a.screen(Intent.ACTION_SCREEN_ON);
                to(649); exact();
                to(650); exact("live@650:1");
            }
            case "ticket","owner" -> {
                ready=!phase.equals("owner");
                off(a); on(a);
                if(ready){
                    power.failures=1;
                    to(1649); exact(); check(probes.isEmpty(),"no refresh probe on missing power");
                    to(1650); exact("live@1650:1");
                }else{
                    to(7000); exact(); ready=true; power.failures=1;
                    TvNetworkRecovery.ownerReady(a);
                    to(8549); exact(); to(8550); exact("live@8550:1");
                }
            }
            default -> {
                cm.active=ETHERNET;
                power.failures=phase.equals("limit")?100:1;
                power.denied=phase.equals("denied");
                cm.callback.onAvailable(ETHERNET); to(100); exact();
                if(phase.equals("cancel")) TvNetworkRecovery.paused(a);
                to(1649); exact();
                check(probes.isEmpty(),"no early power probe");
                to(10000);
                if(phase.equals("change")){
                    exact("live@1650:2");
                }else{
                    exact();
                    check(probes.isEmpty(),"no refresh without confirmed power and a current owner");
                    if(phase.equals("limit")||phase.equals("denied")){
                        check(Looper.queued()==0,"bounded retries only");
                        power.failures=0; power.denied=false;
                        TvNetworkRecovery.ownerReady(a); to(10350); exact("live@10350:2");
                    }
                }
            }
        }
        int delivered=calls.size();
        to(30000);
        check(calls.size()==delivered && Looper.queued()==0,"no power polling or duplicate wake");
    }

    private static void managerUnavailable(String phase) throws Exception {
        boolean cold=phase.equals("cold");
        Activity a;
        if(cold){
            a=new Activity(cm,power);
            cm.active=WIFI; cm.links=shape(2,false,false);
        }else{
            a=first(LIVE,"before"); to(100); TvNetworkRecovery.paused(a);
        }
        boolean idle=phase.equals("missing") || phase.equals("throw");
        if(idle)to(90100);
        boolean blocked=phase.equals("denied");
        a.serviceDenied=blocked;
        if(phase.equals("missing") || cold)a.serviceAbsences=1;
        else if(!blocked)a.serviceFailures=phase.equals("exhaust")?99:1;
        if(!cold&&!idle)cm.active=ETHERNET;
        if(phase.equals("power"))power.interactive=false;
        int reads=a.serviceReads;
        resume(a,LIVE,"live");
        check(cm.callback==null && !TvNetworkRecovery.deferTerminalNetworkError(a),
                "unavailable service is not network loss, do not reuse prior manager");
        switch(phase){
            case "cold" -> {
                to(2000); exact();
                check(probes.isEmpty() && cm.registered==1,"cold service return establishes only a baseline");
                cm.active=ETHERNET; cm.callback.onAvailable(ETHERNET);
                to(2350); exact("live@2350:2");
            }
            case "missing","throw" -> {
                to(90449); exact();
                to(90450); exact("live@90450:1");
                check(cm.registered==2 && a.serviceReads==reads+2,"recover unchanged network exactly once");
            }
            case "screen" -> {
                to(200); off(a); power.interactive=true; TvNetworkRecovery.ownerReady(a);
                to(8000); exact();
                check(a.serviceReads==reads+1 && cm.callback==null,"explicit screen off cancels bind");
                on(a); to(8350); exact("live@8350:2");
            }
            case "power" -> {
                to(250); power.interactive=true;
                to(649); exact();
                to(650); exact("live@650:2");
            }
            case "cancel" -> {
                to(200); TvNetworkRecovery.paused(a);
                var b=new Activity(cm,power); resume(b,VIDEO,"other"); TvNetworkRecovery.ownerReady(a);
                to(15000); exact("other@550:2");
                check(cm.registered==2 && a.serviceReads==reads+1,"old owner cannot bind a second monitor");
                a=b;
            }
            case "exhaust","denied" -> {
                to(10000); exact();
                check(Looper.queued()==0 && cm.callback==null && a.serviceReads==reads+(blocked?1:4),
                        "bounded attachment attempts, never retry denied access");
                a.serviceFailures=0; a.serviceDenied=false;
                TvNetworkRecovery.ownerReady(a);
                to(10350);
                if(blocked){
                    exact(); check(cm.callback==null && a.serviceReads==reads+1,"denied until new attachment");
                    TvNetworkRecovery.paused(a); resume(a,LIVE,"later"); to(10700); exact("later@10700:2");
                }else exact("live@10350:2");
            }
            case "power-lag" -> {
                power.failures=1;
                to(450); exact();
                check(a.serviceReads==reads+1,"wait for power before delayed bind");
                to(1999); exact(); to(2000); exact("live@2000:2");
            }
            case "short" -> {
                to(799); exact(); to(800); exact("live@800:2");
            }
            default -> throw new AssertionError(phase);
        }
        to(150000); check(calls.size()==1 && Looper.queued()==0,"no ghost wake or duplicate delivery");
        TvNetworkRecovery.paused(a);
        check(cm.callback==null && cm.registered==cm.unregistered,"balanced monitor lifetime");
    }

    private static void monitorUnavailable(String phase) throws Exception {
        var a=first(VIDEO,"before"); to(100); TvNetworkRecovery.paused(a);
        boolean quick=phase.equals("short") || phase.equals("stale") || phase.equals("uncertain");
        long at=quick ? 200 : 90100;
        to(at);
        if(!quick)cm.active=null;
        int initial=cm.registrationAttempts;
        cm.registrationDenied=phase.equals("denied");
        cm.failFirstDetach=phase.equals("uncertain");
        cm.failedAfterAttach=phase.equals("after")||phase.equals("stale")||cm.failFirstDetach;
        if(phase.equals("power"))power.interactive=false;
        if(!cm.registrationDenied&&!cm.failedAfterAttach)cm.registrationFailures=phase.equals("exhaust")?99:1;
        resume(a,VIDEO,"video");
        if(!phase.equals("uncertain"))check(cm.callback==null && cm.registered==cm.unregistered,"no abandoned monitor");
        switch(phase){
            case "short" -> {
                to(at+349); cm.active=ETHERNET; exact();
                to(at+699); exact(); to(at+700); exact("video@900:2");
                check(cm.callback!=null && cm.registrationAttempts==initial+2,"rebind samples missed change");
            }
            case "cancel" -> {
                to(at+100); TvNetworkRecovery.paused(a);
                to(at+7000); cm.active=WIFI; TvNetworkRecovery.ownerReady(a);
                to(at+15000); exact();
                check(cm.callback==null && cm.registrationAttempts==initial+1,"cancelled monitor cannot rebind");
            }
            case "denied","exhaust" -> {
                to(at+7000); exact();
                int limit=phase.equals("denied")?1:4;
                check(cm.registrationAttempts==initial+limit && cm.callback==null && Looper.queued()==0,
                        "bounded monitor retry and no permission retry");
                cm.registrationDenied=false; cm.registrationFailures=0;
                TvNetworkRecovery.ownerReady(a); to(at+9000); exact();
                check(cm.registrationAttempts==initial+limit,"owner updates do not restart registration");
                TvNetworkRecovery.paused(a); cm.active=WIFI; resume(a,VIDEO,"later");
                to(at+9350); exact("later@99450:1");
            }
            case "uncertain" -> {
                to(at+7000); exact();
                check(cm.callback!=null && cm.registrationAttempts==initial+1,"ambiguous release prevents duplicate");
                cm.active=ETHERNET; cm.discarded.onAvailable(ETHERNET); to(at+8000); exact();
            }
            case "stale" -> {
                to(at+1000); exact();
                check(cm.callback!=null && cm.callback!=cm.discarded,"exact monitor replaced");
                cm.active=ETHERNET; cm.discarded.onAvailable(ETHERNET); to(at+1600); exact();
                cm.callback.onAvailable(ETHERNET); to(at+1950); exact("video@2150:2");
            }
            case "late","after","screen","power" -> {
                if(phase.equals("power")){
                    to(at+100); power.interactive=true;
                }
                if(phase.equals("screen")){
                    to(at+100); off(a);
                    to(at+1200); exact();
                    check(cm.registrationAttempts==initial+1 && cm.callback==null,"screen off cancels monitor retry");
                    on(a);
                }
                to(at+7000); exact();
                check(cm.callback!=null && cm.registrationAttempts==initial+2,"monitor needed for late return");
                cm.active=WIFI; cm.callback.onAvailable(WIFI);
                to(at+7349); exact(); to(at+7350); exact("video@97450:1");
            }
            default -> throw new AssertionError(phase);
        }
        to(at+20000);
        check(calls.size()==(phase.equals("cancel")||phase.equals("uncertain")?0:1) && Looper.queued()==0,"no polling or duplicate delivery");
        TvNetworkRecovery.paused(a);
        check(cm.callback==null && cm.registered==cm.unregistered,"release only the attached monitor");
    }

    // A slow service lookup must not spend callback retries before registration even starts.
    private static void staggeredManager(String phase) throws Exception {
        var a=first(VIDEO,"before"); to(100); TvNetworkRecovery.paused(a);
        long at=90100; to(at); cm.active=null;
        int reads=a.serviceReads, watches=cm.registrationAttempts;
        a.serviceAbsences=2;
        cm.registrationFailures=phase.equals("exhaust") ? 99 : 2;
        cm.failedAfterAttach=phase.equals("after");
        cm.registrationDenied=phase.equals("denied");
        resume(a,VIDEO,"video");
        to(at+1549); exact();
        check(cm.callback==null && cm.registrationAttempts==watches,"no callback without service");
        to(at+1550); exact();
        check(a.serviceReads==reads+3 && cm.registrationAttempts==watches+1,"manager ready, monitor still unavailable");
        if(phase.equals("cancel")) TvNetworkRecovery.paused(a);
        if(phase.equals("screen")) off(a);
        to(at+7000); exact();
        boolean delivered=phase.equals("return") || phase.equals("after");
        if(delivered){
            int attempts=phase.equals("after") ? 4 : 3;
            check(cm.callback!=null && cm.registrationAttempts==watches+attempts,"monitor needed for late Wi-Fi return");
            cm.active=WIFI; cm.callback.onAvailable(WIFI);
            to(at+7349); exact(); to(at+7350); exact("video@97450:1");
        }else{
            int limit=phase.equals("exhaust") ? 4 : 1;
            check(cm.callback==null && cm.registrationAttempts==watches+limit,"no extra or unauthorized monitor");
        }
        to(at+20000);
        check(calls.size()==(delivered ? 1 : 0) && a.serviceReads==reads+3 && Looper.queued()==0,
                "no service polling or duplicate recovery");
        if(!phase.equals("cancel")) TvNetworkRecovery.paused(a);
        check(cm.callback==null && cm.registered==cm.unregistered,"balanced staggered registration");
    }

    private static void receiverUnavailable(String phase) throws Exception {
        boolean cold=phase.equals("cold"), back=phase.equals("back");
        Activity before=cold ? null : first(VIDEO,"before");
        if(cold){ cm.active=WIFI; cm.links=shape(2,false,false); }
        else {
            to(100);
            if(back) TvNetworkRecovery.ordinaryBack(before);
            TvNetworkRecovery.paused(before);
        }
        long at=cold || back ? 200 : 90100;
        to(at);
        var a=new Activity(cm,power);
        a.receiverDenied=phase.equals("denied");
        a.receiverFails=!a.receiverDenied;
        power.interactive=false;
        resume(a,VIDEO,"video");
        check(a.receiver==null && cm.callback!=null,"network observation independent from screen receiver");
        to(at+100); exact();
        if(phase.equals("cancel")) TvNetworkRecovery.paused(a);
        if(phase.equals("finish")) a.finishing=true;
        if(phase.equals("destroy")) a.destroyed=true;
        boolean late=phase.equals("owner") || phase.equals("network");
        if(late) to(at+7000);
        power.interactive=!phase.equals("asleep");
        if(phase.equals("owner")) TvNetworkRecovery.ownerReady(a);
        if(phase.equals("network")) cm.callback.onAvailable(WIFI);
        if(cold){
            to(at+2000); exact();
            check(probes.isEmpty(),"a cold resume cannot become a wake");
            cm.active=ETHERNET; cm.callback.onAvailable(ETHERNET);
            to(at+2350); exact("video@2550:2");
        }else if(phase.equals("cancel") || phase.equals("finish") || phase.equals("destroy") || phase.equals("asleep")){
            to(at+20000); exact();
            check(probes.isEmpty(),"no recovery while inactive");
        }else{
            long due=at+(late ? 7350 : 550);
            to(due-1); exact();
            to(due); exact("video@"+due+":1");
        }
        int count=calls.size();
        to(at+30000);
        check(calls.size()==count && Looper.queued()==0 && a.receiverAttempts==1,"bounded recovery without new registration");
        if(!phase.equals("cancel")) TvNetworkRecovery.paused(a);
        check(cm.callback==null && cm.registered==cm.unregistered && a.receiversUnregistered==0,"no phantom receiver teardown");
    }

    public static void main(String[] args) throws Exception {
        switch(args[0]){
            case "staggered-return"->staggeredManager("return");
            case "staggered-after"->staggeredManager("after");
            case "staggered-cancel"->staggeredManager("cancel");
            case "staggered-screen"->staggeredManager("screen");
            case "staggered-exhaust"->staggeredManager("exhaust");
            case "staggered-denied"->staggeredManager("denied");
            case "receiver-cold"->receiverUnavailable("cold");
            case "receiver-back"->receiverUnavailable("back");
            case "receiver-long"->receiverUnavailable("long");
            case "receiver-owner"->receiverUnavailable("owner");
            case "receiver-network"->receiverUnavailable("network");
            case "receiver-denied"->receiverUnavailable("denied");
            case "receiver-cancel"->receiverUnavailable("cancel");
            case "receiver-finish"->receiverUnavailable("finish");
            case "receiver-destroy"->receiverUnavailable("destroy");
            case "receiver-asleep"->receiverUnavailable("asleep");
            case "ordinary"->ordinary();
            case "live-visit"->liveWindow();
            case "standby"->standbyLate();
            case "screen-live"->playerToHome(LIVE,"screen");
            case "screen-vod"->playerToHome(VIDEO,"screen");
            case "idle-live"->playerToHome(LIVE,"idle");
            case "idle-vod"->playerToHome(VIDEO,"idle");
            case "short-live"->playerToHome(LIVE,"short");
            case "short-vod"->playerToHome(VIDEO,"short");
            case "back-live"->playerToHome(LIVE,"back");
            case "back-vod"->playerToHome(VIDEO,"back");
            case "handover"->networkHandover();
            case "teardown"->teardown();
            case "retiring-pause"->retiringMonitor("pause");
            case "retiring-replace"->retiringMonitor("replace");
            case "retiring-staggered"->retiringMonitor("staggered");
            case "retiring-cancel"->retiringMonitor("cancel");
            case "retiring-denied"->retiringMonitor("denied");
            case "late-bind"->exhaustedBinding();
            case "loss-grace"->graceOffline();
            case "loss-last"->graceLast();
            case "observer-late"->observerLate();
            case "pause-threshold"->delayedPause(90000,VIDEO,false,true);
            case "pause-short"->delayedPause(89999,VIDEO,false,false);
            case "pause-switch"->delayedPause(90000,LIVE,false,false);
            case "replace-threshold"->delayedPause(90000,VIDEO,true,true);
            case "replace-short"->delayedPause(89999,VIDEO,true,false);
            case "replace-switch"->delayedPause(90000,LIVE,true,false);
            case "pause-after-wake"->completedWakeThenPause();
            case "terminal-between"->terminalReturn(true);
            case "terminal-silent"->terminalReturn(false);
            case "family-home"->familyChanged(HOME);
            case "family-live"->familyChanged(LIVE);
            case "family-vod"->familyChanged(VIDEO);
            case "links-late"->linksLate();
            case "links-cosmetic"->linksCosmetic();
            case "links-unavailable"->linksUnavailable();
            case "loss-unreported"->missingLostCallback();
            case "power-hint"->transientInteractiveHint();
            case "power-home"->attachPowerChange(HOME,false);
            case "power-live"->attachPowerChange(LIVE,false);
            case "power-vod"->attachPowerChange(VIDEO,false);
            case "power-cancel"->attachPowerChange(LIVE,true);
            case "power-cold"->coldPowerChange();
            case "power-wake"->wakePowerChange(false);
            case "power-late"->wakePowerChange(true);
            case "attach-home"->attachLag(HOME,"home");
            case "attach-live"->attachLag(LIVE,"live");
            case "attach-vod"->attachLag(VIDEO,"vod");
            case "attach-back"->attachBack();
            case "attach-cold"->attachCold();
            case "attach-cancel"->attachGuards();
            case "first-registration"->firstRegistrationWithoutScreenOn();
            case "late-wake-ready"->lateWakeReady();
            case "late-wake-cancelled"->lateWakeCancelled();
            case "late-wake-network"->lateWakeNetwork();
            case "watch-power"->monitorUnavailable("power");
            case "watch-stale"->monitorUnavailable("stale");
            case "watch-uncertain"->monitorUnavailable("uncertain");
            case "watch-late"->monitorUnavailable("late");
            case "watch-short"->monitorUnavailable("short");
            case "watch-after"->monitorUnavailable("after");
            case "watch-denied"->monitorUnavailable("denied");
            case "watch-cancel"->monitorUnavailable("cancel");
            case "watch-screen"->monitorUnavailable("screen");
            case "watch-exhaust"->monitorUnavailable("exhaust");
            case "manager-cold"->managerUnavailable("cold");
            case "manager-missing"->managerUnavailable("missing");
            case "manager-throw"->managerUnavailable("throw");
            case "manager-short"->managerUnavailable("short");
            case "manager-cancel"->managerUnavailable("cancel");
            case "manager-screen"->managerUnavailable("screen");
            case "manager-power"->managerUnavailable("power");
            case "manager-power-lag"->managerUnavailable("power-lag");
            case "manager-exhaust"->managerUnavailable("exhaust");
            case "manager-denied"->managerUnavailable("denied");
            case "sample-first"->sampler("first");
            case "sample-short"->sampler("short");
            case "sample-resume"->sampler("resume");
            case "sample-wake"->sampler("wake");
            case "sample-loss"->sampler("loss");
            case "sample-lost-switch"->sampler("lost-switch");
            case "sample-network"->sampler("network");
            case "sample-links"->sampler("links");
            case "sample-duplicate"->sampler("duplicate");
            case "sample-cancel"->sampler("cancel");
            case "sample-screen"->sampler("screen");
            case "sample-exhaust"->sampler("exhaust");
            case "sample-denied"->sampler("denied");
            case "power-error-attach"->powerUnavailable("attach");
            case "power-error-change"->powerUnavailable("change");
            case "power-error-wake"->powerUnavailable("wake");
            case "power-error-ticket"->powerUnavailable("ticket");
            case "power-error-cancel"->powerUnavailable("cancel");
            case "power-error-limit"->powerUnavailable("limit");
            case "power-error-denied"->powerUnavailable("denied");
            case "power-error-cold"->powerUnavailable("cold");
            case "power-error-owner"->powerUnavailable("owner");
            default->throw new AssertionError(args[0]);
        }
        System.out.println("JAVA_BOUNDARY "+args[0]+" API="+Build.VERSION.SDK_INT+" assertions="+checks+" callbacks="+calls+" probes="+probes);
    }
}
