package org.fingmi593.wholeproof;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.os.Bundle;

/** Disposable, no permissions, self-target companion. No App changes. */
public final class P09Management extends Instrumentation {
    private String mode;
    @Override public void onCreate(Bundle inputs){
        super.onCreate(inputs);
        mode=inputs==null?null:inputs.getString("mode");
        start();
    }
    @Override public void onStart(){
        boolean okay=false;String result="P09_MGMT_PROBE_UNWITNESSED";
        try {
            boolean shape="P09_MGMT_UI".equals(mode),pixels="P09_MGMT_PIXEL".equals(mode);
            boolean pair="P09_MGMT_PIXEL_PAIR".equals(mode);
            if(shape||pixels||pair){
                UiAutomation ui=getUiAutomation();
                AccessibilityServiceInfo info=ui.getServiceInfo();
                if(info!=null){
                    info.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS|AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
                    ui.setServiceInfo(info);
                    result=shape?P09ReadUi.read(ui):pair?P09Capture.pair(ui,()->P09ReadUi.fullscreen(ui)):
                              P09Capture.read(ui,()->P09ReadUi.fullscreen(ui));
                    okay=shape?result.startsWith("P09_MGMT_UI;"):pair?result.startsWith("P09_MGMT_PAIR;"):
                              result.matches("P09_MGMT_PIXEL_(0|[1-9][0-9]{0,2})_(CLEAR|FULL|ONE|TOP_OFF)");
                }
            }
        } catch(RuntimeException ignored){okay=false;result="P09_MGMT_PROBE_UNWITNESSED";}
        Bundle witness=new Bundle();witness.putString("probe",result);sendStatus(1,witness);
        Bundle end=new Bundle();end.putString("signal",okay?"WITNESSED":"NO_MATCH");
        finish(okay?-1:0,end);
    }
}
