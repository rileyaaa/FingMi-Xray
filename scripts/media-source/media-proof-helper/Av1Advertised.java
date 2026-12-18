package org.fingmi593.wholeproof;

import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;

import java.util.Locale;

/** Advisory Android API capabilities only. Never creates, starts or names a device decoder. */
final class Av1Advertised {
    private static final String MIME="video/av01";
    static final String UNKNOWN="AV1_CAPABILITY_UNWITNESSED";

    static String grade(boolean complete,boolean hardware,boolean software,boolean unusual) {
        if(!complete)return UNKNOWN;
        if(hardware&&software)return "AV1_HW_AND_SW_ADVERTISED";
        if(hardware)return "AV1_HW_ADVERTISED";
        if(software)return "AV1_SW_ADVERTISED";
        return unusual?"AV1_UNCLASSIFIED_ADVERTISED":"AV1_NOT_ADVERTISED";
    }

    static String read() {
        boolean hw=false,sw=false,other=false;
        try{
            var want=MediaFormat.createVideoFormat(MIME,320,180);
            want.setInteger(MediaFormat.KEY_FRAME_RATE,8);
            want.setInteger(MediaFormat.KEY_PROFILE,MediaCodecInfo.CodecProfileLevel.AV1ProfileMain8);
            var records=new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos();
            if(records==null||records.length==0||records.length>512)return UNKNOWN;
            for(var entry:records){
                if(entry==null)return UNKNOWN;
                if(entry.isEncoder()||entry.isAlias())continue;
                for(var kind:entry.getSupportedTypes()){
                    if(kind==null||!MIME.equals(kind.toLowerCase(Locale.ROOT)))continue;
                    var caps=entry.getCapabilitiesForType(kind);
                    if(caps==null)return UNKNOWN;
                    if(!caps.isFormatSupported(want))continue;
                    boolean h=entry.isHardwareAccelerated(),s=entry.isSoftwareOnly();
                    if(h==s)other=true;
                    else if(h)hw=true;
                    else sw=true;
                    // Type names, implementation names and raw capabilities are never emitted.
                }
            }
            return grade(true,hw,sw,other);
        }catch(RuntimeException|LinkageError ignored){
            return UNKNOWN;
        }
    }
}
