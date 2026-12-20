import java.util.Arrays;
/** The fixed clip's short primary and long secondary silhouettes, not OCR. */
final class DualGlyphSeparation {
    private static int width(DualPicture.Pixel img,int sw,int sh,int lo,int hi){
        int[] column=new int[640];
        for(int y=lo;y<hi;y++)for(int x=84;x<557;x++)
            if(DualPicture.bright(img.get(x*sw/640,y*sh/360)))column[x]++;
        int first=557,last=0;
        for(int x=84;x<557;x++)if(column[x]>=2){first=Math.min(first,x);last=Math.max(last,x);}
        return first<=last?last-first+1:0;
    }
    static DualPicture.Result attest(DualPicture.Pixel img,int sw,int sh){
        final var expected=DualPicture.attest(img,sw,sh);
        if(expected==DualPicture.Result.UNVERIFIED||expected==DualPicture.Result.BLANK)return expected;
        int above=width(img,sw,sh,12,113),below=width(img,sw,sh,249,352);
        boolean primary=below>=42&&below<=180,secondary=above>=190&&above<=400;
        boolean ok=switch(expected){
            case LOWER_ONLY -> primary&&above==0;
            case UPPER_ONLY -> secondary&&below==0;
            case BOTH -> primary&&secondary&&above*10>=below*17;
            default -> false;
        };
        return ok?expected:DualPicture.Result.UNVERIFIED;
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=2)throw new IllegalArgumentException();
        int w=Integer.parseInt(args[0]),h=Integer.parseInt(args[1]);
        if(w<1||h<1||w>1024||h>1024)throw new IllegalArgumentException();
        int bytes=3*w*h;
        byte[] frame=System.in.readNBytes(bytes+1);
        if(frame.length!=bytes)throw new IllegalArgumentException();
        var image=(DualPicture.Pixel)(x,y)->{
            int i=3*(y*w+x);
            return (frame[i]&255)<<16|(frame[i+1]&255)<<8|(frame[i+2]&255);
        };
        System.out.println(attest(image,w,h));
        Arrays.fill(frame,(byte)0);
    }
}
