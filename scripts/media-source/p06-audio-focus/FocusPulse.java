package org.fingmi593.audiofocus;
import android.app.Instrumentation;
import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Bundle;
import android.os.SystemClock;

/** Ordinary focus request from this isolated self-target test app, no audio capture. */
public final class FocusPulse extends Instrumentation {
    private static final String PKG="org.fingmi593.audiofocus";
    private Bundle args;
    @Override public void onCreate(Bundle options) {super.onCreate(options);args=options;start();}
    @Override public void onStart() {
        Context self=getTargetContext();
        if (self==null || !PKG.equals(self.getPackageName()) || args==null
                || android.os.Build.VERSION.SDK_INT!=30) {finish(0,new Bundle());return;}
        String mode=args.getString("mode");
        if ("P06_STOCK_TV_READ".equals(mode)) {
            String state;
            try {state=FocusUi.read(getUiAutomation());}
            catch (RuntimeException refused) {state=null;}
            Bundle result=new Bundle();
            if(state!=null)result.putString("focusUi593", state);
            finish(state==null?0:-1,result);return;
        }
        if (!"API30_MEDIA_TRANSIENT".equals(mode)) {finish(0,new Bundle());return;}
        AudioManager manager=self.getSystemService(AudioManager.class);
        if (manager==null) {finish(0,new Bundle());return;}
        AudioAttributes audio=new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build();
        AudioFocusRequest request=new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(audio).setAcceptsDelayedFocusGain(false).build();
        boolean granted=false,done=false,abandoned=false;
        try {
            granted=manager.requestAudioFocus(request)==AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
            if (granted) {SystemClock.sleep(8500L);done=true;}
        } finally {
            if (granted) abandoned=manager.abandonAudioFocusRequest(request)==AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
        }
        Bundle result=new Bundle();
        if (granted && done && abandoned) result.putString("focus593","REQUEST_GRANTED_AND_ABANDONED");
        finish(granted && done && abandoned ? -1 : 0,result);
    }
}
