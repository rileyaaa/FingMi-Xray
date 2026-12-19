package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.os.SystemClock;
import java.util.function.BooleanSupplier;
import org.fingmi593.wholeproof.SkipControlsRead.Label;
import org.fingmi593.wholeproof.SkipControlsRead.Role;

/** Bridge for a future, separately scoped synthetic TV helper mode. */
final class ManualV10Mode {
    record Request(Role role, Label label) { }
    static Request exact(String text) {
        if(text==null)return null;
        return switch(text) {
            case "V10_OP_OFF" -> new Request(Role.OP,Label.OFF);
            case "V10_OP_ONE" -> new Request(Role.OP,Label.ONE);
            case "V10_OP_AUTO" -> new Request(Role.OP,Label.AUTO);
            case "V10_ED_OFF" -> new Request(Role.ED,Label.OFF);
            case "V10_ED_ONE" -> new Request(Role.ED,Label.ONE);
            case "V10_ED_AUTO" -> new Request(Role.ED,Label.AUTO);
            default -> null;
        };
    }
    static String evaluate(String text,SkipControlAction.Wire wire) throws InterruptedException {
        var target=exact(text);
        if(target==null||wire==null)return "V10_MANUAL_SCOPE_REFUSED";
        var result=SkipControlAction.positioned(wire,target.role(),target.label(),7200);
        if(result.failure()!=null)return "V10_MANUAL_CONTROL_REFUSED_"+result.failure().name();
        if(target.role()==Role.ED&&target.label()==Label.AUTO) {
            var pair=SkipControlsRead.pair(result.witness(),wire.owned());
            if(pair==null||pair.fullscreen()||!pair.controls().stream().anyMatch(c->c.role()==Role.OP&&c.label()==Label.AUTO))
                return "V10_MANUAL_CONTROL_REFUSED_SIBLING_NOT_AUTO";
        }
        return expected(text);
    }
    static String expected(String text) {
        var target=exact(text);
        return target==null?null:"V10_MANUAL_CONTROL_"+target.role().name()+"_"+target.label().name()+"_VERIFIED";
    }
    static String android(String text,UiAutomation ui,BooleanSupplier ownedFullscreen) throws InterruptedException {
        if(exact(text)==null||ui==null||ownedFullscreen==null)return "V10_MANUAL_SCOPE_REFUSED";
        return evaluate(text,new SkipControlAction.Wire() {
            @Override public long now(){return SystemClock.uptimeMillis();}
            @Override public SkipControlsRead.Owned owned(){
                return SkipControlsRead.sample(ui,ownedFullscreen.getAsBoolean());
            }
            @Override public boolean input(SkipControlAction.Key key){return SkipRemoteAndroid.input(ui,key);}
            @Override public void waitRead(long time)throws InterruptedException{Thread.sleep(time);}
        });
    }
}
