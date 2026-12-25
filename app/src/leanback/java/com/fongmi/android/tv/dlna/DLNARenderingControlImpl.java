package com.fongmi.android.tv.dlna;

import android.content.Context;
import android.media.AudioManager;

import org.jupnp.model.types.UnsignedIntegerFourBytes;
import org.jupnp.model.types.UnsignedIntegerTwoBytes;
import org.jupnp.support.model.Channel;
import org.jupnp.support.renderingcontrol.AbstractAudioRenderingControl;
import org.jupnp.support.renderingcontrol.lastchange.ChannelMute;
import org.jupnp.support.renderingcontrol.lastchange.ChannelVolume;
import org.jupnp.support.renderingcontrol.lastchange.RenderingControlVariable;

public class DLNARenderingControlImpl extends AbstractAudioRenderingControl {

    private final Context context;
    private final Runnable onChange;
    private Integer publishedVolume;
    private Boolean publishedMute;

    public DLNARenderingControlImpl(Context context, Runnable onChange) {
        this.context = context;
        this.onChange = onChange;
    }

    private AudioManager getAudioManager() {
        return (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
    }

    @Override
    public UnsignedIntegerFourBytes[] getCurrentInstanceIds() {
        return new UnsignedIntegerFourBytes[]{getDefaultInstanceID()};
    }

    @Override
    public boolean getMute(UnsignedIntegerFourBytes instanceId, String channelName) {
        return getAudioManager().isStreamMute(AudioManager.STREAM_MUSIC);
    }

    @Override
    public synchronized void setMute(UnsignedIntegerFourBytes instanceId, String channelName, boolean desiredMute) {
        AudioManager manager = getAudioManager();
        manager.adjustStreamVolume(AudioManager.STREAM_MUSIC, desiredMute ? AudioManager.ADJUST_MUTE : AudioManager.ADJUST_UNMUTE, 0);
        publishActualState(instanceId, manager);
    }

    @Override
    public UnsignedIntegerTwoBytes getVolume(UnsignedIntegerFourBytes instanceId, String channelName) {
        return new UnsignedIntegerTwoBytes(reportedVolume(getAudioManager()));
    }

    private int reportedVolume(AudioManager manager) {
        int current = manager.getStreamVolume(AudioManager.STREAM_MUSIC);
        int max = manager.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        return max > 0 ? (int) Math.round(current * 100.0 / max) : 100;
    }

    @Override
    public synchronized void setVolume(UnsignedIntegerFourBytes instanceId, String channelName, UnsignedIntegerTwoBytes desiredVolume) {
        AudioManager manager = getAudioManager();
        int max = manager.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        int volume = (int) Math.round(desiredVolume.getValue() * max / 100.0);
        manager.setStreamVolume(AudioManager.STREAM_MUSIC, volume, 0);
        publishActualState(instanceId, manager);
    }

    /** Called by the existing active-cast timer for ordinary TV remote changes. */
    public synchronized void refreshActualState() {
        AudioManager manager = getAudioManager();
        if (manager != null) publishActualState(getDefaultInstanceID(), manager);
    }

    private void publishActualState(UnsignedIntegerFourBytes instanceId, AudioManager manager) {
        int volume = reportedVolume(manager);
        boolean mute = manager.isStreamMute(AudioManager.STREAM_MUSIC);
        boolean changed = false;
        if (publishedVolume == null || publishedVolume != volume) {
            getLastChange().setEventedValue(instanceId,
                    new RenderingControlVariable.Volume(new ChannelVolume(Channel.Master, volume)));
            publishedVolume = volume;
            changed = true;
        }
        if (publishedMute == null || publishedMute != mute) {
            getLastChange().setEventedValue(instanceId,
                    new RenderingControlVariable.Mute(new ChannelMute(Channel.Master, mute)));
            publishedMute = mute;
            changed = true;
        }
        if (changed) onChange.run();
    }

    @Override
    protected Channel[] getCurrentChannels() {
        return new Channel[]{Channel.Master};
    }
}
