import java.io.BufferedInputStream;
import java.io.IOException;

/** Finite visual classifier for the authored two-zone TV test clip only. */
final class DualPicture {
    enum Result {BLANK, LOWER_ONLY, UPPER_ONLY, BOTH, UNVERIFIED}
    interface Pixel { int get(int x, int y); }
    private enum Band { EMPTY, TEXT, UNKNOWN }
    static int r(int c){return (c >> 16) & 255;}
    static int g(int c){return (c >> 8) & 255;}
    static int b(int c){return c & 255;}
    static boolean dark(int c){return r(c)<=60&&g(c)>=25&&g(c)<=92&&b(c)>=65&&b(c)-g(c)>=25;}
    static boolean green(int c){return g(c)>=106&&g(c)-r(c)>=53&&g(c)-b(c)>=49;}
    static boolean red(int c){return r(c)>=150&&r(c)-g(c)>=64&&r(c)-b(c)>=64;}
    static boolean bright(int c){return Math.min(r(c),Math.min(g(c),b(c)))>=175
        && Math.max(r(c),Math.max(g(c),b(c)))-Math.min(r(c),Math.min(g(c),b(c)))<=30;}
    static Result attest(Pixel raw,int width,int height) {
        if(width<320||height<180||width>4096||height>4096||Math.abs(width*9-height*16)>12)return Result.UNVERIFIED;
        Pixel p=(x,y)->raw.get(x*width/640,y*height/360);
        for(int y:new int[]{137,152,169})for(int x:new int[]{55,76,97,541,562,583}){
            int c=p.get(x,y);
            if(x<320&&!green(c)||x>=320&&!red(c))return Result.UNVERIFIED;
        }
        for(int y:new int[]{7,65,112,202,256,297,351})for(int x:new int[]{17,58,582,621})
            if(!dark(p.get(x,y)))return Result.UNVERIFIED;
        for(int y=120;y<243;y+=3)for(int x=170;x<470;x+=3)
            if(!dark(p.get(x,y)))return Result.UNVERIFIED;
        Band hi=band(p,12,113),lo=band(p,249,352);
        if(hi==Band.UNKNOWN||lo==Band.UNKNOWN)return Result.UNVERIFIED;
        return lo==Band.EMPTY?(hi==Band.EMPTY?Result.BLANK:Result.UPPER_ONLY):
            (hi==Band.EMPTY?Result.LOWER_ONLY:Result.BOTH);
    }
    private static Band band(Pixel p,int start,int end){
        int[] col=new int[640], row=new int[360];
        int lo=640,hi=0,top=end,bottom=start,white=0,background=0;
        final int x0=84,x1=557;
        for(int y=start;y<end;y++)for(int x=x0;x<x1;x++){
            int c=p.get(x,y);
            if(dark(c))background++;
            if(!bright(c))continue;
            lo=Math.min(lo,x);hi=Math.max(hi,x);top=Math.min(top,y);bottom=Math.max(bottom,y);
            col[x]++;row[y]++;white++;
        }
        int total=(x1-x0)*(end-start);
        if(white<=2)return background*100>=total*98?Band.EMPTY:Band.UNKNOWN;
        int w=hi-lo+1,h=bottom-top+1,area=w*h;
        if(background*100<total*78||w<42||w>400||h<9||h>46
                ||Math.abs(hi+lo-640)>42||top<=start+2||bottom>=end-3
                ||white*100<area*9||white*100>area*70)return Band.UNKNOWN;
        int runs=0;boolean active=false;
        for(int x=lo;x<=hi;x++){
            boolean now=col[x]>=2;
            if(now&&!active)runs++;
            active=now;
        }
        int occupied=0;for(int y=top;y<=bottom;y++)if(row[y]>=2)occupied++;
        return runs>=5&&runs<=35&&occupied*100>=h*72?Band.TEXT:Band.UNKNOWN;
    }
    // Standalone host gate. No raw image output, and no Android operations.
    public static void main(String[] args) throws IOException {
        if(args.length!=2)throw new IllegalArgumentException();
        int w=Integer.parseInt(args[0]),h=Integer.parseInt(args[1]);
        if(w<1||h<1||w>1024||h>1024)throw new IllegalArgumentException();
        int size=3*w*h;
        try(var in=new BufferedInputStream(System.in)){
            byte[] a=in.readNBytes(size+1);
            if(a.length!=size)throw new IllegalArgumentException("finite RGB frame");
            System.out.println(attest((x,y)->{
                int i=3*(y*w+x);return (a[i]&255)<<16|(a[i+1]&255)<<8|(a[i+2]&255);
            },w,h));
        }
    }
}
