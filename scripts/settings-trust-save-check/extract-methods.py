# SPDX-License-Identifier: GPL-3.0-only
# Project the real editor control flow onto controlled Android/JNI receipt boundaries.
import json,pathlib,re,sys
repo,target=sys.argv[1:3]
host_import = 'import com.fingmi593.tv.EditorOwnerContract.*;\n' if sys.argv[3:] == ['--host-owner'] else ''
p="app/src/leanback/java/com/fingmi593/tv/TvXraySettings.java"
text=(pathlib.Path(repo)/p).read_text()
def method(n):
    return re.search(rf"(?ms)^    private static (?:void|boolean|String|TvXrayStore\.Value) {n}\(.*?^    \}}",text)[0]
if "retireOnDetach(editor, scroll);" not in text:
    raise ValueError("editor detached-window hook is missing")
consent = "void requestPinAction(" in text
if consent:
    prompt, = re.findall(r"(?ms)^    private interface PinPrompt \{.*?^    \}", text)
    pin_methods = prompt + "\n" + "\n".join(method(n) for n in (
        "matchesDraft", "readDraft", "finishPinReview", "requestPinAction", "pinReviewMessage", "showPinReview"))
    pin_methods = pin_methods.replace("android.view.WindowManager.BadTokenException", "BadTokenException")
    assert text.count("checkDraft(true,") == 1
    click, = re.findall(r"(?s)onEditorClick\(dlg.getButton\(AlertDialog.BUTTON_POSITIVE\), ready, v -> (.*?)onEditorClick\(latency,", text)
    assert "requestPinAction(" in click and "checkDraft(true," in click
    latency, = re.findall(r"(?s)onEditorClick\(latency, ready, v -> (.*?)onEditorClick\(resetPin,",text)
    assert "requestPinAction(" in latency and "showPinReview(host,pinReview,fingerprint,true," in latency
    assert text.count("measureDraft(") == 2 and "() -> measureDraft(active.getAsBoolean(),checks.get()," in latency
    generation = "pinReviewGeneration.incrementAndGet();" in text
    guard = "pinVisit==pinReviewGeneration && " if generation else ""
    save_button = """long pinVisit=pinReviewGeneration;
        requestPinAction(editor,dialog,store,status,controls,
          () -> """ + guard + """foreground && editorVisible(activity,dialog),
          () -> """ + guard + """foreground && editorVisible(activity,dialog) && link.hasWindowFocus(),
          () -> readDraft(link,pin,groups,channels,builtin,udp,fragment),
          () -> draft(true,store),
          (fingerprint,go,stop) -> {
              shownFingerprint=fingerprint; approve=go; decline=stop;
              showPinReview(activity,review,fingerprint,false,go,stop);
          });"""
else:
    pin_methods = "private static String pinReviewMessage(String pin){return \"\";}"
    save_button = "draft(true,store);"
measurement, = re.findall(r"(?ms)^    public interface Measurement \{.*?^    \}", text)
pipe=(pathlib.Path(repo)/p).with_name("TvPlaybackPipe.java").read_text()
wire, = re.findall(r"input\.putString\(TvXrayService\.LINK,(.*)\);",pipe)
# Only the pinned synthetic QR and percent-encoded samples go through this host probe.
fixtures=json.loads((pathlib.Path(repo)/"native-bridge/bridge/testdata/shares.json").read_text())
cases=[row["link"] for row in fixtures if row["link"].startswith("vmess://") or
       row["id"] in {"trojan-transport-ws","trojan-password-fake%252Bpassword","vless-transport-grpc"}]
watch=text[text.index("        link.addTextChangedListener("):text.index("        retireOnDetach(editor, scroll);")]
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
        var current=value;
