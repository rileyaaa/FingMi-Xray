package org.fingmi593.wholeproof;

import java.util.function.IntBinaryOperator;

/** Fixed, authored fixture only; never copies out a frame or any UI text. */
final class BgClock {
    static int decode(IntBinaryOperator rgb) {return decode(rgb,11,264);}
    static int p10(IntBinaryOperator rgb) {return decode(rgb,13,340);}
    private static int decode(IntBinaryOperator rgb,int sync,int maxTick) {
        int mask=0;
        for(int i=0;i<13;i++){
            int a=band(rgb,17+11*i,21),b=band(rgb,17+11*i,58);
            if(a<0||b<0||a==b)return -1;
            mask=(mask<<1)|a;
        }
        int tick=mask&511;
        return (mask>>>9)==sync&&tick<maxTick?tick:-1;
    }
    private static int band(IntBinaryOperator rgb,int x,int y){
        int bit=-1;
        for(int dy=-2;dy<=2;dy+=2)for(int dx=-2;dx<=2;dx+=2){
            int c=rgb.applyAsInt(x+dx,y+dy),r=(c>>>16)&255,g=(c>>>8)&255,b=c&255;
            int sample=(r<68&&g<68&&b<68)?0:(r>177&&g>177&&b>177)?1:-1;
            if(sample<0||(bit>=0&&sample!=bit))return -1;
            bit=sample;
        }
        return bit;
    }
}
