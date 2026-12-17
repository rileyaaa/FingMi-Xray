package org.fingmi593.wholeproof;

/** Pixel-only verdict for a single fixed local fixture. No bitmap is retained here. */
final class CuePixels {
    enum Result {EMPTY, OVERLAY, UNVERIFIED}
    interface Pixel {int at(int x, int y);}
    private static int r(int rgb){return rgb>>16&255;}
    private static int g(int rgb){return rgb>>8&255;}
    private static int b(int rgb){return rgb&255;}
    private static boolean background(int c){return r(c)<=70&&g(c)>=23&&g(c)<=90&&b(c)>=60&&b(c)-g(c)>=20;}
    private static boolean green(int c){return g(c)>=105&&g(c)-r(c)>=45&&g(c)-b(c)>=35;}
    private static boolean red(int c){return r(c)>=140&&r(c)-g(c)>=50&&r(c)-b(c)>=70;}
    private static boolean white(int c){return Math.min(r(c),Math.min(g(c),b(c)))>=175&&
            Math.max(r(c),Math.max(g(c),b(c)))-Math.min(r(c),Math.min(g(c),b(c)))<=45;}

    static Result judge(Pixel p,int w,int h) {
        if(w<320||h<180||w>4096||h>4096||Math.abs(w*9-h*16)>16)return Result.UNVERIFIED;
        // Two differently coloured marker interiors and background control tiles
        // are required before interpreting any raster as this fixture, not UI.
        for(int y:new int[]{28,32,36})for(int x:new int[]{38,50,68,248,262,278}){
            int c=p.at(x*w/320,y*h/180);
            if(x<100?!green(c):!red(c))return Result.UNVERIFIED;
        }
        for(int y:new int[]{8,62,100,135,164})for(int x:new int[]{15,80,240,305})
            if(!background(p.at(x*w/320,y*h/180)))return Result.UNVERIFIED;

        // Keep the whole search inside the expected lower caption area and
        // sample at 640x360 to retain glyph structure on small TV viewports.
        int left=640,right=0,top=360,bottom=0,n=0,plain=0;
        int[] columns=new int[640];
        for(int y=212;y<355;y++)for(int x=85;x<555;x++){
            int c=p.at(x*w/640,y*h/360);
            if(background(c))plain++;
            if(white(c)){
                n++;columns[x]++;left=Math.min(left,x);right=Math.max(right,x);
                top=Math.min(top,y);bottom=Math.max(bottom,y);
            }
        }
        if(n<=2)return plain>=65865?Result.EMPTY:Result.UNVERIFIED; // >=98% fixture background
        if(plain<47047)return Result.UNVERIFIED; // >=70% unobscured fixture
        int width=right-left+1,height=bottom-top+1,area=width*height;
        if(width<38||width>240||height<10||height>45||n*100<area*10||n*100>area*72||
                Math.abs(left+right-639)>52||top<232||bottom>=354)return Result.UNVERIFIED;
        int runs=0;boolean active=false;
        for(int x=left;x<=right;x++){
            boolean present=columns[x]>=2;
            if(present&&!active)runs++;
            active=present;
        }
        // Reject a solid icon/bar and amorphous full-screen or control overlays.
        return runs>=4&&runs<=12?Result.OVERLAY:Result.UNVERIFIED;
    }
}
