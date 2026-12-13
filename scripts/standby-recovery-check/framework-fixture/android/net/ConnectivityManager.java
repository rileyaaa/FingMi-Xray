// SPDX-License-Identifier: GPL-3.0-only
package android.net;
public final class ConnectivityManager {
    public static class NetworkCallback {
        public void onAvailable(Network network){}
        public void onLost(Network network){}
        public void onLinkPropertiesChanged(Network network,LinkProperties properties){}
        public void onCapabilitiesChanged(Network network,NetworkCapabilities capabilities){}
    }
    public Network active;
    public LinkProperties links;
    public NetworkCallback callback;
    public int registered,unregistered;
    // Model a return between two synchronous samples, with no callback in between.
    public Network afterNextRead;
    public int activeFailures,linkFailures,activeReads;
    public boolean denied;
    public Network getActiveNetwork(){
        activeReads++;
        if(denied)throw new SecurityException("denied sample");
        if(activeFailures>0){activeFailures--;throw new IllegalStateException("network unavailable");}
        Network sample=active;
        if(afterNextRead!=null) {active=afterNextRead;afterNextRead=null;}
        return sample;
    }
    public LinkProperties getLinkProperties(Network network){
        if(linkFailures>0){linkFailures--;throw new IllegalStateException("links unavailable");}
        if(!network.equals(active)) throw new AssertionError("non-default network sampled");
        return links;
    }
    public void registerDefaultNetworkCallback(NetworkCallback callback){
        if(this.callback!=null) throw new AssertionError("multiple default network registrations");
        this.callback=callback; registered++;
    }
    public void unregisterNetworkCallback(NetworkCallback callback){
        if(this.callback!=callback) throw new AssertionError("wrong default network registration removed");
        this.callback=null; unregistered++;
    }
}
