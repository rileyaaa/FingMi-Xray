package org.fingmi.tv598fontcontrol;
import android.app.Activity;
import android.os.Bundle;
import android.view.Surface;
import android.graphics.SurfaceTexture;
import android.view.TextureView;
import android.view.WindowManager;
import androidx.media3.mpvplayer.MpvSubtitleOptions;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.io.FileOutputStream;

/** Disposable no-network, authored-media control. Never a product entry point. */
public final class MpvFontControl extends Activity implements TextureView.SurfaceTextureListener {
    private boolean started;
    private Surface output;
    private static native String probe(Surface surface,String file,byte[][] options);
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().getDecorView().setSystemUiVisibility(5894);
        TextureView view=new TextureView(this);setContentView(view);view.setSurfaceTextureListener(this);
    }
    private void write(String name,String value)throws Exception {
        try(FileOutputStream out=openFileOutput(name,MODE_PRIVATE)){out.write(value.getBytes(StandardCharsets.UTF_8));out.getFD().sync();}
    }
    private void phase(String value)throws Exception {write("phase",value);}
    public void onSurfaceTextureSizeChanged(SurfaceTexture texture,int width,int height) {}
    public boolean onSurfaceTextureDestroyed(SurfaceTexture texture) {return false;}
    public void onSurfaceTextureUpdated(SurfaceTexture texture) {}
    public void onSurfaceTextureAvailable(SurfaceTexture texture,int width,int height) {
        if(started)return;started=true;output=new Surface(texture);
        new Thread(()->{
            try {
                phase("THREAD");
                System.loadLibrary("c++_shared");phase("CPP");
                System.loadLibrary("ffmpeg");phase("FFMPEG");
                System.loadLibrary("ass");phase("ASS");
                System.loadLibrary("placebo");phase("PLACEBO");
                System.loadLibrary("mpv");phase("MPV");
                System.loadLibrary("fontcontrol");phase("JNI");
                File media=new File(getFilesDir(),"synthetic.mkv");
                try(var in=getAssets().open("synthetic.mkv");var out=new FileOutputStream(media)){byte[] bytes=new byte[8192];int n;while((n=in.read(bytes))!=-1)out.write(bytes,0,n);}
                phase("MEDIA");
                var options=new MpvSubtitleOptions.Builder().build();phase("FONT_OPTIONS");
                String header="SYSTEM_FONT_PRESENT="+(options.fontFile()!=null?1:0)+"\n";
                if(options.fontFile()!=null)header+="SYSTEM_FONT_READABLE="+(options.fontFile().file.canRead()?1:0)+"\n";
                String report=probe(output,media.getAbsolutePath(),options.options());
                write("receipt",header+report);
            } catch(Throwable e) {
                try {write("receipt","JAVA_FAILURE="+e.getClass().getName()+"\n");}catch(Exception ignored){}
            }
        },"font-control").start();
    }
}
