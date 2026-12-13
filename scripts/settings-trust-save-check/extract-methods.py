# SPDX-License-Identifier: GPL-3.0-only
# Project the real editor control flow onto controlled Android/JNI receipt boundaries.
import pathlib,re,sys
repo,target=sys.argv[1:3]
host_import = 'import com.fingmi593.tv.EditorOwnerContract.*;\n' if sys.argv[3:] == ['--host-owner'] else ''
p="app/src/leanback/java/com/fingmi593/tv/TvXraySettings.java"
text=(pathlib.Path(repo)/p).read_text()
def method(n):
    return re.search(rf"(?ms)^    private static (?:void|boolean) {n}\(.*?^    \}}",text)[0]
if "retireOnDetach(editor, scroll);" not in text:
    raise ValueError("editor detached-window hook is missing")
pathlib.Path(target).write_text("""package com.fingmi593.tv;
import com.fingmi593.policy.*;
import java.util.*;
"""+host_import+"""final class EditorProjection {
    private static final SettingsEpoch EPOCH=new SettingsEpoch();
    private static final Dispatch STORE=new Dispatch(), MAIN=new Dispatch();
    final SettingsEpoch.Editor editor;
    final Activity activity=new Activity();
    final View root=new View();
    final AlertDialog dialog=new AlertDialog();
    final EditText link=new EditText(),pin=new EditText(),groups=new EditText(),channels=new EditText();
    final CheckBox builtin=new CheckBox(), udp=new CheckBox(), fragment=new CheckBox();
    final TextView status=new TextView();
    final View[] controls={};
    EditorProjection(TvXrayStore.Value value){
        editor=EPOCH.openEditor();
        retireOnDetach(editor, root);
        link.setText(value.link());pin.setText(value.pin());
        groups.setText(value.groups());channels.setText(value.channels());
        builtin.setChecked(value.builtin());udp.setChecked(value.udp());fragment.setChecked(value.fragment());
    }
    void detach(){dialog.showing=false;root.detach();}
    void close(){detach();EPOCH.close(editor);}
    void draft(boolean save,TvXrayStore store){checkDraft(save,editor,dialog,activity,store,status,controls,link,pin,groups,channels,builtin,udp,fragment);}
    void confirmPinReset(TvXrayStore store){clear(editor,dialog,activity,store,status,controls,false,link,pin,groups,channels,builtin,udp,fragment);}
    void confirmClear(TvXrayStore store){clear(editor,dialog,activity,store,status,controls,true,link,pin,groups,channels,builtin,udp,fragment);}
    static Runnable work(){return STORE.queue.removeFirst();}
    static boolean hasWork(){return !STORE.queue.isEmpty();}
    static void ui(){while(!MAIN.queue.isEmpty()) MAIN.queue.removeFirst().run();}
    static void setEnabled(boolean enabled,AlertDialog d,View[] controls){d.enabled=enabled;}
    static class View {
        interface OnAttachStateChangeListener {
            void onViewAttachedToWindow(View view);
            void onViewDetachedFromWindow(View view);
        }
        OnAttachStateChangeListener listener;
        void addOnAttachStateChangeListener(OnAttachStateChangeListener value) {
            listener=value;
            value.onViewAttachedToWindow(this);
        }
        void detach(){if(listener!=null)listener.onViewDetachedFromWindow(this);}
    }
    static final class Activity {
        boolean finishing,destroyed;
        boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
    }
    static final class AlertDialog {boolean showing=true,enabled=true; boolean isShowing(){return showing;} }
    static class TextView extends View { String text=""; String getText(){return text;} void setText(String text){this.text=text;} }
    static final class EditText extends TextView {}
    static final class CheckBox extends View {boolean value;boolean isChecked(){return value;}void setChecked(boolean b){value=b;}}
    static final class Dispatch {
        final ArrayDeque<Runnable> queue=new ArrayDeque<>();
        void execute(Runnable r){queue.addLast(r);}
        void post(Runnable r){queue.addLast(r);}
    }
    /** A deliberate JNI receipt boundary; existing real-Go evidence is separate. */
    static final class Bridge {
        static Runnable whileChecking;
        static Runnable onTrustReadyProfileCheck;
        static int checks;
        static void checkOptions(String link,String pin,boolean udp,boolean fragment){
            checks++;
            Runnable r=whileChecking; whileChecking=null;
            if(r!=null)r.run(); // controlled system event while the real worker awaits native receipt
            if(link.equals(TrustWitness.BAD_NATIVE)) throw new IllegalArgumentException("controlled native rejection");
            if(!link.equals(TrustWitness.NORMAL)&&!link.equals(TrustWitness.OTHER)&&!link.equals(TrustWitness.OLD)
                &&!link.equals(TrustWitness.OLD_LABEL)) throw new AssertionError("unsupported synthetic witness");
        }
        static boolean needsCertificateTrust(String link,String pin){
            if (onTrustReadyProfileCheck != null && link.equals(TrustWitness.NORMAL)) {
                Runnable r=onTrustReadyProfileCheck; onTrustReadyProfileCheck=null; r.run();
            }
            return (link.equals(TrustWitness.OLD)||link.equals(TrustWitness.OLD_LABEL))&&pin.isEmpty();
        }
    }
"""+method("retireOnDetach")+"\n"+method("editorVisible")+"\n"+method("checkDraft")+"\n"+method("clear")+"\n"+
    method("keepPreviousUntilTrusted")+"\n"+"}\n")