"""+watch+"""
    }
    static String[] fixtures(){return new String[]{"""+",".join(json.dumps(c) for c in cases)+"""};}
    static String serviceInput(TvXrayStore.Value config){return """+wire+""";}
    void paste(ClipData clip){activity.clip=clip;link.setText(clipboardShare(activity));}
    static class Context { static final String CLIPBOARD_SERVICE="clipboard"; }
    record ClipboardManager(ClipData getPrimaryClip) {}
    record ClipDescription(boolean plain) {
        static final String MIMETYPE_TEXT_PLAIN="text/plain";
        boolean hasMimeType(String type){return plain&&MIMETYPE_TEXT_PLAIN.equals(type);}
    }
    record ClipData(int getItemCount,ClipDescription getDescription,String getText,Object getUri,Object getIntent){
        ClipData getItemAt(int i){if(i!=0)throw new AssertionError();return this;}
    }
    record Editable(String value){@Override public String toString(){return value;}}
    interface TextWatcher {
        void beforeTextChanged(CharSequence s,int start,int count,int after);
        void onTextChanged(CharSequence s,int start,int before,int count);
        void afterTextChanged(Editable editable);
    }
    void detach(){dialog.showing=false;root.detach();}
    void close(){detach();EPOCH.close(editor);}
    void test(Measurement test, TvXrayStore store){
        if (!link.hasWindowFocus()) return;
        measureDraft(foreground,test,editor,dialog,activity,store,status,controls,link,pin,udp,fragment);
    }
    void pressTest(Measurement test,TvXrayStore store){
        if (!foreground || !editorVisible(activity,dialog) || !link.hasWindowFocus()) return;
        """+save_button.replace("draft(true,store)", "measureDraft(foreground,test,editor,dialog,activity,store,status,controls,link,pin,udp,fragment)").replace("fingerprint,false,go,stop","fingerprint,true,go,stop")+"""
    }
    boolean foreground=true;
    long pinReviewGeneration;
    void pause(){foreground=false;pinReviewGeneration++;if(review[0]!=null)review[0].dismiss();EPOCH.cancelMeasurement(editor);}
    void resume(){foreground=true;}
    void draft(boolean save,TvXrayStore store){checkDraft(save,editor,dialog,activity,store,status,controls,link,pin,groups,channels,builtin,udp,fragment);}
    Runnable approve,decline;
    final AlertDialog[] review={null};
    String shownFingerprint;
    String shownMessage(){return shownFingerprint==null?"":pinReviewMessage(shownFingerprint);}
    void pressSave(TvXrayStore store){
        if (!foreground || !editorVisible(activity,dialog) || !link.hasWindowFocus()) return;
        """+save_button+"""
    }
    void confirmPinReset(TvXrayStore store){clear(editor,dialog,activity,store,status,controls,false,link,pin,groups,channels,builtin,udp,fragment);}
    void confirmClear(TvXrayStore store){clear(editor,dialog,activity,store,status,controls,true,link,pin,groups,channels,builtin,udp,fragment);}
    static Runnable work(){return STORE.queue.removeFirst();}
    static boolean hasWork(){return !STORE.queue.isEmpty();}
    static void ui(){while(!MAIN.queue.isEmpty()) MAIN.queue.removeFirst().run();}
    static void setEnabled(boolean enabled,AlertDialog d,View[] controls){d.enabled=enabled;}
    static class View {
        interface OnClickListener {void onClick(View view);}
        OnClickListener click;
        boolean focused=true,requestedFocus;
        boolean hasWindowFocus(){return focused;}
        boolean requestFocus(){requestedFocus=true;return true;}
        void setOnClickListener(OnClickListener listener){click=listener;}
        void press(){if(click!=null)click.onClick(this);}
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
    static final class BadTokenException extends RuntimeException {}
    static final class Activity {
        boolean badWindowToken;
        ClipData clip;
        Object getSystemService(String name){return new ClipboardManager(clip);}
        boolean finishing,destroyed;
        boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
    }
    static final class AlertDialog {
        static final int BUTTON_NEGATIVE=-2,BUTTON_POSITIVE=-1;
        final View positive=new View(), negative=new View();
        java.util.function.Consumer<AlertDialog> onShow,onDismiss;
        String action; boolean showing=true,enabled=true,badWindowToken;
        boolean isShowing(){return showing;}
        View getButton(int which){return which==BUTTON_POSITIVE?positive:negative;}
        void setOnShowListener(java.util.function.Consumer<AlertDialog> l){onShow=l;}
        void setOnDismissListener(java.util.function.Consumer<AlertDialog> l){onDismiss=l;}
        void show(){if(badWindowToken)throw new BadTokenException();showing=true;if(onShow!=null)onShow.accept(this);}
        void dismiss(){if(!showing)return;showing=false;if(onDismiss!=null)onDismiss.accept(this);}
        static final class Builder {
            private final AlertDialog dialog=new AlertDialog();
            Builder(Activity activity){dialog.showing=false;dialog.badWindowToken=activity.badWindowToken;}
            Builder setTitle(String title){return this;}
            Builder setMessage(String message){return this;}
            Builder setNegativeButton(String name,Object handler){dialog.negative.setOnClickListener(v->dialog.dismiss());return this;}
            Builder setPositiveButton(String name,Object handler){dialog.action=name;return this;}
            AlertDialog create(){return dialog;}
        }
    }
    static class TextView extends View { String text=""; String getText(){return text;} void setText(String text){this.text=text;} }
    static final class EditText extends TextView {
        String error;
        void setError(String message){error=message;}
        TextWatcher watcher;
        void addTextChangedListener(TextWatcher w){watcher=w;}
        int length(){return text.length();}
        @Override void setText(String next){super.setText(next);if(watcher!=null)watcher.afterTextChanged(new Editable(text));}
    }
    static final class CheckBox extends View {boolean value;boolean isChecked(){return value;}void setChecked(boolean b){value=b;}}
    static final class Dispatch {
        final ArrayDeque<Runnable> queue=new ArrayDeque<>();
        void execute(Runnable r){queue.addLast(r);}
        void post(Runnable r){queue.addLast(r);}
    }
    /** A deliberate JNI receipt boundary; existing real-Go evidence is separate. */
    static final class TvDraftVerifier {
        static final class Unavailable extends RuntimeException { private static final long serialVersionUID=1L; }
        static boolean unavailable;
        static boolean check(Activity host,String link,String pin,boolean udp,boolean fragment){
            if(unavailable)throw new Unavailable();
            Bridge.checkOptions(link,pin,udp,fragment);
            return needsTrust(host,link,pin);
        }
        static boolean needsTrust(Activity host,String link,String pin){
            if(unavailable)throw new Unavailable();
            return Bridge.needsCertificateTrust(link,pin);
        }
    }
    static final class Bridge {
        static Runnable whileChecking;
        static Runnable onTrustReadyProfileCheck;
        static int checks;
        static String expectedWire, checked, trusted;
        static void checkOptions(String link,String pin,boolean udp,boolean fragment){
            checks++;
            Runnable r=whileChecking; whileChecking=null;
            if(r!=null)r.run(); // controlled system event while the real worker awaits native receipt
            if(expectedWire!=null){
                checked=link;
                // A legacy QR goes to Base64 before fragment parsing in the pinned converter.
                if(link.startsWith("vmess://")&&!expectedWire.contains("@"))Base64.getDecoder().decode(link.substring(8));
                if(!link.equals(expectedWire))throw new IllegalArgumentException("unexpected fixture");
                return;
            }
            if(link.equals(TrustWitness.BAD_NATIVE)) throw new IllegalArgumentException("controlled native rejection");
            if(!link.equals(TrustWitness.NORMAL)&&!link.equals(TrustWitness.OTHER)&&!link.equals(TrustWitness.OLD)
                &&!link.equals(TrustWitness.OLD_LABEL)) throw new AssertionError("unsupported synthetic witness");
        }
        static boolean needsCertificateTrust(String link,String pin){
            if(expectedWire!=null)trusted=link;
            if (onTrustReadyProfileCheck != null && link.equals(TrustWitness.NORMAL)) {
                Runnable r=onTrustReadyProfileCheck; onTrustReadyProfileCheck=null; r.run();
            }
            return (link.equals(TrustWitness.OLD)||link.equals(TrustWitness.OLD_LABEL))&&pin.isEmpty();
        }
    }
"""+measurement+"\n"+method("measureDraft")+"\n"+method("clipboardShare")+"\n"+method("retireOnDetach")+"\n"+method("editorVisible")+"\n"+method("checkDraft")+"\n"+method("clear")+"\n"+
    method("keepPreviousUntilTrusted")+"\n"+pin_methods+"\n"+"}\n")
