// SPDX-License-Identifier: GPL-3.0-only
package android.net;

import android.os.Handler;
public final class ConnectivityManager {
    public static class NetworkCallback {
        public void onAvailable(Network network){}
        public void onLost(Network network){}
        public void onLinkPropertiesChanged(Network network,LinkProperties properties){}
        public void onCapabilitiesChanged(Network network,NetworkCapabilities capabilities){}
    }
    public Network active;
    public LinkProperties links;
    public NetworkCallback callback,discarded;
    public Handler callbackHandler;
    public int registered,unregistered,registrationAttempts,registrationFailures;
    public boolean registrationDenied,failedAfterAttach,failFirstDetach;
    public int unregistrationAttempts,unregistrationFailures;
    public boolean unregistrationDenied;
    // Model a return between two synchronous samples, with no callback in between.
    public Network afterNextRead,secondary;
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
        if(!network.equals(active) && !network.equals(secondary)) throw new AssertionError("non-default network sampled");
        return links;
    }
    public void registerDefaultNetworkCallback(NetworkCallback callback){
        registrationAttempts++;
        if(registrationDenied)throw new SecurityException("denied monitor");
        if(registrationFailures>0){registrationFailures--;throw new IllegalStateException("monitor not ready");}
        if(this.callback!=null) throw new AssertionError("multiple default network registrations");
        this.callback=callback; registered++;
        if(failedAfterAttach){failedAfterAttach=false;discarded=callback;throw new IllegalStateException("late failure");}
    }
    public void registerDefaultNetworkCallback(NetworkCallback callback,Handler handler){
        registerDefaultNetworkCallback(callback);
        callbackHandler=handler;
    }
    public void dispatchLost(Network network,Runnable after){
        NetworkCallback original=callback;
        if(original==null)throw new AssertionError("missing default callback fixture");
        var action=(Runnable)()->{original.onLost(network);if(after!=null)after.run();};
        if(callbackHandler==null)action.run();
        else callbackHandler.post(action);
    }
    public void unregisterNetworkCallback(NetworkCallback callback){
        unregistrationAttempts++;
        if(unregistrationDenied)throw new SecurityException("denied cleanup");
        if(this.callback==null)throw new IllegalArgumentException("monitor was not registered");
        if(this.callback!=callback) throw new AssertionError("wrong default network registration removed");
        if(failFirstDetach){failFirstDetach=false;throw new IllegalStateException("detach uncertain");}
        if(unregistrationFailures>0){unregistrationFailures--;throw new IllegalStateException("detach still uncertain");}
        this.callback=null; this.callbackHandler=null; unregistered++;
    }
}
