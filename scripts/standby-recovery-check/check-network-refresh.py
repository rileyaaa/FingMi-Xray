#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise production TV wake retirement and OkDns with inert resolver/client doubles."""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
net = root / "catvod/src/main/java/com/github/catvod/net"
app = root / "app/src/main/java/com/fongmi/android/tv"
leanback = root / "app/src/leanback/java/com/fongmi/android/tv"
http = (net / "OkHttp.java").read_text(encoding="utf-8")
dns = (net / "OkDns.java").read_text(encoding="utf-8")
base = (app / "api/config/BaseConfig.java").read_text(encoding="utf-8")
settings = (leanback / "ui/activity/SettingActivity.java").read_text(encoding="utf-8")
startup = (app / "Startup.java").read_text(encoding="utf-8")


def method(source, name):
    match = re.search(r"^    (?:public|protected|private) [^\n]*? " + re.escape(name) +
                      r" \{.*?^    \}", source, re.M | re.S)
    if not match:
        raise ValueError(name)
    return match.group()


builder = method(http, "getBuilder()")
for seam in (".dns(dns())", "OkProxySelector selector = selector();", "builder.proxySelector(selector)"):
    if seam not in builder:
        raise ValueError("Refresh fixture needs current client wiring")
provider, = (s for s in startup.splitlines() if "OkHttp.dns().setDoh(" in s)
java = """
import java.net.InetAddress;
import java.net.UnknownHostException;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Supplier;
import java.util.stream.Collectors;

class WakeNetwork {
    @interface NonNull {}
    static class Util { static boolean containOrMatch(String a,String b) { return a.equals(b); } }
    record HttpUrl(String value) {
        static HttpUrl parse(String value) { return value.isEmpty() ? null : new HttpUrl(value); }
    }
    record Doh(String url) {
        String getName() { return url; }
        String getUrl() { return url; }
        public String toString() { return url; }
        static Doh objectFrom(String url) { return new Doh(url); }
        List<InetAddress> getHosts() { bootstraps++; return List.of(); }
    }
    static class Setting {
        static String stored;
        static String getDoh() { reads++; return stored; }
        static void putDoh(String s) { stored=s; }
    }
    static int bootstraps, reads, setups;
    static String resolved;
    interface Dns {
        Dns SYSTEM = s -> { resolved="system:"+s; return List.of(); };
        List<InetAddress> lookup(String s) throws UnknownHostException;
    }
    record DnsOverHttps(HttpUrl url) implements Dns {
        public List<InetAddress> lookup(String s) { resolved=url.value()+":"+s; return List.of(); }
        static class Builder {
            HttpUrl url;
            Builder client(OkHttpClient client) { return this; }
            Builder url(HttpUrl u) { url=u; return this; }
            Builder bootstrapDnsHosts(List<InetAddress> hosts) { return this; }
            DnsOverHttps build() { setups++; return new DnsOverHttps(url); }
        }
    }
    record Proxy(String name) {}
    static class OkProxySelector extends ArrayList<Proxy> {}
    static class OkHttpClient {
        int cancelled, evicted;
        OkDns resolver;
        OkProxySelector rules;
        OkHttpClient connectionPool() { return this; }
        void evictAll() { evicted++; }
        OkHttpClient build() { return this; }
    }
    static """ + dns[dns.index("public class OkDns"):] + """
    static class OkHttp {
        static OkHttp instance;
        static OkHttp get() { return instance; }
        OkDns dns;
        Object authenticator;
        OkProxySelector selector;
        OkHttpClient client,player;
        static OkHttpClient getBuilder() {
            OkHttpClient c=new OkHttpClient(); c.resolver=dns(); c.rules=selector(); return c;
        }
        static void cancelAll(OkHttpClient c) { c.cancelled++; }
""" + "\n".join(method(http, n) for n in (
    "dns()", "selector()", "client()", "player()", "refreshForegroundNetwork(boolean homeRecovery)"
)) + """
    }
    WakeNetwork mBinding=this,dohText=this;
    void setText(String s) {}
    void start() { """ + provider + """ }
""" + method(base,"setProxy(List<Proxy> proxy)") + method(base,"setHosts(List<String> hosts)") + method(
    settings, "setDoh(Doh doh)") + """
    static int checked, failed;
    void check(boolean ok,String id) {
        checked++;
        if (!ok) {
            if (++failed<=8) System.err.println("WAKE_FAIL "+id);
        }
    }
    void run(String config, boolean home, boolean replacement) throws Exception {
        OkHttp.instance = new OkHttp();
        bootstraps=reads=setups=0;
        Setting.stored="saved";
        start();
        if (config.equals("manual")) setDoh(new Doh("manual"));
        if (config.equals("off")) setDoh(new Doh(""));
        setHosts(List.of("station.invalid=fixture.invalid"));
        setProxy(List.of(new Proxy("configured")));
        OkHttpClient api=OkHttp.client(), player=OkHttp.player();
        if (!config.equals("pending")) api.resolver.lookup("station.invalid");
        int before=bootstraps;
        int builds=setups;
        OkHttp.refreshForegroundNetwork(home);
        String id=config+"/"+home+"/"+replacement;
        check(bootstraps==before, id+" resolver host lookup during wake");
        check(setups==builds, id+" built client on foreground thread");
        check(player.cancelled==0 && player.evicted==1 && player!=OkHttp.player(),id+" player isolation");
        check(api.cancelled==(home?1:0) && api.evicted==(home?1:0) && (api!=OkHttp.client())==home,
              id+" API retirement");
        for (OkHttpClient c : List.of(OkHttp.player(),OkHttp.client())) {
            c.resolver.lookup("station.invalid");
            String mode=config.equals("off")?"system":config.equals("manual")?"manual":"saved";
            check(resolved.equals(mode+":fixture.invalid"),id+" lost resolver or alias");
            check(c.rules.equals(List.of(new Proxy("configured"))),id+" lost source rules");
        }
        check(setups==builds+(config.equals("off")?0:1),id+" transport not renewed");
        check(reads==((config.equals("pending")||config.equals("loaded"))?1:0),id+" lost lazy provider");
        if (replacement) setDoh(new Doh("replacement"));
        else setDoh(new Doh(""));
        OkHttp.refreshForegroundNetwork(!home);
        OkHttp.player().resolver.lookup("station.invalid");
        check(resolved.equals((replacement?"replacement":"system")+":fixture.invalid"),id+" stale override");
        OkHttp.dns().clear();
        OkHttp.client().resolver.lookup("station.invalid");
        check(resolved.endsWith(":station.invalid"),id+" explicit map clear");
    }
    public static void main(String[] args) throws Exception {
        for (String config:List.of("pending","loaded","manual","off"))
            for(boolean home:List.of(true,false)) for(boolean replacement:List.of(true,false))
                new WakeNetwork().run(config,home,replacement);
        System.out.println("TV_WAKE_NETWORK "+(checked-failed)+"/"+checked+" host; no sockets or device");
        if(failed!=0) throw new AssertionError(failed);
    }
}
"""
with tempfile.TemporaryDirectory() as temp:
    path = Path(temp) / "WakeNetwork.java"
    path.write_text(java, encoding="utf-8")
    subprocess.run(["java", str(path)], check=True)
