package org.fingmi593.wholeproof;
import android.app.UiAutomation;
import android.graphics.Bitmap;
import android.os.SystemClock;

/** Single observation from the already authorized synthetic fullscreen window. */
final class LineRead {
    static String observe(UiAutomation ui) {
        var stable=ScaleReader.hidden(ui);
        if(stable==null)return null;
        SystemClock.sleep(65);
        if(!stable.equals(ScaleReader.hidden(ui)))return null;
        long begun=SystemClock.elapsedRealtime();
        Bitmap screenshot=ui.takeScreenshot();
        if(screenshot==null)return null;
        try{
            if(!stable.equals(ScaleReader.hidden(ui))||screenshot.getWidth()>4096||screenshot.getHeight()>4096)
                return null;
            Bitmap bitmap=screenshot.getConfig()==Bitmap.Config.HARDWARE ?
                          screenshot.copy(Bitmap.Config.ARGB_8888,false) : screenshot;
            if(bitmap==null)return null;
            try {
                var crop=stable.scope().crop();
                var got=LinePixels.classify(bitmap::getPixel,crop.left,crop.top,crop.right,crop.bottom,
                                            bitmap.getWidth(),bitmap.getHeight());
                if(got==null||!stable.equals(ScaleReader.hidden(ui)))return null;
                long ended=SystemClock.elapsedRealtime();
                return begun<ended&&ended-begun<=900 ?
                       "V04_LINE_PICTURE_PRIVATE;"+got.line()+";"+got.phase()+";"+begun+";"+ended : null;
            } finally { if(bitmap!=screenshot)bitmap.recycle(); }
        } finally { screenshot.recycle(); }
    }
}
