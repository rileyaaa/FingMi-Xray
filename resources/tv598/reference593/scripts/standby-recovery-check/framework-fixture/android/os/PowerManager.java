// SPDX-License-Identifier: GPL-3.0-only
package android.os;
public final class PowerManager {
    public boolean interactive=true;
    public boolean dropAfterNextSample;
    public int failures;
    public boolean denied;
    public boolean isInteractive(){
        if(denied)throw new SecurityException("no power service");
        if(failures>0){failures--;throw new IllegalStateException("power service not ready");}
        boolean observed=interactive;
        if(dropAfterNextSample){dropAfterNextSample=false;interactive=false;}
        return observed;
    }
}
