// SPDX-License-Identifier: GPL-3.0-only
package android.app;
import android.content.*;
import android.net.ConnectivityManager;
import android.os.PowerManager;
import java.util.Set;
public final class Activity extends Context {
    public final ConnectivityManager networks;
    public final PowerManager power;
    public BroadcastReceiver receiver;
    public int receiversRegistered,receiversUnregistered,receiverFlags=-1;
    public boolean destroyed,finishing,windowFocus=true;
    public int serviceReads,serviceFailures,serviceAbsences;
    public boolean serviceDenied;
    public int receiverAttempts;
    public boolean receiverDenied,receiverFails;
    public Activity(ConnectivityManager networks,PowerManager power){this.networks=networks; this.power=power;}
    public boolean isDestroyed(){return destroyed;}
    public boolean isFinishing(){return finishing;}
    public boolean hasWindowFocus(){return windowFocus;}
    @Override public Object getSystemService(String name){
        if(!CONNECTIVITY_SERVICE.equals(name))return null;
        serviceReads++;
        if(serviceDenied)throw new SecurityException("ConnectivityManager denied");
        if(serviceFailures>0){serviceFailures--;throw new IllegalStateException("system service not ready");}
        if(serviceAbsences>0){serviceAbsences--;return null;}
        return networks;
    }
    @Override public <T> T getSystemService(Class<T> type){return type.cast(power);}
    @Override public Intent registerReceiver(BroadcastReceiver receiver,IntentFilter filter){return registerReceiver(receiver,filter,0);}
    @Override public Intent registerReceiver(BroadcastReceiver receiver,IntentFilter filter,int flags){
        receiverAttempts++;
        if(receiverDenied)throw new SecurityException("cannot observe screen");
        if(receiverFails)throw new IllegalStateException("screen receiver unavailable");
        if(this.receiver!=null || !filter.actions().equals(Set.of(Intent.ACTION_SCREEN_ON,Intent.ACTION_SCREEN_OFF)))
            throw new AssertionError("unexpected resumed receiver/filter");
        this.receiver=receiver; receiverFlags=flags; receiversRegistered++; return null;
    }
    @Override public void unregisterReceiver(BroadcastReceiver receiver){
        if(this.receiver!=receiver) throw new AssertionError("wrong receiver removed");
        this.receiver=null; receiversUnregistered++;
    }
    public void screen(String action){if(receiver==null) throw new AssertionError("not resumed"); receiver.onReceive(this,new Intent(action));}
}
