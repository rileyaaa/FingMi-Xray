package androidx.media3.exoplayer;

import androidx.media3.exoplayer.trackselection.DecodeTrackSelector;

import java.util.Objects;
import java.util.concurrent.CopyOnWriteArrayList;

/** The player and its preload selectors see the same live choices. */
public final class DecoderManager {
    private final CopyOnWriteArrayList<DecodeTrackSelector> selectors = new CopyOnWriteArrayList<>();
    private final DecoderSelection state;
    private ExoPlayer owner;
    private volatile String audioName="", videoName="";
    private boolean tunneling;

    public DecoderManager(DecoderMode audio, DecoderMode video) {
        state = new DecoderSelection(audio, video, this::refresh);
    }

    public void registerTrackSelector(DecodeTrackSelector selector) {
        selectors.addIfAbsent(Objects.requireNonNull(selector));
        selector.setParameters(selector.buildUponParameters().setTunnelingEnabled(tunneling));
    }

    public void attach(ExoPlayer player) {
        if (owner != null && owner != player) throw new IllegalStateException("Player already attached");
        owner = Objects.requireNonNull(player);
    }

    public void detach() {
        owner = null;
        selectors.clear();
    }

    public void refresh() {
        for (DecodeTrackSelector selector : selectors) selector.refreshDecoderSelection();
    }

    public void setTunnelingEnabled(boolean enabled) {
        tunneling=enabled;
        for(var selector:selectors)selector.setParameters(selector.buildUponParameters().setTunnelingEnabled(enabled));
    }

    public String preferredDecoderName(int type) {
        return type==androidx.media3.common.C.TRACK_TYPE_VIDEO?videoName:audioName;
    }

    public void setPreferredDecoderName(int type,String name) {
        if(type!=androidx.media3.common.C.TRACK_TYPE_VIDEO&&type!=androidx.media3.common.C.TRACK_TYPE_AUDIO)
            throw new IllegalArgumentException("Expected audio/video track");
        Objects.requireNonNull(name);
        if(name.length()>256||name.indexOf('\0')>=0)throw new IllegalArgumentException("Invalid codec name");
        String old=preferredDecoderName(type);
        if(old.equals(name))return;
        if(type==androidx.media3.common.C.TRACK_TYPE_VIDEO)videoName=name;else audioName=name;
        try{
            refresh();
            restartNamedDecoder();
        }catch(RuntimeException error){
            if(type==androidx.media3.common.C.TRACK_TYPE_VIDEO)videoName=old;else audioName=old;throw error;
        }
    }

    private void restartNamedDecoder() {
        ExoPlayer player=owner;
        if(player==null || player.getPlayerError()!=null ||
                (player.getPlaybackState()!=androidx.media3.common.Player.STATE_READY &&
                player.getPlaybackState()!=androidx.media3.common.Player.STATE_BUFFERING))return;
        var item=player.getCurrentMediaItem();
        long position=player.getContentPosition();
        int index=player.getCurrentMediaItemIndex();
        player.stop();
        if(owner==player && player.getCurrentMediaItem()==item && player.getCurrentMediaItemIndex()==index){
            player.seekTo(index,position);
            player.prepare();
        }
    }

    public androidx.media3.common.DecoderMode getDecoderMode(int type) {
        return (type==androidx.media3.common.C.TRACK_TYPE_VIDEO?getVideoMode():getAudioMode()).toCommonDecoderMode();
    }

    public void setDecoderMode(int type,androidx.media3.common.DecoderMode value) {
        if(type!=androidx.media3.common.C.TRACK_TYPE_VIDEO && type!=androidx.media3.common.C.TRACK_TYPE_AUDIO)
            throw new IllegalArgumentException("Expected audio/video track");
        DecoderMode next=DecoderMode.fromCommonDecoderMode(Objects.requireNonNull(value));
        boolean video=type==androidx.media3.common.C.TRACK_TYPE_VIDEO;
        boolean modeChanged=(video?getVideoMode():getAudioMode())!=next;
        String previous=preferredDecoderName(type);
        if(video)videoName="";else audioName="";
        try {
            state.select(video,next);
            // A lane change already reselects renderers. Clearing just a name
            // needs a codec restart, but never prepare twice under the old lane.
            if(!modeChanged && !previous.isEmpty()){refresh();restartNamedDecoder();}
        } catch(RuntimeException error){
            if(video)videoName=previous;else audioName=previous;
            throw error;
        }
    }

    public java.util.List<androidx.media3.common.DecoderMode> getAvailableDecoderModes(android.content.Context context,int type) {
        return DecoderMode.getSupportedModes(type);
    }

    public java.util.List<String> getDecoderNames(android.content.Context context,int type) {
        String prefix=type==androidx.media3.common.C.TRACK_TYPE_VIDEO?"video/":type==androidx.media3.common.C.TRACK_TYPE_AUDIO?"audio/":null;
        if(prefix==null)return java.util.List.of();
        java.util.LinkedHashSet<String> names=new java.util.LinkedHashSet<>();
        for(android.media.MediaCodecInfo codec:new android.media.MediaCodecList(android.media.MediaCodecList.REGULAR_CODECS).getCodecInfos()){
            if(codec.isEncoder())continue;
            for(String mime:codec.getSupportedTypes())if(mime.startsWith(prefix)){names.add(codec.getName());break;}
        }
        return java.util.List.copyOf(names);
    }

    private static boolean decoderFailure(androidx.media3.common.PlaybackException error) {
        return error!=null&&(error.errorCode==androidx.media3.common.PlaybackException.ERROR_CODE_DECODER_INIT_FAILED
                ||error.errorCode==androidx.media3.common.PlaybackException.ERROR_CODE_DECODING_FAILED
                ||error.errorCode==androidx.media3.common.PlaybackException.ERROR_CODE_AUDIO_TRACK_INIT_FAILED);
    }

    public boolean canRetryAfterTunnelingChange(androidx.media3.common.PlaybackException error,boolean enabled) {
        return decoderFailure(error);
    }
    public boolean canRetryAfterDecoderNameChange(androidx.media3.common.PlaybackException error,int type) {
        return decoderFailure(error)&&(type==androidx.media3.common.C.TRACK_TYPE_AUDIO||type==androidx.media3.common.C.TRACK_TYPE_VIDEO);
    }
    public boolean canRetryWithDecoderMode(androidx.media3.common.PlaybackException error,int type,androidx.media3.common.DecoderMode mode) {
        return decoderFailure(error)&&DecoderMode.getSupportedModes(type).contains(mode);
    }

    public DecoderSelection selection() { return state; }
    public DecoderMode getAudioMode() { return state.audio(); }
    public DecoderMode getVideoMode() { return state.video(); }
    public void selectAudioDecoder(DecoderMode mode) { state.select(false, mode); }
    public void selectVideoDecoder(DecoderMode mode) { state.select(true, mode); }
}
