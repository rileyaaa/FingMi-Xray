package androidx.media3.exoplayer.mediacodec;

import android.view.Display;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.exoplayer.DecoderMode;

/** Use enumerated codecs and the attached display's advertised HDR types, not codec-name guesses. */
public final class VideoDecoderSupport {
    private final Display display;
    public VideoDecoderSupport(Display display) { this.display=display; }
    public boolean supports(Format format,boolean hdr) {
        try { return supports(format,hdr,DecoderMode.AUTO); }
        catch(MediaCodecUtil.DecoderQueryException failure) { return false; }
    }
    public boolean supports(Format format,boolean hdr,DecoderMode mode) throws MediaCodecUtil.DecoderQueryException {
        if(format==null || format.sampleMimeType==null || mode==DecoderMode.FFMPEG || hdr&&!hdrDisplay(format)) return false;
        for(MediaCodecInfo codec:MediaCodecUtil.getDecoderInfos(format.sampleMimeType,false,false)) {
            if(mode==DecoderMode.HARDWARE&&!codec.hardwareAccelerated || mode==DecoderMode.SOFTWARE&&!codec.softwareOnly) continue;
            if(format.width>0 && format.height>0 && !codec.isVideoSizeAndRateSupportedV21(format.width,format.height,format.frameRate)) continue;
            // Codec/profile capability includes HDR transfer/profile, not just the container MIME.
            var profile=MediaCodecUtil.getCodecProfileAndLevel(format);
            if(profile!=null) {
                boolean matched=false;
                for(var level:codec.getProfileLevels()) if(level.profile==profile.first && level.level>=profile.second) {matched=true;break;}
                if(!matched) continue;
            }
            return true;
        }
        return false;
    }
    private boolean hdrDisplay(Format format) {
        if(display==null || display.getHdrCapabilities()==null) return false;
        int required=MimeTypes.VIDEO_DOLBY_VISION.equals(format.sampleMimeType) ? Display.HdrCapabilities.HDR_TYPE_DOLBY_VISION :
                format.colorInfo!=null && format.colorInfo.colorTransfer==C.COLOR_TRANSFER_HLG ? Display.HdrCapabilities.HDR_TYPE_HLG :
                Display.HdrCapabilities.HDR_TYPE_HDR10;
        for(int type:display.getHdrCapabilities().getSupportedHdrTypes()) if(type==required) return true;
        return false;
    }
}
