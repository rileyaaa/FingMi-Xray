package org.fingmi593.wholeproof;

import java.util.function.IntBinaryOperator;

/** Independent cue-colour evidence for two authored overlays on grayscale video. */
final class CommentTint {
    static final int W=208,H=52;
    enum Kind { EMPTY, OLD, NEW, MIXED_OR_OVERSIZED, UNWITNESSED }
    private static final class Region {
        int count,minX=W,maxX=-1,minY=H,maxY=-1;
        void add(int x,int y){
            count++;
            minX=Math.min(minX,x);maxX=Math.max(maxX,x);
            minY=Math.min(minY,y);maxY=Math.max(maxY,y);
        }
        boolean characterBand(){
            return count>=24&&count<=W*H/10&&maxX-minX>=22&&maxY-minY>=4&&maxY-minY<=26;
        }
    }
    static Kind read(IntBinaryOperator rgba,int w,int h){
        if(rgba==null||w!=W||h!=H)return Kind.UNWITNESSED;
        Region red=new Region(),green=new Region();
        for(int y=2;y<H-2;y++)for(int x=4;x<W-4;x++){
            int p=rgba.applyAsInt(x,y);
            if((p>>>24)!=255)return Kind.UNWITNESSED;
            int r=(p>>16)&255,g=(p>>8)&255,b=p&255;
            if(r>=140&&r-g>=75&&r-b>=75)red.add(x,y);
            if(g>=140&&g-r>=75&&g-b>=75)green.add(x,y);
        }
        if(red.count<=3&&green.count<=3)return Kind.EMPTY;
        if(red.characterBand()&&green.count<=3)return Kind.OLD;
        if(green.characterBand()&&red.count<=3)return Kind.NEW;
        return Kind.MIXED_OR_OVERSIZED;
    }
}
