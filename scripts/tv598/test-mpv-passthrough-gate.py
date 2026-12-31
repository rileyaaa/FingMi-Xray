#!/usr/bin/env python3
"""Compile actual route-admission policy with inert SDK doubles, not physical sound."""
from pathlib import Path
import subprocess as sp,tempfile
R=Path(__file__).resolve().parents[2]
base=R/'tv/overrides/app/src/main/java/androidx/media3/mpvplayer'
stubs={
'android/content/Context.java':'''package android.content; public class Context {public static final String AUDIO_SERVICE="audio"; public android.media.AudioManager manager=new android.media.AudioManager(); public Intent hdmi; public Object getSystemService(String name){return manager;} public Intent registerReceiver(Object receiver,IntentFilter filter){return hdmi;}}''',
'android/content/Intent.java':'''package android.content; public class Intent {public int plug;public int[] encodings;public int getIntExtra(String key,int fallback){return plug;} public int[] getIntArrayExtra(String key){return encodings;}}''',
'android/content/IntentFilter.java':'''package android.content;public class IntentFilter {public IntentFilter(String action){}}''',
'android/os/Build.java':'''package android.os; public class Build {public static class VERSION {public static int SDK_INT=33;}}''',
'android/media/AudioDeviceInfo.java':'''package android.media;public class AudioDeviceInfo {public static final int TYPE_BLUETOOTH_A2DP=8,TYPE_BLUETOOTH_SCO=7,TYPE_WIRED_HEADPHONES=4,TYPE_WIRED_HEADSET=3,TYPE_USB_HEADSET=22,TYPE_USB_DEVICE=11;private final int type;public AudioDeviceInfo(int type){this.type=type;}public int getType(){return type;}}''',
'android/media/AudioAttributes.java':'''package android.media;public class AudioAttributes {public static final int USAGE_MEDIA=1;public static class Builder {public Builder setUsage(int value){if(value!=1)throw new AssertionError();return this;}public AudioAttributes build(){return new AudioAttributes();}}}''',
'android/media/AudioFormat.java':'''package android.media;public class AudioFormat {public static final int ENCODING_IEC61937=13,ENCODING_AC3=5,ENCODING_E_AC3=6,ENCODING_DTS=7,ENCODING_DTS_HD=8,ENCODING_DOLBY_TRUEHD=14,CHANNEL_OUT_STEREO=12;public int rate;public static class Builder {AudioFormat value=new AudioFormat();public Builder setEncoding(int n){if(n!=13)throw new AssertionError();return this;}public Builder setChannelMask(int n){if(n!=12)throw new AssertionError();return this;}public Builder setSampleRate(int n){value.rate=n;return this;}public AudioFormat build(){return value;}}}''',
'android/media/AudioManager.java':'''package android.media;public class AudioManager {public static final int GET_DEVICES_OUTPUTS=2,DIRECT_PLAYBACK_BITSTREAM_SUPPORTED=4; public static final String ACTION_HDMI_AUDIO_PLUG="hdmi",EXTRA_AUDIO_PLUG_STATE="plug",EXTRA_ENCODINGS="encodings";public AudioDeviceInfo[] devices=new AudioDeviceInfo[0];public static int support;public static boolean throwsError;public static int onlyRate; public AudioDeviceInfo[] getDevices(int flags){return devices;}public static int getDirectPlaybackSupport(AudioFormat f,AudioAttributes a){if(throwsError)throw new IllegalStateException();return onlyRate==0||onlyRate==f.rate?support:0;}}''',
'android/media/AudioTrack.java':'''package android.media;public class AudioTrack {public static boolean direct;public static boolean isDirectPlaybackSupported(AudioFormat f,AudioAttributes a){if(AudioManager.throwsError)throw new IllegalStateException();return direct&&(AudioManager.onlyRate==0||AudioManager.onlyRate==f.rate);}}''',
'androidx/media3/common/DolbyVisionOutputPolicy.java':'''package androidx.media3.common;public class DolbyVisionOutputPolicy {public @interface Mode {} public static final int AUTO=0,ASSUME_SUPPORTED=1;public static int require(int n){if(n<0||n>2)throw new IllegalArgumentException();return n;}}''',
'androidx/media3/mpvplayer/PassthroughContract.java':'''package androidx.media3.mpvplayer;
import android.content.*;import android.media.*;import android.os.Build;
public class PassthroughContract {
 static int count;
 static final MpvAndroidOptions requested=new MpvAndroidOptions.Builder().setAudioPassthroughEnabled(true).setGpuNextEnabled(true).setShaderCacheDirectory(new java.io.File("/owned/cache")).build();
 static void check(Context c,boolean wanted){var actual=MpvPassthroughGate.resolve(c,requested);if(actual.audioPassthroughEnabled!=wanted||!requested.audioPassthroughEnabled||!actual.gpuNextEnabled||!actual.shaderCacheDirectory.equals(requested.shaderCacheDirectory))throw new AssertionError("case "+count);count++;}
 public static void main(String[] args){
  Context c=new Context();Build.VERSION.SDK_INT=33;AudioManager.support=0;check(c,false);
  AudioManager.support=1;check(c,false);AudioManager.support=2;check(c,false);
  AudioManager.support=4;check(c,true);AudioManager.onlyRate=192000;check(c,true);AudioManager.onlyRate=44100;check(c,true);AudioManager.onlyRate=96000;check(c,false);AudioManager.onlyRate=0;
  AudioManager.throwsError=true;check(c,false);AudioManager.throwsError=false;
  c.manager.devices=new AudioDeviceInfo[]{new AudioDeviceInfo(8)};check(c,true);
  Build.VERSION.SDK_INT=29;AudioTrack.direct=true;check(c,false);c.manager.devices=new AudioDeviceInfo[0];check(c,true);AudioTrack.direct=false;check(c,false);
  AudioTrack.direct=true;for(int type:new int[]{3,4,7,8,11,22}){c.manager.devices=new AudioDeviceInfo[]{new AudioDeviceInfo(type)};check(c,false);}c.manager.devices=new AudioDeviceInfo[0];
  Build.VERSION.SDK_INT=28;check(c,false);c.hdmi=new Intent();c.hdmi.encodings=new int[]{5};check(c,false);c.hdmi.plug=1;check(c,true);c.hdmi.encodings=new int[]{2};check(c,false);c.hdmi.encodings=null;check(c,false);c.hdmi.encodings=new int[]{13};check(c,true);
  c.manager=null;check(c,false);
  var disabled=requested.buildUpon().setAudioPassthroughEnabled(false).build();if(MpvPassthroughGate.resolve(null,disabled)!=disabled)throw new AssertionError("disabled queried hardware");count++;
  System.out.println("TV598_MPV_PASSTHROUGH_GATE "+count+" PASS INERT_PLATFORM_ONLY");
 }
}'''}
with tempfile.TemporaryDirectory(prefix='tv598-audio-gate-') as folder:
 d=Path(folder)
 for relative,content in stubs.items():
  p=d/relative;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content)
 files=[str(p) for p in d.rglob('*.java')]+[str(base/name) for name in ('MpvAndroidOptions.java','MpvPassthroughGate.java')]
 sp.run(['javac','--release','17','-d',str(d),*files],check=True,timeout=45)
 sp.run(['java','-cp',str(d),'androidx.media3.mpvplayer.PassthroughContract'],check=True,timeout=20)
p=(base/'MpvPlayer.java').read_text()
for text in ('super(context, config.input, decoder, MpvPassthroughGate.resolve(context, config.output))','requestedOutput = config.output','new Update(requestedOutput, next)','replaceOutputOptions(MpvPassthroughGate.resolve(outputContext, next))','requestedOutput = update.before'):
 assert text in p,text
assert 'OutputSetting.putAudioPassThrough' not in p
assert 'outputOptions().audioPassthroughEnabled\n                ? AUDIO_EFFECTS_UNSUPPORTED_PASSTHROUGH' in p
print('TV598_MPV_GATE_WIRING_SOURCE_ONLY_NOT_ANDROID_OR_HDMI')
