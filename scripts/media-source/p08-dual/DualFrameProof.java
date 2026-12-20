import java.util.function.LongSupplier;
import java.util.Objects;

/** Fixed synthetic clip, finite result; a pair shares one visibly owned root and frame crop. */
final class DualFrameProof {
    static final long MAX_PAIR=4600,MIN_GAP=3070,MAX_GAP=3450,MAX_ONE=900;
    static final int MIN_CROP_W=640,MIN_CROP_H=360,MAX_VIEW=4096;
    enum Error { OWNERSHIP, CLOCK, CAPTURE, GLYPH }
    record Still(DualPicture.Result kind,long lo,long hi) {}
    record Anchor(Object privateRoot,int x,int y,int right,int bottom) {
        boolean sound(){
            return privateRoot!=null&&x>=0&&y>=0&&right<=MAX_VIEW&&bottom<=MAX_VIEW&&
              right-x>=MIN_CROP_W&&bottom-y>=MIN_CROP_H;
        }
    }
    record Result(Still first,Still second,Error error) {
        String wire(){
            if(error!=null||first==null||second==null)return "";
            // Only private child-process pipe: enum and bounded guest clocks, not Android identities or pixels.
            return "DUAL_SYNTHETIC_PAIR;"+first.kind()+";"+first.lo()+","+first.hi()+","+second.lo()+","+second.hi();
        }
    }
    interface Source {
        Anchor census();
        Still read(Anchor exact);
        void pause(long millis) throws InterruptedException;
    }
    static DualPicture.Result crop(DualPicture.Pixel screen,int sw,int sh,Anchor owner){
        if(screen==null||owner==null||!owner.sound()||sw>MAX_VIEW||sh>MAX_VIEW||
           owner.right()>sw||owner.bottom()>sh)return DualPicture.Result.UNVERIFIED;
        int playerW=owner.right()-owner.x(),playerH=owner.bottom()-owner.y();
        int w=Math.min(playerW,playerH*16/9);
        w=w/16*16;int h=w*9/16;
        if(w<MIN_CROP_W||h<MIN_CROP_H)return DualPicture.Result.UNVERIFIED;
        int l=owner.x()+(playerW-w)/2,t=owner.y()+(playerH-h)/2;
        return DualGlyphSeparation.attest((x,y)->screen.get(l+x,t+y),w,h);
    }
    private static Result fail(Error code){return new Result(null,null,code);}
    static Result sample(Source source,LongSupplier clock,DualPicture.Result want)throws InterruptedException {
        if(want!=DualPicture.Result.BOTH&&want!=DualPicture.Result.LOWER_ONLY)return fail(Error.GLYPH);
        final long start=clock.getAsLong();
        if(start<=0||start>Long.MAX_VALUE-MAX_PAIR)return fail(Error.CLOCK);
        final long deadline=start+MAX_PAIR;
        final Anchor owner=source.census();
        if(owner==null||!owner.sound())return fail(Error.OWNERSHIP);
        Still first=null;
        long last=start;
        for(int n=0;n<7;n++){
            final long at=clock.getAsLong();
            if(at<last)return fail(Error.CLOCK);
            if(at>=deadline)break;
            if(!owner.equals(source.census()))return fail(Error.OWNERSHIP);
            var now=source.read(owner);
            if(!owner.equals(source.census()))return fail(Error.OWNERSHIP);
            long checked=clock.getAsLong();
            if(checked<at)return fail(Error.CLOCK);
            if(now==null)return fail(Error.CAPTURE);
            if(checked>=deadline||now.lo()<at||now.hi()<now.lo()||now.hi()>checked||now.hi()-now.lo()>MAX_ONE)return fail(Error.CLOCK);
            if(now.kind()!=want)return fail(Error.GLYPH);
            if(first!=null){
                long gap=now.lo()-first.hi();
                if(gap>=MIN_GAP&&gap<=MAX_GAP)return new Result(first,now,null);
                if(gap<0||gap>MAX_GAP)return fail(Error.CLOCK);
            }else first=now;
            last=checked;
            // Sample on opposite sides of one normal 3-second Media3
            // legacy publication, without extending the existing frame budget.
            // The host must still prove two different advancing publications.
            long next=first.hi()+MIN_GAP;
            long wait=Math.max(1,next-checked);
            if(wait>=deadline-checked)break;
            source.pause(wait);
        }
        return fail(Error.CLOCK);
    }
}
