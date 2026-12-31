package org.fingmi.tv598registercontrol;
import android.app.Activity;
import android.os.Bundle;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
/** Disposable permissionless diagnostic. Never linked into TV or an Xray Core. */
public final class RegisterControl extends Activity {
    private static native long probe(int mode);
    private void mark(String text) throws Exception {
        try(FileOutputStream out=openFileOutput("phases",MODE_APPEND)) {
            out.write((text+"\n").getBytes(StandardCharsets.US_ASCII));out.getFD().sync();
        }
    }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        new Thread(()->{
            try {
                int mode=getIntent().getIntExtra("mode",-1);
                if(mode<0||mode>6)throw new IllegalArgumentException();
                deleteFile("phases");mark("LOAD_ENTER");System.loadLibrary("registercontrol");mark("LOAD_RETURN");
                long capability=probe(mode>=4?4:1);mark("HWCAP_"+Long.toUnsignedString(capability));
                if((mode==2||mode==3||mode==5||mode==6)&&(capability==-1||(capability&(1L<<11))==0)){mark("NOT_ADVERTISED");return;}
                mark("PROBE_ENTER_"+mode);long value=probe(mode);mark("PROBE_RETURN_"+Long.toUnsignedString(value));mark("PASS");
            }catch(Throwable e){try{mark("JAVA_FAILURE");}catch(Exception ignored){}}
        },"owned-register-probe").start();
    }
}
