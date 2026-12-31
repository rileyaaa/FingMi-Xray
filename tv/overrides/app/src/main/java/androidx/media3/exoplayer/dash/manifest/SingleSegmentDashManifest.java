package androidx.media3.exoplayer.dash.manifest;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.List;
import java.util.Objects;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.Map;
import androidx.media3.common.MimeTypes;

/** Generate an MPD from already-authorized direct/indexed tracks. No URL discovery or credential handling. */
public final class SingleSegmentDashManifest {
    public record Representation(Format format, String url, long initializationStart, long initializationEnd,
                                 long indexStart, long indexEnd, boolean alternate) {
        public Representation {
            Objects.requireNonNull(format); Objects.requireNonNull(url);
            if (url.isEmpty() || initializationStart < 0 || initializationEnd < initializationStart ||
                    indexStart < 0 || indexEnd < indexStart)
                throw new IllegalArgumentException("Invalid single-segment representation");
        }
    }
    private SingleSegmentDashManifest() {}
    private static String xml(String value) {
        StringBuilder out=new StringBuilder();
        for(int i=0;i<value.length();i++) {
            char c=value.charAt(i);
            if(c<32 && c!='\n' && c!='\r' && c!='\t') throw new IllegalArgumentException("Invalid XML character");
            switch(c) {
                case '&' -> out.append("&amp;"); case '<' -> out.append("&lt;"); case '>' -> out.append("&gt;");
                case '"' -> out.append("&quot;"); case '\'' -> out.append("&apos;"); default -> out.append(c);
            }
        }
        return out.toString();
    }
    public static Uri writeDataUri(long durationSeconds, List<Representation> video, List<Representation> audio) throws IOException {
        try {
            String document = write(durationSeconds,video,audio);
            return Uri.parse("data:application/dash+xml;base64,"+Base64.getEncoder().encodeToString(document.getBytes(StandardCharsets.UTF_8)));
        } catch(IllegalArgumentException invalid) { throw new IOException("Invalid direct DASH tracks",invalid); }
    }
    public static String write(long durationSeconds, List<Representation> video, List<Representation> audio) {
        if(durationSeconds!=C.TIME_UNSET && durationSeconds<=0 || video.size()+audio.size()==0 || video.size()+audio.size()>1024)
            throw new IllegalArgumentException("Invalid DASH duration or track count");
        StringBuilder out=new StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\"?><MPD xmlns=\"urn:mpeg:dash:schema:mpd:2011\" type=\"static\" profiles=\"urn:mpeg:dash:profile:full:2011\" minBufferTime=\"PT1.5S\"");
        if(durationSeconds!=C.TIME_UNSET) out.append(" mediaPresentationDuration=\"PT").append(durationSeconds).append("S\"");
        out.append("><Period start=\"PT0S\">");
        int ordinal=0;
        for(List<Representation> group:groups(video).values()) append(out,group,false,ordinal++);
        for(List<Representation> group:groups(audio).values()) append(out,group,true,ordinal++);
        return out.append("</Period></MPD>").toString();
    }
    private static void attr(StringBuilder out,String key,String value) {
        if(value!=null && !value.isEmpty()) out.append(' ').append(key).append("=\"").append(xml(value)).append('"');
    }
    private record GroupKey(String container,String codec,String language,String label,int role,boolean alternate) {}
    private static Map<GroupKey,List<Representation>> groups(List<Representation> input) {
        Map<GroupKey,List<Representation>> groups=new LinkedHashMap<>();
        for(Representation row:input) {
            Format f=row.format();
            GroupKey key=new GroupKey(f.containerMimeType,MimeTypes.getMediaMimeType(f.codecs),f.language,f.label,f.roleFlags,row.alternate());
            groups.computeIfAbsent(key,ignored->new ArrayList<>()).add(row);
        }
        return groups;
    }
    private static void append(StringBuilder out,List<Representation> rows,boolean audio,int ordinal) {
        Representation row=rows.get(0);
        Format f=row.format();
        out.append("<AdaptationSet id=\"").append(ordinal).append("\" contentType=\"").append(audio?"audio":"video").append('"');
        attr(out,"lang",f.language);
        out.append('>');
        String role=row.alternate() || (f.roleFlags&C.ROLE_FLAG_ALTERNATE)!=0 ? "alternate" :
                (f.roleFlags&C.ROLE_FLAG_DUB)!=0 ? "dub" : (f.roleFlags&C.ROLE_FLAG_DESCRIBES_VIDEO)!=0 ? "description" : "main";
        out.append("<Role schemeIdUri=\"urn:mpeg:dash:role:2011\" value=\"").append(role).append("\"/>");
        if(f.label!=null && !f.label.isEmpty()) out.append("<Label>").append(xml(f.label)).append("</Label>");
        int representation=0;
        for(Representation candidate:rows) appendRepresentation(out,candidate,audio,ordinal+"-"+representation++);
        out.append("</AdaptationSet>");
    }
    private static void appendRepresentation(StringBuilder out,Representation row,boolean audio,String ordinal) {
        Format f=row.format();
        out.append("<Representation");
        attr(out,"id",f.id==null?"track-"+ordinal:f.id);
        attr(out,"mimeType",f.containerMimeType);
        attr(out,"codecs",f.codecs);
        attr(out,"bandwidth",Integer.toString(Math.max(1,f.bitrate)));
        if(f.width>0) attr(out,"width",Integer.toString(f.width));
        if(f.height>0) attr(out,"height",Integer.toString(f.height));
        if(Float.isFinite(f.frameRate) && f.frameRate>0) attr(out,"frameRate",Float.toString(f.frameRate));
        if(f.sampleRate>0) attr(out,"audioSamplingRate",Integer.toString(f.sampleRate));
        out.append('>');
        if(audio && f.channelCount>0) out.append("<AudioChannelConfiguration schemeIdUri=\"urn:mpeg:dash:23003:3:audio_channel_configuration:2011\" value=\"").append(f.channelCount).append("\"/>");
        out.append("<BaseURL>").append(xml(row.url())).append("</BaseURL><SegmentBase indexRange=\"")
                .append(row.indexStart()).append('-').append(row.indexEnd()).append("\"><Initialization range=\"")
                .append(row.initializationStart()).append('-').append(row.initializationEnd()).append("\"/></SegmentBase></Representation>");
    }
}
