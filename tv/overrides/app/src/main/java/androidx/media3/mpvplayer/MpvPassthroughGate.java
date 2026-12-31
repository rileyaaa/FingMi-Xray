package androidx.media3.mpvplayer;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.os.Build;

/** Admission gate, not a receipt that every encoded format works on physical HDMI.
 * The bundled mpv AudioTrack backend uses a stereo IEC61937 carrier. Never force
 * that carrier on a speaker-only route. Keep the viewer's stored preference.
 * Public API boundary: https://developer.android.com/training/tv/playback/audio-capabilities
 * Older ambiguous routes conservatively decode PCM; this is not sink certification.
 */
final class MpvPassthroughGate {
    private MpvPassthroughGate() {}

    static MpvAndroidOptions resolve(Context context, MpvAndroidOptions requested) {
        return requested.audioPassthroughEnabled && !available(context)
                ? requested.buildUpon().setAudioPassthroughEnabled(false).build() : requested;
    }

    @SuppressWarnings("deprecation")
    static boolean available(Context context) {
        try {
            AudioManager manager = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
            if (manager == null) return false;
            // Before API33 the direct-support query includes inactive outputs.
            // Prefer safe PCM when an uncompressed peripheral makes routing ambiguous.
            if (Build.VERSION.SDK_INT < 33) {
                for (AudioDeviceInfo device : manager.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                    switch (device.getType()) {
                        case AudioDeviceInfo.TYPE_BLUETOOTH_A2DP:
                        case AudioDeviceInfo.TYPE_BLUETOOTH_SCO:
                        case AudioDeviceInfo.TYPE_WIRED_HEADPHONES:
                        case AudioDeviceInfo.TYPE_WIRED_HEADSET:
                        case AudioDeviceInfo.TYPE_USB_HEADSET:
                        case AudioDeviceInfo.TYPE_USB_DEVICE:
                            return false;
                        default: break;
                    }
                }
            }
            if (Build.VERSION.SDK_INT >= 29) {
                AudioAttributes attributes = new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA).build();
                for (int rate : new int[]{48000, 44100, 192000}) {
                    AudioFormat carrier = new AudioFormat.Builder()
                            .setEncoding(AudioFormat.ENCODING_IEC61937)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).setSampleRate(rate).build();
                    if (Build.VERSION.SDK_INT >= 33) {
                        if ((AudioManager.getDirectPlaybackSupport(carrier, attributes)
                                & AudioManager.DIRECT_PLAYBACK_BITSTREAM_SUPPORTED) != 0) return true;
                    } else if (AudioTrack.isDirectPlaybackSupported(carrier, attributes)) return true;
                }
                return false;
            }
            // API24–28 has no public direct-format query. Use the standard HDMI
            // capability broadcast; an absent/unknown sink remains ordinary PCM.
            Intent hdmi = context.registerReceiver(null, new IntentFilter(AudioManager.ACTION_HDMI_AUDIO_PLUG));
            if (hdmi == null || hdmi.getIntExtra(AudioManager.EXTRA_AUDIO_PLUG_STATE, 0) != 1) return false;
            int[] encodings = hdmi.getIntArrayExtra(AudioManager.EXTRA_ENCODINGS);
            if (encodings == null) return false;
            for (int value : encodings) {
                if (value == AudioFormat.ENCODING_IEC61937 || value == AudioFormat.ENCODING_AC3
                        || value == AudioFormat.ENCODING_E_AC3 || value == AudioFormat.ENCODING_DTS
                        || value == AudioFormat.ENCODING_DTS_HD || value == AudioFormat.ENCODING_DOLBY_TRUEHD) return true;
            }
        } catch (RuntimeException | LinkageError unavailable) {
            // OEM capability errors cannot make an otherwise decodable movie fail.
        }
        return false;
    }
}
