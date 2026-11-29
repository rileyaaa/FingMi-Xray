package com.fongmi.android.tv.player.effect.video;

import androidx.media3.common.Effect;
import androidx.media3.common.VideoFrameProcessor;
import androidx.media3.effect.VideoAdjustment;
import androidx.media3.exoplayer.ExoPlayer;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Actual fixed host profile/controller + rebuilt AAR classes. The player
 * message sink is a boundary double; no Android renderer is claimed here. */
public final class HostVideoContract {
    private static int checks;
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what + " #" + checks);
        checks++;
    }
    private static Object field(Object o, String name) throws Exception {
        Field f = o.getClass().getDeclaredField(name);
        f.setAccessible(true);
        return f.get(o);
    }
    private static Object call(Object o, String name) throws Exception {
        Method m = o.getClass().getDeclaredMethod(name);
        m.setAccessible(true);
        return m.invoke(o);
    }
    private static void equal(float expected, Object actual, String name) {
        check(Float.floatToIntBits(expected) == Float.floatToIntBits((Float)actual), name);
    }
    // Original c616c0aa ColorToneAdjustEffect.createColorMatrix formula.
    private static float[] originalMatrix(VideoEffectProfile p) {
        float r = .2126f, g = .7152f, b = .0722f;
        float inv = 1f - p.saturation, c = p.contrast, s = p.saturation;
        float red = p.redGain(), blue = p.blueGain(), offset = p.brightness + .5f * (1f - c);
        return new float[]{
            (r*inv+s)*c*red, r*inv*c, r*inv*c*blue, 0f,
            g*inv*c*red, (g*inv+s)*c, g*inv*c*blue, 0f,
            b*inv*c*red, b*inv*c, (b*inv+s)*c*blue, 0f,
            offset*red, offset, offset*blue, 1f};
    }
    private static void checkProfile(VideoEffectProfile p) throws Exception {
        VideoAdjustment a = p.toAdjustment();
        equal(p.saturation, field(a,"saturation"),"saturation");
        equal(p.contrast, field(a,"contrast"),"contrast");
        equal(p.brightness, field(a,"brightness"),"brightness");
        equal(p.gamma, field(a,"gamma"),"gamma");
        equal(p.hue, field(a,"hue"),"hue");
        equal(p.redGain(), field(a,"redGain"),"redGain");
        equal(p.blueGain(), field(a,"blueGain"),"blueGain");
        equal(p.sharpness, field(a,"sharpness"),"sharpness");
        equal(p.threshold, field(a,"threshold"),"threshold");
        equal(p.shadowLift, field(a,"shadowLift"),"shadowLift");
        androidx.media3.effect.ColorToneAdjustEffect color = new androidx.media3.effect.ColorToneAdjustEffect();
        androidx.media3.effect.DetailAdjustEffect detail = new androidx.media3.effect.DetailAdjustEffect();
        color.setAdjustment(a);
        detail.setAdjustment(a);
        Object old = call(color,"getParameters");
        float[] matrix = (float[])field(old,"colorMatrix");
        check(Arrays.equals(matrix,originalMatrix(p)), "historical column-major matrix");
        equal(p.gamma,field(old,"gamma"),"snapshot gamma");
        equal(p.hue,field(old,"hue"),"snapshot hue");
        check((Boolean)field(old,"noOp")== (p.isColorNoOp()&&p.isToneNoOp()),"snapshot neutral");
        check(call(detail,"getAdjustment")==a,"actual immutable detail snapshot");
        check(!color.isNoOp(1920,1080)&&!detail.isNoOp(1920,1080),"mutable graph must not be elided");
        color.setAdjustment(VideoAdjustment.DEFAULT);
        detail.setAdjustment(VideoAdjustment.DEFAULT);
        check(call(color,"getParameters")!=old,"snapshot replacement");
        check(Arrays.equals(matrix,originalMatrix(p)),"prior color snapshot unchanged");
        check(call(detail,"getAdjustment")==VideoAdjustment.DEFAULT,"detail update");
    }

    private static void rejected(Runnable action) {
        try { action.run(); } catch (IllegalArgumentException expected) { checks++; return; }
        throw new AssertionError("invalid adjustment accepted");
    }

    private static void liveController() throws Exception {
        List<List<?>> calls=new ArrayList<>();
        boolean[] playing={true};
        ExoPlayer player=(ExoPlayer)Proxy.newProxyInstance(ExoPlayer.class.getClassLoader(),
            new Class<?>[]{ExoPlayer.class},(proxy,method,args)->{
                if(method.getName().equals("getPlayWhenReady")) return playing[0];
                if(method.getName().equals("setVideoEffects")) { calls.add((List<?>)args[0]); return null; }
                throw new AssertionError("unexpected player boundary call "+method.getName());
            });
        ExoVideoEffectController c=new ExoVideoEffectController();
        c.apply(player,VideoEffectProfile.off());
        check(calls.isEmpty(),"off never configures");
        VideoEffectProfile colorOnly=VideoEffectProfile.custom(1.2f,1f,0,0,0,1,0,0);
        c.apply(player,colorOnly);
        check(calls.size()==1&&calls.get(0).size()==2,"both live effects installed");
        List<?> original=calls.get(0);
        Object detail=original.get(1);
        check(detail instanceof androidx.media3.effect.DetailAdjustEffect,"detail present while neutral");
        check(!((androidx.media3.effect.DetailAdjustEffect)detail).isNoOp(640,480),"future detail not elided");
        VideoEffectProfile detailOnly=VideoEffectProfile.custom(1,1,0,.4f,.1f,1,0,0);
        c.apply(player,detailOnly);
        check(calls.size()==1,"playing update does not replace graph");
        equal(.4f,field(call(detail,"getAdjustment"),"sharpness"),"live sharpness update");
        playing[0]=false;
        c.apply(player,VideoEffectProfile.of(VideoEffectPreset.CINEMA));
        check(calls.size()==2&&calls.get(1)==VideoFrameProcessor.REDRAW,"actual paused REDRAW marker");
        c.apply(player,VideoEffectProfile.off());
        check(calls.size()==3&&calls.get(2).isEmpty(),"clear real graph");
        c.clear(player);
        check(calls.size()==3,"clear idempotent");
        c.apply(player,detailOnly);
        check(calls.size()==4&&calls.get(3)==original,"reapply same owned instances");
        c.clear(player);
        check(calls.size()==5&&calls.get(4).isEmpty(),"final clear");
    }

    public static void main(String[] args) throws Exception {
        for(int i=VideoEffectPreset.OFF;i<=VideoEffectPreset.CUSTOM;i++) checkProfile(VideoEffectProfile.of(i));
        checkProfile(VideoEffectProfile.custom(.5f,.5f,-.2f,.8f,.6f,.5f,-180,-100));
        checkProfile(VideoEffectProfile.custom(2f,1.8f,.2f,.8f,.6f,2f,180,100));
        rejected(()->new VideoAdjustment.Builder().setGamma(0));
        rejected(()->new VideoAdjustment.Builder().setSaturation(Float.NaN));
        rejected(()->new VideoAdjustment.Builder().setShadowLift(1.01f));
        rejected(()->new VideoAdjustment.Builder().setRedGain(Float.POSITIVE_INFINITY));
        rejected(()->new VideoAdjustment.Builder().setThreshold(-.01f));
        if (args.length == 1 && args[0].equals("--profiles-only")) {
            System.out.println("PASS_FIXED_TV_VIDEO_PROFILE_SNAPSHOTS "+checks+" ACTUAL_AAR_PLAIN_JVM_NO_ANDROID_RUNTIME");
            return;
        }
        if (args.length != 0) throw new IllegalArgumentException("unexpected test arguments");
        liveController();
        System.out.println("PASS_FIXED_TV_VIDEO_PROFILE_AND_LIVE_CONTROLLER "+checks+" PLAYER_MESSAGE_BOUNDARY_DOUBLE_NO_DEVICE");
    }
}
