package androidx.media3.common.audio;

import static org.junit.Assert.*;

import androidx.media3.common.C;
import androidx.media3.common.audio.AudioProcessor.AudioFormat;
import androidx.media3.common.audio.AudioProcessor.StreamMetadata;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class AudioEffectsPcmTest {
    private static final int RATE = 48000;
    private static final float EPS = 0.000002f;

    private static AudioEffectProcessor processor(AudioEffectParameters p, boolean eq, int rate, int channels, int enc) throws Exception {
        AudioEffectProcessor result = new AudioEffectProcessor();
        result.setParameters(p, eq);
        AudioFormat format = new AudioFormat(rate, channels, enc);
        assertEquals(format, result.configure(format));
        result.flush(StreamMetadata.DEFAULT);
        return result;
    }

    private static ByteBuffer floats(float... values) {
        ByteBuffer input = ByteBuffer.allocateDirect(values.length * 4).order(ByteOrder.nativeOrder());
        for (float value : values) input.putFloat(value);
        input.flip();
        return input;
    }

    private static ByteBuffer shorts(short... values) {
        ByteBuffer input = ByteBuffer.allocateDirect(values.length * 2).order(ByteOrder.nativeOrder());
        for (short value : values) input.putShort(value);
        input.flip();
        return input;
    }

    private static ByteBuffer output(AudioEffectProcessor p, ByteBuffer input) {
        int n = input.remaining();
        p.queueInput(input);
        assertFalse(input.hasRemaining());
        ByteBuffer result = p.getOutput();
        assertEquals(n, result.remaining());
        assertTrue(result.isDirect());
        assertEquals(ByteOrder.nativeOrder(), result.order());
        return result;
    }

    private static float[] read(AudioEffectProcessor p, float... input) {
        ByteBuffer b = output(p, floats(input));
        float[] result = new float[input.length];
        for (int i = 0; i < result.length; i++) result[i] = b.getFloat();
        return result;
    }

    private static void rejected(Runnable action) {
        try { action.run(); } catch (IllegalArgumentException expected) { return; }
        fail("Invalid parameter accepted");
    }

    @Test public void immutableParametersAndHeadroom() {
        assertFalse(AudioEffectParameters.DEFAULT.hasEffect());
        int[] f = {32, 1000};
        short[] l = {1200, -600};
        AudioEffectParameters.Builder b = new AudioEffectParameters.Builder().setEqualizerBands(f, l)
                .setPreampMillibels(-2400).setBoostMillibels(600).setCenterGainMillibels(600).setStability(.5f)
                .setBalance(.25f).setChannelMode(AudioChannelMode.REVERSE);
        f[0] = 9;
        l[0] = 0;
        AudioEffectParameters p = b.build();
        b.setEqualizerBands(new int[0], new short[0]);
        assertArrayEquals(new int[]{32, 1000}, p.getEqualizerFrequenciesHz());
        assertArrayEquals(new short[]{1200, -600}, p.getEqualizerLevelsMillibels());
        p.getEqualizerFrequenciesHz()[0] = 42;
        p.getEqualizerLevelsMillibels()[0] = 42;
        assertArrayEquals(new int[]{32, 1000}, p.getEqualizerFrequenciesHz());
        assertArrayEquals(new short[]{1200, -600}, p.getEqualizerLevelsMillibels());
        assertEquals(-2400, p.getPreampMillibels());
        assertEquals((float)Math.pow(10, -1.2), p.getPreampGain(), EPS);
        assertEquals(.5f, p.getStability(), 0);
        assertEquals(.25f, p.getBalance(), 0);
        assertEquals((float)Math.pow(10, .3), p.getCenterGainFactor(), EPS);
        assertTrue(p.hasCenterGain(6));
        assertFalse(p.hasCenterGain(2));
        assertTrue(p.shouldLimitOutput(2));
        assertEquals(0f, new AudioEffectParameters.Builder().setChannelMode(AudioChannelMode.MONO).setBalance(1f).build().getBalance(), 0);
        rejected(() -> new AudioEffectParameters.Builder().setEqualizerBands(new int[]{100}, new short[0]));
        rejected(() -> new AudioEffectParameters.Builder().setEqualizerBands(new int[]{0}, new short[]{1}));
        rejected(() -> new AudioEffectParameters.Builder().setEqualizerBands(new int[]{10,10}, new short[]{0,0}));
        rejected(() -> new AudioEffectParameters.Builder().setEqualizerBands(new int[]{10}, new short[]{1201}));
        rejected(() -> new AudioEffectParameters.Builder().setStability(Float.NaN));
        rejected(() -> new AudioEffectParameters.Builder().setBalance(Float.POSITIVE_INFINITY));
    }

    @Test public void bypassPreservesPcm16AndFloatBits() throws Exception {
        AudioEffectProcessor p = processor(AudioEffectParameters.DEFAULT, false, RATE, 2, C.ENCODING_PCM_16BIT);
        short[] samples = {Short.MIN_VALUE, -123, 0, Short.MAX_VALUE};
        ByteBuffer b = output(p, shorts(samples));
        for (short value : samples) assertEquals(value, b.getShort());
        p.queueEndOfStream();
        assertTrue(p.isEnded());
        p = processor(AudioEffectParameters.DEFAULT, false, RATE, 2, C.ENCODING_PCM_FLOAT);
        int[] bits = {0x80000000, 0x7fc01234, 0x3e800000, 0x7f800000};
        ByteBuffer in = ByteBuffer.allocateDirect(bits.length * 4).order(ByteOrder.nativeOrder());
        for (int v : bits) in.putInt(v);
        in.flip();
        b = output(p, in);
        for (int v : bits) assertEquals(v, b.getInt());
    }

    @Test public void floatAndPcm16GainWithoutDoublePreamp() throws Exception {
        AudioEffectParameters cfg = new AudioEffectParameters.Builder()
                .setEqualizerBands(new int[]{1000}, new short[]{1200})
                .setPreampMillibels(-1200).build();
        // With the hardware equalizer lane selected, the PCM processor must
        // apply exactly the supplied -12 dB headroom, not -24 dB.
        AudioEffectProcessor p = processor(cfg, false, RATE, 2, C.ENCODING_PCM_FLOAT);
        float gain = (float)Math.pow(10, -0.6);
        assertArrayEquals(new float[]{.5f * gain, -.25f * gain}, read(p,.5f,-.25f), EPS);
        p = processor(cfg, false, RATE, 2, C.ENCODING_PCM_16BIT);
        ByteBuffer b = output(p, shorts((short)16384, (short)-8192));
        assertEquals(Math.round(.5f * gain * Short.MAX_VALUE), b.getShort());
        assertEquals(Math.round(-.25f * gain * Short.MAX_VALUE), b.getShort());
    }

    @Test public void channelMatricesAndBalance() throws Exception {
        AudioEffectParameters reverse = new AudioEffectParameters.Builder().setChannelMode(AudioChannelMode.REVERSE).setBalance(.25f).build();
        AudioEffectProcessor p = processor(reverse, false, RATE, 2, C.ENCODING_PCM_FLOAT);
        assertArrayEquals(new float[]{.225f, .2f}, read(p,.2f,.3f), EPS);
        AudioEffectParameters mono = new AudioEffectParameters.Builder().setChannelMode(AudioChannelMode.MONO).build();
        p = processor(mono, false, RATE, 2, C.ENCODING_PCM_FLOAT);
        float m = .7071f * (.1f + .2f);
        assertArrayEquals(new float[]{m,m}, read(p,.1f,.2f), EPS);
        AudioEffectParameters stereo = new AudioEffectParameters.Builder().setChannelMode(AudioChannelMode.STEREO).setCenterGainMillibels(600).build();
        p = processor(stereo,false,RATE,6,C.ENCODING_PCM_FLOAT);
        float c = .1f * (float)Math.pow(10,.3);
        float left = .1f + c * .7071f + .02f * .5f + .03f * .7071f;
        float right = .2f + c * .7071f + .02f * .5f + .04f * .7071f;
        assertArrayEquals(new float[]{left,right,0,0,0,0},read(p,.1f,.2f,.1f,.02f,.03f,.04f), EPS);
    }

    private static float[] tone(int rate, int hz, int frames) {
        float[] input = new float[frames * 2];
        for (int i=0;i<frames;i++) input[i*2] = .025f * (float)Math.sin(2*Math.PI*hz*i/rate);
        return input;
    }

    private static double rms(float[] data, int start) {
        double sum=0;
        for (int i=start;i<data.length;i+=2) sum += data[i]*data[i];
        return Math.sqrt(sum/((data.length-start)/2));
    }

    @Test public void realSoftwareEqualizerUsesExplicitHzAndIsolatesChannels() throws Exception {
        float[] input=tone(RATE,1000,24000);
        AudioEffectParameters p1=new AudioEffectParameters.Builder().setEqualizerBands(new int[]{1000},new short[]{600}).build();
        AudioEffectProcessor p=processor(p1,true,RATE,2,C.ENCODING_PCM_FLOAT);
        float[] result=read(p,input);
        assertEquals(Math.pow(10,.3),rms(result,24000)/rms(input,24000),.02);
        for(int i=1;i<result.length;i+=2) assertEquals(0f,result[i],0);
        AudioEffectParameters p2=new AudioEffectParameters.Builder().setEqualizerBands(new int[]{RATE/2},new short[]{600}).build();
        p.setParameters(p2,true);
        assertArrayEquals(input,read(p,input),EPS);
        p.setParameters(p1,true);
        assertArrayEquals(result,read(p,input),EPS);
    }

    @Test public void limiterNonFiniteAndIncompleteFrames() throws Exception {
        AudioEffectParameters cfg = new AudioEffectParameters.Builder().setBoostMillibels(2000).build();
        AudioEffectProcessor p=processor(cfg,false,RATE,2,C.ENCODING_PCM_FLOAT);
        float[] result=read(p,1,-1,Float.NaN,Float.POSITIVE_INFINITY);
        assertEquals(.98f,result[0],EPS);
        assertEquals(-.98f,result[1],EPS);
        assertEquals(0,result[2],0);
        assertEquals(0,result[3],0);
        ByteBuffer bad=floats(.2f);
        try {p.queueInput(bad);fail("partial frame accepted");}
        catch(IllegalStateException expected){assertEquals(0,bad.position());}
        assertEquals(AudioFormat.NOT_SET,p.configure(new AudioFormat(RATE,2,C.ENCODING_PCM_8BIT)));
        assertEquals(AudioFormat.NOT_SET,p.configure(new AudioFormat(0,2,C.ENCODING_PCM_FLOAT)));
    }

    @Test public void loudnessStabilityChunkAndFlushEquivalence() throws Exception {
        AudioEffectParameters cfg=new AudioEffectParameters.Builder().setLoudnessEnabled(true).setStability(.7f).build();
        float[] input=tone(RATE,500,96000);
        AudioEffectProcessor a=processor(cfg,false,RATE,2,C.ENCODING_PCM_FLOAT);
        float[] whole=read(a,input);
        assertTrue(Math.abs(rms(whole,96000)-rms(input,96000))>.001);
        for(float v:whole) assertTrue(Float.isFinite(v)&&Math.abs(v)<=.98f+EPS);
        AudioEffectProcessor b=processor(cfg,false,RATE,2,C.ENCODING_PCM_FLOAT);
        float[] split=new float[input.length];
        for(int i=0;i<input.length;i+=2048) {
            int end=Math.min(input.length,i+2048);
            float[] part=read(b,Arrays.copyOfRange(input,i,end));
            System.arraycopy(part,0,split,i,part.length);
        }
        assertArrayEquals(whole,split,0);
        a.flush(StreamMetadata.DEFAULT);
        assertArrayEquals(whole,read(a,input),0);
    }

    @Test public void pendingFormatUsesOldRateUntilFlushAndResetBypasses() throws Exception {
        AudioEffectParameters cfg=new AudioEffectParameters.Builder().setLoudnessEnabled(true).setStability(.6f).build();
        AudioEffectProcessor p=processor(cfg,false,RATE,2,C.ENCODING_PCM_FLOAT);
        AudioEffectProcessor reference=processor(cfg,false,RATE,2,C.ENCODING_PCM_FLOAT);
        float[] input=tone(RATE,400,12000);
        assertArrayEquals(read(reference,input),read(p,input),0);
        AudioFormat next=new AudioFormat(32000,2,C.ENCODING_PCM_FLOAT);
        assertEquals(next,p.configure(next));
        assertArrayEquals(read(reference,input),read(p,input),0);
        p.flush(StreamMetadata.DEFAULT);
        float[] nextInput=tone(32000,400,12000);
        reference=processor(cfg,false,32000,2,C.ENCODING_PCM_FLOAT);
        assertArrayEquals(read(reference,nextInput),read(p,nextInput),0);
        p.resetParameters();
        assertArrayEquals(nextInput,read(p,nextInput),0);
        p.reset();
        assertFalse(p.isActive());
    }
}
