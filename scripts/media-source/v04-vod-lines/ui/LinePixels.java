package org.fingmi593.wholeproof;

/** Fixed synthetic VOD frames, not a generic detector or product library. */
final class LinePixels {
    private static final int[] Y={34,67,102,138,175,209};
    private static final int W=320,H=180,COLS=6,ROWS=4;
    record Match(int line,int phase) {}
    interface Pixels { int get(int x,int y); }
    static int tile(int x,int y,int line,int phase) {
        return Y[(x*3+y*5+x*y*2+line*(x+1)+phase*(y+2))%Y.length];
    }
    static int full(int y) { return ((y-16)*255+109)/219; }
    private static int gray(int rgb) {return (((rgb>>16)&255)+((rgb>>8)&255)+(rgb&255)+1)/3;}
    static Match classify(Pixels pixels,int l,int t,int r,int b,int width,int height) {
        int w=r-l,h=b-t;
        if(l<0||t<0||r>width||b>height||w<640||h<324||w>4096||h>4096)return null;
        double fit=Math.min((double)w/W,(double)h/H);
        double dx=l+(w-W*fit)/2,dy=t+(h-H*fit)/2;
        int[] got=new int[COLS*ROWS];
        for(int j=0;j<ROWS;j++)for(int i=0;i<COLS;i++){
            int px=(int)(dx+(i+.5)*W*fit/COLS),py=(int)(dy+(j+.5)*H*fit/ROWS);
            int lo=255,hi=0,sum=0;
            for(int yy=-2;yy<=2;yy++)for(int xx=-2;xx<=2;xx++){
                int g=gray(pixels.get(px+xx,py+yy));
                lo=Math.min(lo,g);hi=Math.max(hi,g);sum+=g;
            }
            if(hi-lo>13)return null;
            got[j*COLS+i]=(sum+12)/25;
        }
        Match matched=null;
        for(int line=0;line<3;line++)for(int phase=0;phase<2;phase++){
            int errors=0;
            for(int j=0;j<ROWS;j++)for(int i=0;i<COLS;i++){
                if(Math.abs(got[j*COLS+i]-full(tile(i,j,line,phase)))>11)errors++;
            }
            if(errors==0){
                if(matched!=null)return null;
                matched=new Match(line,phase);
            }
        }
        return matched;
    }
}
