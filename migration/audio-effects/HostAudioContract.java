import androidx.media3.common.audio.AudioChannelMode;
import androidx.media3.common.audio.AudioEffectParameters;
import com.fongmi.android.tv.player.effect.audio.AudioEffectBands;
import com.fongmi.android.tv.player.effect.audio.AudioEffectConfig;
import com.fongmi.android.tv.player.effect.audio.AudioEffectPreset;
import com.fongmi.android.tv.setting.AudioSetting;
import java.util.Arrays;

public final class HostAudioContract {
    private static int checks;
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("fixed host audio contract " + checks);
        checks++;
    }
    public static void main(String[] args) {
        AudioSetting.reset();
        AudioEffectBands bands=AudioEffectBands.STANDARD;
        check(!AudioEffectConfig.from(bands,2).hasEffect());
        AudioSetting.putPreset(AudioEffectPreset.CUSTOM);
        short[] levels={1200,-1200,300,0,0,0,0,0,0,0};
        AudioSetting.putCustomLevels(bands,levels);
        AudioSetting.putPreamp(-1200);
        AudioSetting.putBoost(600);
        AudioSetting.putStability(37);
        AudioSetting.putBalance(25);
        AudioSetting.putCenterGain(500);
        AudioSetting.putLoudness(true);
        AudioEffectParameters p=AudioEffectConfig.from(bands,6);
        check(Arrays.equals(levels,p.getEqualizerLevelsMillibels()));
        check(Arrays.equals(new int[]{32,64,125,250,500,1000,2000,4000,8000,16000},p.getEqualizerFrequenciesHz()));
        check(p.getPreampMillibels()==-2400);
        check(p.getBoostMillibels()==600);
        check(p.getStability()==.37f);
        check(p.getBalance()==.25f);
        check(p.hasCenterGain(6));
        check(p.getCenterGainMillibels()==500);
        check(p.isLoudnessEnabled());
        check(p.shouldLimitOutput(6));
        AudioSetting.putChannelMode(AudioChannelMode.MONO);
        p=AudioEffectConfig.from(bands,2);
        check(p.getChannelMode()==AudioChannelMode.MONO);
        check(p.getBalance()==0);
        check(p.getCenterGainMillibels()==0);
        check(AudioEffectConfig.from(bands,1).getChannelMode()==AudioChannelMode.AUTO);
        AudioSetting.reset();
        check(!AudioEffectConfig.from(bands,2).hasEffect());
        System.out.println("PASS_FIXED_TV_AUDIO_CONFIG_BOUNDARY_PREFERS_ONLY "+checks);
    }
}
