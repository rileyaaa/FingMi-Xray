package org.fingmi.tv598nativeinputcontrol;
import android.app.Activity;
import android.os.Bundle;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
/** Identical launcher for unchanged historical and current packaged DEX/JNI. */
public final class NativeInputControl extends Activity {
    private void phase(String s)throws Exception{try(FileOutputStream o=openFileOutput("phases",MODE_APPEND)){o.write((s+"\n").getBytes(StandardCharsets.US_ASCII));o.getFD().sync();}}
    @Override public void onCreate(Bundle b){super.onCreate(b);new Thread(()->{
        try {
            deleteFile("phases");boolean old=getIntent().getBooleanExtra("legacy",false);
            phase("SEQ_ENTER");Class.forName("go.Seq");phase("SEQ_RETURN");
            Class<?> c=Class.forName(old?"libXray.LibXray":"com.fingmi593.bridge.Bridge");phase("BINDING_RETURN");
            Object value=old?c.getMethod("invoke",String.class).invoke(null,"{\"apiVersion\":2,\"method\":\"xrayVersion\"}"):c.getMethod("version").invoke(null);
            if(!(value instanceof String)||((String)value).isEmpty()||((String)value).length()>4096)throw new IllegalStateException();
            phase("NATIVE_CALL_RETURN");phase("PASS_INIT_ONLY");
        }catch(Throwable t){try{phase(t instanceof ClassNotFoundException?"BINDING_CLASS_MISSING":t instanceof NoSuchMethodException?"BINDING_METHOD_MISSING":"JAVA_FAILURE");}catch(Exception ignored){}}
    },"owned-native-input").start();}
}
