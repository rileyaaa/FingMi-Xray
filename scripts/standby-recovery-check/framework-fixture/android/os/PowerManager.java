// SPDX-License-Identifier: GPL-3.0-only
package android.os;
public final class PowerManager {
    public boolean interactive=true;
    public boolean dropAfterNextSample;
    public boolean isInteractive(){
        boolean observed=interactive;
        if(dropAfterNextSample){dropAfterNextSample=false;interactive=false;}
        return observed;
    }
}
