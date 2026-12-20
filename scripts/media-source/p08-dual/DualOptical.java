import android.app.UiAutomation;
import android.graphics.Bitmap;
import android.os.SystemClock;
import java.util.function.Supplier;

/** A successful read never leaves an image resident or changes any UI. Caller owns the exact fullscreen census. */
final class DualOptical {
    static DualFrameProof.Result sample(UiAutomation ui,Supplier<DualFrameProof.Anchor> owners,DualPicture.Result want)throws InterruptedException {
        return DualFrameProof.sample(new DualFrameProof.Source(){
            @Override public DualFrameProof.Anchor census(){return owners.get();}
            @Override public void pause(long millis)throws InterruptedException{Thread.sleep(millis);}
            @Override public DualFrameProof.Still read(DualFrameProof.Anchor owner){
                var start=SystemClock.elapsedRealtime();
                Bitmap raw=ui.takeScreenshot();
                var stop=SystemClock.elapsedRealtime();
                if(raw==null)return null;
                try{
                    if(!owner.equals(owners.get())||raw.getWidth()>DualFrameProof.MAX_VIEW||raw.getHeight()>DualFrameProof.MAX_VIEW)return null;
                    var pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
                    if(pic==null)return null;
                    try{
                        var got=DualFrameProof.crop(pic::getPixel,pic.getWidth(),pic.getHeight(),owner);
                        return owner.equals(owners.get())?new DualFrameProof.Still(got,start,stop):null;
                    }finally{if(pic!=raw)pic.recycle();}
                }finally{raw.recycle();}
            }
        },SystemClock::elapsedRealtime,want);
    }
}
