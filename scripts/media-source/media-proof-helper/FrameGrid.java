package org.fingmi593.wholeproof;
import java.util.function.IntBinaryOperator;

/** Finite phase for one fixed grayscale control film, never arbitrary pixels. */
public final class FrameGrid {
    static final String FIRST="GRID_PHASE_EARLY", SECOND="GRID_PHASE_LATE", NONE="GRID_NOT_WITNESSED";
    static final String A="1010011011010011", B="1100100100101011";
    static int shade(int argb) {
        if ((argb>>>24)!=255) return -1;
        int r=(argb>>>16)&255,g=(argb>>>8)&255,b=argb&255;
        int low=Math.min(r,Math.min(g,b)),high=Math.max(r,Math.max(g,b));
        if(high-low>24)return -1;
        return low>=177?1: high<=72?0:-1;
    }
    static String phase(IntBinaryOperator pixels,int width,int height) {
        if (pixels==null||width!=160||height!=90)return NONE;
        StringBuilder bits=new StringBuilder(16);
        for(int j=0;j<4;j++)for(int i=0;i<4;i++){
            int zero=0,one=0;
            for(int dy:new int[]{-3,0,3})for(int dx:new int[]{-4,0,4}){
                int px=(2*i+1)*width/8+dx,py=(2*j+1)*height/8+dy;
                int bit=shade(pixels.applyAsInt(px,py));
                if(bit==0)zero++;
                else if(bit==1)one++;
            }
            if(zero>=8)bits.append('0');
            else if(one>=8)bits.append('1');
            else return NONE;
        }
        String mask=bits.toString();
        return mask.equals(A)?FIRST:mask.equals(B)?SECOND:NONE;
    }
}
