package androidx.media3.exoplayer.audio;

import android.content.Context;
import androidx.media3.common.audio.AudioEffectParameters;
import androidx.media3.exoplayer.ExoPlayer;
import java.util.Arrays;

/** Actual rebuilt AAR numerical/input contract, not a fake AudioEffect. */
public final class EqualizerBandContract {
    private static int checks;
    private static void check(boolean ok, String label) {
        if (!ok) throw new AssertionError(label + " #" + checks);
        checks++;
    }
    // javac must resolve exactly the fixed host's constructor/apply/release.
    // Never invoke an Android hardware/session method on this plain JVM.
    static boolean fixedHostApi(Context c, ExoPlayer p, AudioEffectParameters config) {
        AudioEqualizerController eq = new AudioEqualizerController(c);
        try { return eq.apply(p, config); } finally { eq.release(); }
    }
    private static void reject(int... f) {
        try { AudioEqualizerController.cutoffs(f); }
        catch (IllegalArgumentException expected) { checks++; return; }
        throw new AssertionError("invalid bands accepted");
    }
    public static void main(String[] args) {
        int[] f={32,64,125,250,500,1000,2000,4000,8000,16000};
        short[] levels={1200,-1200,300,0,0,0,0,0,0,0};
        AudioEffectParameters params=new AudioEffectParameters.Builder().setEqualizerBands(f,levels).build();
        check(Arrays.equals(f,params.getEqualizerFrequenciesHz()),"real fixed parameter frequencies");
        check(Arrays.equals(levels,params.getEqualizerLevelsMillibels()),"real fixed parameter levels");
        check(params.shouldLimitOutput(2),"positive EQ limiter");
        float[] actual=AudioEqualizerController.cutoffs(params.getEqualizerFrequenciesHz());
        check(actual.length==10,"fixed ten bands");
        for (int i=0;i<f.length-1;i++) {
            // Historical source divided mHz by 1000 before multiplying.
            float old=(float)Math.sqrt(((f[i]*1000)/1000.0)*((f[i+1]*1000)/1000.0));
            check(Float.floatToIntBits(actual[i])==Float.floatToIntBits(old),"original midpoint");
        }
        check(actual[9]==20000f,"original final cutoff");
        actual[0]=0;
        check(AudioEqualizerController.cutoffs(f)[0]>0,"new independent snapshot");
        check(AudioEqualizerController.cutoffs(new int[]{100})[0]==20000f,"one band");
        check(AudioEqualizerController.cutoffs(new int[]{20000})[0]==20000f,"boundary");
        for (int i=1;i<1000;i++) {
            float[] pair=AudioEqualizerController.cutoffs(new int[]{i,i+1});
            check(pair[0]==(float)Math.sqrt((double)i*(i+1)) && pair[1]==20000f,"strict midpoint");
        }
        reject(); reject(0); reject(-1); reject(20_001); reject(2,2); reject(2,1);
        check(!AudioEffectParameters.DEFAULT.hasBands(),"no EQ default");
        System.out.println("PASS_ACTUAL_EQUALIZER_BAND_CONTRACT "+checks+" REAL_AAR_NO_ANDROID_AUDIO_SESSION");
    }
}
