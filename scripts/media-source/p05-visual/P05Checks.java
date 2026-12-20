package org.fingmi593.wholeproof;

import java.io.DataInputStream;
import java.io.BufferedInputStream;
import java.util.List;

final class P05Checks {
    private static void need(boolean ok,String context){
        if(!ok)throw new AssertionError(context);
    }
    private static String decoded(byte[] bytes,int w,int h,int left,int top,int width,int height){
        return P05Optical.phase((x,y)->{
            if(x<left||x>=left+width||y<top||y>=top+height)return 0xff121212;
            int sx=(x-left)*320/width,sy=(y-top)*180/height,at=(sy*320+sx)*3;
            return 0xff000000|(bytes[at]&255)<<16|(bytes[at+1]&255)<<8|bytes[at+2]&255;
        },w,h,left,top,left+width,top+height);
    }
    private static void ffmpeg() throws Exception {
        var in=new DataInputStream(new BufferedInputStream(System.in));
        byte[] picture=new byte[320*180*3];
        int seen=0;
        for(int i=0;i<288;i++){
            in.readFully(picture);
            String want=i<144?FrameGrid.FIRST:FrameGrid.SECOND;
            need(want.equals(decoded(picture,320,180,0,0,320,180)),"exact decoded frame "+i);
            need(want.equals(decoded(picture,960,540,80,45,640,360)),"owned crop frame "+i);
            seen+=2;
        }
        need(in.read()==-1,"raw frame overflow");
        System.out.println("P05_REAL_PINNED_H264_GRID "+seen+"/576 actual FFmpeg-decoded pixels, including scaled owned crop; Android NOT_RUN");
    }

    private static final class Rig implements P05Pair.View {
        long now=5000;
        int index, owners;
        int moveAt=-1;
        int bad;
        final List<String> span;
        Rig(String... span){this.span=List.of(span);}
        @Override public Object owner(){return moveAt>=0&&++owners>=moveAt?"sameWindow_otherRoot":"sameWindow_sameRoot";}
        @Override public P05Pair.Frame capture(Object owner){
            long t=now;
            now+=24;
            if(bad==1)return new P05Pair.Frame(FrameGrid.FIRST,t-1,now);
            if(bad==2){now+=1201;return new P05Pair.Frame(FrameGrid.FIRST,t,now);}
            if(bad==3){now+=25001;return new P05Pair.Frame(FrameGrid.SECOND,t,now);}
            String phase=index<span.size()?span.get(index++):FrameGrid.NONE;
            return new P05Pair.Frame(phase,t,now);
        }
        @Override public void pause(long ms){now+=bad==4?-5:ms;}
        String go()throws Exception{return P05Pair.run(this,()->now);}
    }
    private static void model()throws Exception {
        String e=FrameGrid.FIRST,l=FrameGrid.SECOND,n=FrameGrid.NONE;
        need(new Rig(n,e,n,l,l,l,l,l,l).go().startsWith(P05Pair.PREFIX),"ordinary stable late phase and same root");
        String held=new Rig(e,l,l,l,l,l,l).go();
        need(held.startsWith(P05Pair.PREFIX),"one retained root and sustained second scene");
        String[] seen=held.substring(P05Pair.PREFIX.length()).split(",");
        need(Long.parseLong(seen[2]) - (5000+649+24) >= P05Pair.LATE_DWELL,"late sample cannot be transition frame");
        need(new Rig(e,l).go().equals(P05Pair.LATE_STABILITY),"one provisional late frame fails");
        need(new Rig(e,l,l,l,l,l,n,l,l,l,l,l).go().equals(P05Pair.LATE_STABILITY),"time cannot accumulate through a gap");
        need(new Rig(e,l,l,l,e,l,l,l,l,l,l).go().equals(P05Pair.LATE_STABILITY),"pixel rewind is not forward playback");
        need(new Rig(e,e,e).go().equals(P05Pair.LATE),"identical emitted phase");
        need(new Rig(l,e).go().equals(P05Pair.BEFORE_FIRST),"refused wrong order");
        need(new Rig(P05Pair.RAW_DARK,P05Pair.RAW_DARK).go().equals(P05Pair.DARK),"fixed dark sample repeat");
        need(new Rig(P05Pair.RAW_OTHER,P05Pair.RAW_OTHER).go().equals(P05Pair.OTHER),"unmatched visible samples");
        need(new Rig(P05Pair.RAW_DARK,P05Pair.RAW_OTHER).go().equals(P05Pair.MIXED),"mixed sampled pixels");
        need(new Rig(P05Pair.RAW_DARK,e,l,l,l,l,l,l).go().startsWith(P05Pair.PREFIX),"first/late gate remains exact");
        need(new Rig(n,n).go().equals(P05Pair.EARLY),"dark frames do not pass");
        need(new Rig(P05Pair.CAPTURE).go().equals(P05Pair.EARLY),"blank followed by missing fixture");
        var r=new Rig(e,l);r.moveAt=4;need(r.go().equals(P05Pair.OWNER),"same-window other root");
        var earlyMotion=new Rig(e,l);earlyMotion.moveAt=3;need(earlyMotion.go().equals(P05Pair.OWNER),"during capture root");
        var lateMotion=new Rig(e,l,l,l,l,l,l);lateMotion.moveAt=11;need(lateMotion.go().equals(P05Pair.OWNER),"root change while B is settling");
        var bad=new Rig(e,l);bad.bad=1;need(bad.go().equals(P05Pair.CLOCK),"stale capture");
        var slow=new Rig(e,l);slow.bad=2;need(slow.go().equals(P05Pair.CLOCK),"slow capture");
        var late=new Rig(e,l);late.bad=3;need(!late.go().startsWith(P05Pair.PREFIX),"finished beyond cut");
        var regression=new Rig(e,l);regression.bad=4;need(regression.go().equals(P05Pair.CLOCK),"clock regression");
        need(FrameGrid.NONE.equals(P05Optical.phase((x,y)->0xff101010,960,540,0,0,640,360)),"black");
        need(FrameGrid.NONE.equals(P05Optical.phase((x,y)->0xffeeeeee,960,540,0,0,640,360)),"white");
        need(FrameGrid.NONE.equals(P05Optical.phase((x,y)->0xffeeeeee,960,540,-1,0,640,360)),"wrong box");
        need(FrameGrid.NONE.equals(P05Optical.phase((x,y)->0xffeeeeee,960,540,0,0,90,50)),"short");
        need(P05Pair.RAW_DARK.equals(P05Optical.sampleClass((x,y)->0xff101010,960,540,0,0,640,360)),"dark grid");
        need(P05Pair.RAW_OTHER.equals(P05Optical.sampleClass((x,y)->0xffeeeeee,960,540,0,0,640,360)),"light/mismatch");
        need(P05Pair.RAW_OTHER.equals(P05Optical.sampleClass((x,y)->0xff353531,960,540,0,0,640,360)),"not dark");
        need(P05Pair.RAW_OTHER.equals(P05Optical.sampleClass((x,y)->0x00111111,960,540,0,0,640,360)),"not opaque");
        need(P05Pair.CAPTURE.equals(P05Optical.sampleClass((x,y)->0xff101010,960,540,-1,0,640,360)),"invalid crop");
        System.out.println("P05_JAVA_PAIR_AND_CROP 30/30 same-root order and finite sampled-pixel distinctions; no false qualification");
    }
    public static void main(String[] args)throws Exception {
        if(args.length==1&&args[0].equals("h264"))ffmpeg();
        else if(args.length==1&&args[0].equals("model"))model();
        else throw new AssertionError("P05 fixed modes");
    }
}
