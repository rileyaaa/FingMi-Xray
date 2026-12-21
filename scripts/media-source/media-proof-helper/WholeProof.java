package org.fingmi593.wholeproof;
import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.os.Bundle;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.os.Build;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.InputDevice;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.*;
/** No inputs besides a fixed test case ID. Only synthetic UI, no external app outputs. */
public final class WholeProof extends Instrumentation {
    static final String TARGET="com.fongmi.android.tv";
    static final String PREFIX=TARGET+":id/";
    String mode;
    boolean fullClicked, subtitleTerminal;
    static final Set<String> MODES=Set.of("A07_LOCAL_EMPTY_EXIT_READY","A07_LOCAL_EMPTY_FILE_ERROR","A07_LOCAL_GRID_EARLY","A07_LOCAL_GRID_LATE","FULL","AUDIO","TEXT","ASELECT","ACHECK","TSELECT","TCHECK","TARM","TRESET","TOFF","ACLOSE","TCLOSE","CUEEMPTY","CUEOVERLAY","LNAV","LIVE_EXIT_READY","LIVE_LINE_SELECT","LIVE_LINE_READ","LIVE_LINE_SELECT_DPAD","LIVE_LINE_READ_DPAD","LIVE_LINE_SELECT_OPEN","LIVE_LINE_READ_OPEN","LIVE_LINE_SELECT_REMOTE","LIVE_LINE_READ_REMOTE","OWNED_FULLSCREEN","VOD_DETAIL","A04_DETAIL_NORTH","A04_DETAIL_SOUTH","OFFSET_READ_ONLY",
        "V10_OP_OFF","V10_OP_ONE","V10_OP_AUTO","V10_ED_OFF","V10_ED_ONE","V10_ED_AUTO","REPEAT_ARM",RedrawRows.MODE,
        "ENGINE_SWITCH_MPV","ENGINE_SWITCH_EXO","ENGINE_CHECK_MPV","ENGINE_CHECK_EXO","P10_OPEN_ENGINE","P10_CLOCK","LG_PLAYER","LG_LIST","LG_ROWS","LG_MIDNIGHT_ROWS","LG_SECOND_LIST","LG_SECOND_ROWS","LR_PAST","BG_CLOCK","NUMERIC_12","QUEUE_NEXT","QUEUE_PREV","PALETTE_EARLY","PALETTE_LATE","GRID_PHASE_EARLY","GRID_PHASE_LATE","GRID_DIAG_EARLY","GRID_DIAG_LATE","COMMENT_TINT","COMMENT_TINT_DETAIL","AV1_CAPS","MPV_HARDWARE_PREPARE","MPV_HARDWARE_READ","VOD_PAGER","ENGINE_SETTING","RENDER_SETTING","STORAGE_EMPTY_EDITOR","SPEED_TOGGLE","SPEED_CLOCK",
        "KP_ADD","KP_REMOVE","KP_HOME_OPEN","KP_CARD_PRESENT","KP_CARD_OPEN","KP_EMPTY");
    public void onCreate(Bundle b){super.onCreate(b);mode=b.getString("mode");start();}
    static void must(boolean b){if(!b)throw new AssertionError();}
    static boolean own(AccessibilityNodeInfo n){return n!=null&&TARGET.contentEquals(n.getPackageName())&&n.isVisibleToUser();}
    static List<AccessibilityNodeInfo> ids(AccessibilityNodeInfo root,String id){
        List<AccessibilityNodeInfo> out=new ArrayList<>();
        if(own(root))for(AccessibilityNodeInfo n:root.findAccessibilityNodeInfosByViewId(PREFIX+id))
            if(own(n))out.add(n);
        return out;
    }
    static AccessibilityNodeInfo id(AccessibilityNodeInfo root,String id){
        List<AccessibilityNodeInfo> found=ids(root,id);
        return found.size()==1?found.get(0):null;
    }
    static boolean click(AccessibilityNodeInfo n){
        for(int i=0;i<4&&own(n);i++,n=n.getParent())if(n.isClickable()){
            must(n.isEnabled()&&n.performAction(AccessibilityNodeInfo.ACTION_CLICK));return true;
        }
        return false;
    }
    boolean check(AccessibilityNodeInfo r){
        switch(mode){
            case "FULL":{
                AccessibilityNodeInfo n=id(r,"video"),t=id(r,"name");
                if(!own(n))return false;
                android.graphics.Rect screen=new android.graphics.Rect(),rect=new android.graphics.Rect();
                r.getBoundsInScreen(screen);n.getBoundsInScreen(rect);
                if(screen.isEmpty()||rect.isEmpty())return false;
                if(rect.width()*100>=screen.width()*96&&rect.height()*100>=screen.height()*96)return true;
                if(!own(t)||t.getText()==null||(!"AtlasMKVProof".contentEquals(t.getText())&&
                        !"AtlasCueWindowProof".contentEquals(t.getText())))return false;
                if(!fullClicked)fullClicked=click(n);
                return false;
            }
            case "ASELECT":case "ACHECK":case "TSELECT":case "TCHECK":case "TARM":case "TRESET":case "TOFF":return selectProof(r);
            default:return false;
        }
    }
    static int center(AccessibilityNodeInfo node){
        android.graphics.Rect rect=new android.graphics.Rect();
        node.getBoundsInScreen(rect);
        return rect.centerX();
    }
    static ForegroundWindow.Ready<AccessibilityNodeInfo> foreground(UiAutomation ui) {
        AccessibilityNodeInfo root=ui.getRootInActiveWindow();
        List<ForegroundWindow.Candidate<AccessibilityNodeInfo>> windows=new ArrayList<>();
        for(AccessibilityWindowInfo w:ui.getWindows()){
            boolean engaged=w.isFocused()||w.isActive();
            boolean application=w.getType()==AccessibilityWindowInfo.TYPE_APPLICATION;
            AccessibilityNodeInfo r=engaged&&application?w.getRoot():null;
            boolean target=own(r);
            windows.add(new ForegroundWindow.Candidate<>(w.getId(),w.getLayer(),engaged,application,target,target?r:null));
        }
        return ForegroundWindow.pick(root,root==null?-1:root.getWindowId(),own(root),windows);
    }
    static final Set<String> CONTROL_IDS=Set.of("next","prev","player","decoder","reset","replay","repeat","speed","scale","text","audio","video");
    private static boolean actionAvailable(AccessibilityNodeInfo n,int action) {
        return own(n)&&n.getActionList().stream().anyMatch(a->a.getId()==action);
    }
    private static boolean fullscreenShape(AccessibilityNodeInfo root) {
        var v=id(root,"video");
        if(!own(root)||!own(v))return false;
        var a=new android.graphics.Rect();var b=new android.graphics.Rect();
        root.getBoundsInScreen(a);v.getBoundsInScreen(b);
        return !a.isEmpty()&&!b.isEmpty()&&b.width()*100>=a.width()*96&&b.height()*100>=a.height()*96;
    }
    private static String withinStrip(AccessibilityNodeInfo strip) {
        var seen=new ArrayList<String>();
        for(String k:CONTROL_IDS) {
            var n=id(strip,k);
            if(own(n))seen.add(k+"_"+center(n));
        }
        Collections.sort(seen);return String.join(",",seen);
    }
    private boolean openTrack(UiAutomation ui) throws InterruptedException {
        final boolean speed="SPEED_TOGGLE".equals(mode), decoder="MPV_HARDWARE_PREPARE".equals(mode)||"MPV_HARDWARE_READ".equals(mode);
        final int clickAction=speed?AccessibilityNodeInfo.ACTION_LONG_CLICK:AccessibilityNodeInfo.ACTION_CLICK;
        ChipStrip.Plan plan=new ChipStrip.Plan();
        String last="WAIT";
        String target=speed?"speed":decoder?"decoder":mode.equals("AUDIO")?"audio":"text";
        int trackWindow=-1;
        AccessibilityNodeInfo scrollingStrip=null;
        for(int round=0;round<18;round++) {
            Thread.sleep(125);
            var initial=foreground(ui);
            var root=initial.root();
            if(!own(root)&&trackWindow<0&&round<7)continue;
            if(trackWindow>=0&&(!own(root)||trackWindow!=initial.id())){
                mark(decoder?"DECODER_ACTION_UNWITNESSED":"TRACK_FOREGROUND_CHANGED");return false;
            }
            if(own(root))trackWindow=initial.id();
            var panel=id(root,"control");
            var strip=id(panel,"action");
            if(plan.awaitingScroll()&&(!own(strip)||!strip.equals(scrollingStrip))){
                mark("TRACK_STRIP_CHANGED");return false;
            }
            var chip=id(strip,target);
            boolean valid=own(chip)&&chip.isEnabled()&&chip.getWindowId()==initial.id()&&
                    (speed?chip.isLongClickable()&&actionAvailable(chip,clickAction):chip.isClickable());
            int scrollRight=AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_RIGHT.getId();
            int scrollLeft=AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_LEFT.getId();
            boolean r=actionAvailable(strip,scrollRight)||actionAvailable(strip,AccessibilityNodeInfo.ACTION_SCROLL_FORWARD);
            boolean l=actionAvailable(strip,scrollLeft)||actionAvailable(strip,AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
            String viewport=withinStrip(strip);
            var decision=plan.next(new ChipStrip.Seen(own(root),fullscreenShape(root),own(panel),own(strip),
                    own(chip),valid,r,l,viewport),SystemClock.uptimeMillis());
            last=decision.name();
            var fresh=foreground(ui);
            if(fresh.id()!=initial.id()||!own(fresh.root())) {mark("TRACK_FOREGROUND_CHANGED");return false;}
            switch(decision) {
               case READY:
                 var currentStrip=id(id(fresh.root(),"control"),"action");
                 var current=id(currentStrip,target);
                 if(!own(currentStrip)||!currentStrip.equals(strip)||!own(current)||!current.equals(chip)
                         ||!current.isEnabled()||
                         (speed?current.getWindowId()!=fresh.id()||!current.isLongClickable()||!actionAvailable(current,clickAction):!current.isClickable())) {
                     mark("TRACK_CHIP_CHANGED");return false;
                 }
                 long issued=speed?SystemClock.elapsedRealtime():0;
                 if(current.performAction(clickAction)){
                     if(!decoder)mark(speed?"SPEED_PRIVATE;"+issued:"TRACK_CHIP_CLICKED");return true;
                 }
                 mark("TRACK_CHIP_CLICK_REFUSED");return false;
               case SHOW_PANEL:
                 if(!fullscreenShape(fresh.root())){mark("TRACK_NOT_FULLSCREEN");return false;}
                 long t=SystemClock.uptimeMillis();
                 var down=new KeyEvent(t,t,KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_MENU,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
                 var up=KeyEvent.changeAction(down,KeyEvent.ACTION_UP);
                 // Both members of the pair are dispatched exactly once, even if DOWN returns false.
                 boolean first=ui.injectInputEvent(down,true),second=ui.injectInputEvent(up,true);
                 if(!(first&&second)){mark("TRACK_MENU_KEY_REFUSED");return false;}
                 break;
               case RIGHT: case LEFT:
                 var same=id(id(fresh.root(),"control"),"action");
                 if(!own(same)||!same.equals(strip)){mark("TRACK_STRIP_CHANGED");return false;}
                 if(!viewport.equals(withinStrip(same)))break;
                 int action=decision==ChipStrip.Result.RIGHT?
                    (actionAvailable(same,scrollRight)?scrollRight:AccessibilityNodeInfo.ACTION_SCROLL_FORWARD):
                    (actionAvailable(same,scrollLeft)?scrollLeft:AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
                 if(!actionAvailable(same,action)||!same.performAction(action)){
                     mark("TRACK_STRIP_SCROLL_REFUSED");return false;
                 }
                 plan.acceptedScroll(decision,viewport,SystemClock.uptimeMillis());
                 scrollingStrip=same;
                 break;
               case WAIT:break;
               default:mark("TRACK_"+last);return false;
            }
        }
        mark("TRACK_DEADLINE_"+last);return false;
    }
    private static final Set<String> FRENCH = Set.of("French","法語","法语","法文");
    private static final Set<String> ENGLISH = Set.of("English","英語","英语","英文");
    private static boolean knownLabel(CharSequence value,Set<String> keys) {
        if(value==null)return false;
        String[] names=value.toString().split("[,，·]");
        for(String n:names)if(keys.contains(n.trim()))return true;
        return false;
    }
    private static AccessibilityNodeInfo row(AccessibilityNodeInfo modal,Set<String> language) {
        AccessibilityNodeInfo list=id(modal,"recycler"),answer=null;
        if(!own(list))return null;
        for(var label:ids(list,"text")){
            if(!knownLabel(label.getText(),language))continue;
            for(int i=0;i<3&&own(label)&&!label.equals(list);i++,label=label.getParent()){
                if(label.getWindowId()!=list.getWindowId())break;
                if(!label.isClickable())continue;
                if(answer!=null)return null;
                answer=label;break;
            }
        }
        return answer;
    }
    private enum TrackSurface {AUDIO, TEXT, UNKNOWN}

    private static TrackSurface trackSurface(AccessibilityNodeInfo root) {
        AccessibilityNodeInfo title=id(root,"title"), list=id(root,"recycler");
        if (!own(title) || !own(list) || title.getText()==null ||
                title.getWindowId()!=root.getWindowId() || list.getWindowId()!=root.getWindowId())
            return TrackSurface.UNKNOWN;
        // Identical language labels occur in the audio and subtitle lists.
        return switch(title.getText().toString()) {
            case "Select audio track","選擇音軌","选择音轨" -> TrackSurface.AUDIO;
            case "Select subtitle track","選擇字幕","选择字幕" -> TrackSurface.TEXT;
            default -> TrackSurface.UNKNOWN;
        };
    }

    private boolean closeTrack(UiAutomation ui) throws InterruptedException {
        TrackSurface expected="ACLOSE".equals(mode)?TrackSurface.AUDIO:TrackSurface.TEXT;
        AccessibilityNodeInfo held=null;
        int dialog=-1;
        // A separate am instrument connection can initially have no window or
        // only the Activity tree. Acquire the exact dialog on two observations.
        for(int tries=0;tries<8;tries++){
            Thread.sleep(125);
            var view=foreground(ui);
            var root=view.root();
            var actual=trackSurface(root);
            if(actual!=TrackSurface.UNKNOWN&&actual!=expected){
                mark("TRACK_CLOSE_WRONG_SURFACE");return false;
            }
            var list=actual==expected?id(root,"recycler"):null;
            boolean ready=own(list)&&list.refresh()&&own(list)&&list.getWindowId()==view.id()&&
                    (row(root,ENGLISH)!=null||(expected==TrackSurface.AUDIO&&row(root,FRENCH)!=null));
            if(held!=null){
                if(!ready||view.id()!=dialog||!held.equals(list)){
                    mark("TRACK_CLOSE_CHANGED");return false;
                }
                long t=SystemClock.uptimeMillis();
                var down=new KeyEvent(t,t,KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_BACK,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
                var up=KeyEvent.changeAction(down,KeyEvent.ACTION_UP);
                // Dispatch exactly one pair; an ACK is not evidence of dismissal.
                boolean d=ui.injectInputEvent(down,true),u=ui.injectInputEvent(up,true);
                if(!d||!u){mark("TRACK_CLOSE_KEY_REFUSED");return false;}
                int resumed=-1;
                for(int poll=0;poll<14;poll++){
                    Thread.sleep(125);
                    var next=foreground(ui);
                    var player=next.root();
                    boolean dialogGone=true;
                    for(var w:ui.getWindows())if(w.getId()==dialog)dialogGone=false;
                    if(dialogGone&&next.id()!=dialog&&fullscreenShape(player)&&
                            trackSurface(player)==TrackSurface.UNKNOWN){
                        if(resumed==next.id()){mark("TRACK_CLOSE_WITNESSED");return true;}
                        resumed=next.id();
                    }else resumed=-1;
                }
                mark("TRACK_CLOSE_UNCONFIRMED");return false;
            }
            if(ready){held=list;dialog=view.id();}
        }
        mark("TRACK_CLOSE_NOT_READY");return false;
    }

    private boolean liveNavigation(UiAutomation ui) throws InterruptedException {
        int window=-1, stable=0;boolean sent=false;
        AccessibilityNodeInfo heldFocus=null;
        for(int round=0;round<28;round++){
            Thread.sleep(125);
            var seen=foreground(ui);var root=seen.root();
            // id() is a unique-match lookup; ambiguity must not mean hidden.
            boolean hidden=fullscreenShape(root)&&ids(root,"control").isEmpty()&&
                    ids(root,"recycler").isEmpty()&&ids(root,"channel").isEmpty();
            if(window>=0&&(seen.id()!=window||!own(root))){mark("LIVE_NAV_CHANGED");return false;}
            if(!hidden){
                if(sent){mark("LIVE_NAV_PANEL_CHANGED");return false;}
                stable=0;continue;
            }
            if(window<0)window=seen.id();
            if(!sent){
                if(++stable<2)continue;
                // TAB is not handled by LiveInput: it only leaves Android touch
                // mode / acquires navigation focus. Never prime with channel keys.
                long t=SystemClock.uptimeMillis();
                var down=new KeyEvent(t,t,KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_TAB,0,0,-1,0,0,InputDevice.SOURCE_KEYBOARD);
                boolean a=ui.injectInputEvent(down,true),b=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
                if(!(a&&b)){mark("LIVE_NAV_KEY_REFUSED");return false;}
                sent=true;stable=0;continue;
            }
            var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if(own(focus)&&focus.getWindowId()==window&&focus.isEnabled()&&focus.isFocused()){
                if(focus.equals(heldFocus)){mark("LIVE_NAV_READY");return true;}
                heldFocus=focus;
            }else heldFocus=null;
        }
        mark("LIVE_NAV_NOT_READY");return false;
    }

    static boolean liveExitClear(AccessibilityNodeInfo root,int window) {
        if(window<0||!fullscreenShape(root)||root.getWindowId()!=window)return false;
        var player=id(root,"video");
        var widget=id(root,"widget");
        if(!under(player,root,window)||!under(widget,player,window))return false;
        // LiveActivity handles Back as dismissal while one of these is
        // visible, so never send a second Back just to reach the launcher.
        for(String k:new String[]{"control","bottom","digital","center","recycler","channel","error"})
            if(!ids(root,k).isEmpty())return false;
        return true;
    }
    private boolean liveExitRead(UiAutomation ui) throws InterruptedException {
        int prior=-1;
        for(int n=0;n<28;n++){
            Thread.sleep(125);
            var panel=foreground(ui);
            if(!liveExitClear(panel.root(),panel.id())){prior=-1;continue;}
            if(prior==panel.id()){mark("LIVE_EXIT_CLEAR");return true;}
            prior=panel.id();
        }
        mark("LIVE_EXIT_NOT_READY");return false;
    }

    private record LineRead(AccessibilityNodeInfo target,AccessibilityNodeInfo strip,LiveLineFacts.State state) {
        AccessibilityNodeInfo node() {return state==LiveLineFacts.State.READY?target:null;}
    }

    // The Leanback layout gives both the fullscreen frame and the Video
    // track button id "video". The latter exists only in the visible tray.
    // Distinguish roles by ancestry, never by a first/last result or its text.
    private static AccessibilityNodeInfo lineFrame(AccessibilityNodeInfo root,int window,
            AccessibilityNodeInfo panel,AccessibilityNodeInfo strip) {
        var widget=id(root,"widget");
        if(!under(widget,root,window))return null;
        var videos=ids(root,"video");
        if(videos.isEmpty()||videos.size()>2)return null;
        Rect viewport=new Rect();root.getBoundsInScreen(viewport);
        if(viewport.isEmpty())return null;
        AccessibilityNodeInfo frame=null;
        for(var video:videos){
            if(!under(video,root,window)||!under(widget,video,window))continue;
            Rect bounds=new Rect();video.getBoundsInScreen(bounds);
            if(!fills(viewport,bounds))continue;
            if(frame!=null)return null;
            frame=video;
        }
        if(frame==null)return null;
        if(videos.size()==2){
            if(!under(panel,frame,window)||!under(strip,panel,window))return null;
            var track=id(strip,"video");
            if(track==null||track.equals(frame)||!under(track,strip,window)||
                    !videos.stream().anyMatch(track::equals))return null;
        }
        return frame;
    }

    private static LineRead readLine(AccessibilityNodeInfo root,int window,String expected) {
        boolean owner=own(root)&&window>=0&&root.getWindowId()==window;
        var panel=id(root,"control");var strip=id(panel,"action");var line=id(strip,"line");
        var frame=owner?lineFrame(root,window,panel,strip):null;
        boolean player=frame!=null&&ids(root,"channel").isEmpty()&&ids(root,"error").isEmpty();
        boolean panelOwned=frame!=null&&under(panel,frame,window)&&under(strip,panel,window);
        boolean nodeOwned=panelOwned&&under(line,strip,window);
        var found=LiveLineFacts.classify(owner,player,panelOwned,nodeOwned,nodeOwned?line.getText():null,expected,
                nodeOwned&&line.isEnabled(),nodeOwned&&line.isClickable(),
                nodeOwned&&actionAvailable(line,AccessibilityNodeInfo.ACTION_CLICK),
                nodeOwned&&guideBox(strip).contains(guideBox(line)));
        return new LineRead(nodeOwned?line:null,panelOwned?strip:null,found);
    }

    private static AccessibilityNodeInfo liveLineNode(AccessibilityNodeInfo root,int window,String expected) {
        return readLine(root,window,expected).node();
    }

    private boolean liveLine(UiAutomation ui,boolean select) throws InterruptedException {
        String expected=select?"Atlas Primary":"Atlas Alternate";
        AccessibilityNodeInfo prior=null;
        int window=-1, clear=0;
        var observedFailure=new LiveLineFacts.Stable();
        boolean menu=false;
        for(int i=0;i<30;i++){
            Thread.sleep(125);
            var screen=foreground(ui);var root=screen.root();
            if(window>=0&&window!=screen.id()){mark("LIVE_LINE_WRONG_WINDOW");return false;}
            if(own(root))window=screen.id();
            var read=readLine(root,window,expected);
            if(menu)observedFailure.read(read.state(),screen.id());
            var line=read.node();
            if(line!=null&&line.equals(prior)&&line.refresh()){
                var exact=foreground(ui);
                if(exact.id()!=window||!line.equals(liveLineNode(exact.root(),window,expected))){
                    mark("LIVE_LINE_WRONG_WINDOW");return false;
                }
                long sent=select?SystemClock.elapsedRealtime():0;
                if(select&&!line.performAction(AccessibilityNodeInfo.ACTION_CLICK)){mark("LIVE_LINE_ACTION_REFUSED");return false;}
                mark(select?"LIVE_LINE_PRIVATE;"+sent:"LIVE_LINE_ALTERNATE_LABEL");return true;
            }
            prior=line;
            if(!menu&&liveExitClear(root,window)){
                if(++clear==2){
                    var finalWindow=foreground(ui);
                    if(finalWindow.id()!=window||!liveExitClear(finalWindow.root(),window)){mark("LIVE_LINE_WRONG_WINDOW");return false;}
                    long t=SystemClock.uptimeMillis();
                    var down=new KeyEvent(t,t,KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_MENU,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
                    boolean pressed=ui.injectInputEvent(down,true),
                        released=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
                    if(!(pressed&&released)){mark("LIVE_LINE_MENU_KEY_REFUSED");return false;}
                    menu=true;
                }
            }else clear=0;
        }
        mark(menu?observedFailure.result():"LIVE_LINE_SURFACE_NOT_WITNESSED");return false;
    }

    private static final List<String> LIVE_STRIP=List.of("config","home","playPause","line","player",
        "fingmiXray","decoder","speed","scale","invert","across","change","text","audio","video");
    private record LineKeyRead(int window,AccessibilityNodeInfo root,LiveLineNav.Key key,AccessibilityNodeInfo target,
                               AccessibilityNodeInfo focus,AccessibilityNodeInfo expected) {}

    private static LineKeyRead lineKeyRead(UiAutomation ui,String label,boolean select) {
        var view=foreground(ui);var root=view.root();int w=view.id();
        var found=readLine(root,w,label);
        if(found.state()!=LiveLineFacts.State.READY && found.state()!=LiveLineFacts.State.CHIP_ACTION_UNAVAILABLE)
            return null;
        var strip=found.strip();var line=found.target();
        if(!own(strip)||!own(line)||!guideBox(strip).contains(guideBox(line)))return null;
        if(!select)return new LineKeyRead(w,root,LiveLineNav.Key.CENTER,line,null,null);
        var focused=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!under(focused,strip,w)||!focused.isFocused())return null;
        var slots=new ArrayList<LiveLineNav.Slot>();
        var named=new HashMap<String,AccessibilityNodeInfo>();
        for(String name:LIVE_STRIP){
            var candidates=ids(strip,name);
            if(candidates.isEmpty())continue;
            if(candidates.size()!=1)return null;
            var x=candidates.get(0);
            if(!under(x,strip,w))return null;
            var box=guideBox(x);
            slots.add(new LiveLineNav.Slot(name,box.x(),box.right(),x.equals(focused),
                         x.isEnabled()&&x.isFocusable(),true));
            named.put(name,x);
        }
        var frame=guideBox(strip);
        slots.sort(Comparator.comparingInt(LiveLineNav.Slot::lo));
        var plan=LiveLineNav.plan(slots,frame.x(),frame.right(),true);
        if(plan==LiveLineNav.Key.REFUSED)return null;
        AccessibilityNodeInfo next=null;
        for(int i=0;i<slots.size();i++)if(slots.get(i).focused()){
            var dest=slots.get(i+(plan==LiveLineNav.Key.RIGHT?1:plan==LiveLineNav.Key.LEFT?-1:0));
            next=named.get(dest.id());
        }
        if(next==null||!next.isEnabled())return null;
        return new LineKeyRead(w,root,plan,line,focused,next);
    }

    private boolean liveLineDpad(UiAutomation ui,boolean select) throws InterruptedException {
        return liveLineDpad(ui,select,true);
    }

    private boolean liveLineDpad(UiAutomation ui,boolean select,boolean mayOpen) throws InterruptedException {
        return liveLineDpad(ui,select,mayOpen,null,0);
    }

    private boolean liveLineDpad(UiAutomation ui,boolean select,boolean mayOpen,LineRemoteOwner remote,long cut) throws InterruptedException {
        var label=select?"Atlas Primary":"Atlas Alternate";
        int moves=0;
        var entry=new LiveLineNav.Entry();
        var failures=new LiveLineFacts.Stable();
        boolean sawControl=false,sawMissingFocus=false;
        LineKeyRead prior=null;
        AccessibilityNodeInfo expected=null;
        for(int i=0;i<48&&(remote==null||SystemClock.uptimeMillis()<cut);i++){
            Thread.sleep(125);
            var observed=foreground(ui);
            int window=observed.id();
            if(remote!=null&&(!remote.equals(lineRemoteOwner(ui))||window!=remote.window()||
                    !remote.root().equals(observed.root()))){
                mark("LIVE_LINE_WRONG_WINDOW");return false;
            }
            var facts=readLine(observed.root(),window,label).state();
            boolean panel=facts==LiveLineFacts.State.READY||facts==LiveLineFacts.State.CHIP_ACTION_UNAVAILABLE;
            var mode=entry.next(window,panel,mayOpen&&!panel&&liveExitClear(observed.root(),window));
            if(mode==LiveLineNav.Entry.Step.WRONG_WINDOW){mark("LIVE_LINE_WRONG_WINDOW");return false;}
            boolean currentControl=facts!=LiveLineFacts.State.SURFACE_NOT_WITNESSED&&
                facts!=LiveLineFacts.State.PANEL_UNWITNESSED&&facts!=LiveLineFacts.State.WRONG_WINDOW;
            if(currentControl)sawControl=true;
            if(entry.entered()||currentControl||!mayOpen)failures.read(facts,window);
            if(mode==LiveLineNav.Entry.Step.MENU){
                var fresh=foreground(ui);
                if(fresh.id()!=window||!liveExitClear(fresh.root(),window)){
                    mark("LIVE_LINE_SNAPSHOT_UNSTABLE");return false;
                }
                if(!injectDecoderKey(ui,KeyEvent.KEYCODE_MENU)){
                    mark("LIVE_LINE_MENU_KEY_REFUSED");return false;
                }
            }
            if(mode!=LiveLineNav.Entry.Step.PANEL){prior=null;continue;}
            var current=lineKeyRead(ui,label,select);
            if(current==null||current.window()!=window){
                sawMissingFocus|=select;
                prior=null;continue;
            }
            if(expected!=null&&!expected.equals(current.focus())){prior=null;continue;}
            if(!current.equals(prior)){prior=current;continue;}
            var exact=lineKeyRead(ui,label,select);
            if(!current.equals(exact)||remote!=null&&(!remote.equals(lineRemoteOwner(ui))||
                    !remote.root().equals(exact.root())||SystemClock.uptimeMillis()>=cut)){
                mark("LIVE_LINE_SNAPSHOT_UNSTABLE");return false;
            }
            if(!select){
                mark("LIVE_LINE_ALTERNATE_LABEL");return true;
            }
            if(current.key()==LiveLineNav.Key.CENTER){
                long elapsedBefore=SystemClock.elapsedRealtime();
                if(!injectDecoderKey(ui,KeyEvent.KEYCODE_DPAD_CENTER)){
                    mark("LIVE_LINE_ACTION_REFUSED");return false;
                }
                mark("LIVE_LINE_PRIVATE;"+elapsedBefore);
                return true;
            }
            if(++moves>5||!injectDecoderKey(ui,current.key()==LiveLineNav.Key.RIGHT?KeyEvent.KEYCODE_DPAD_RIGHT:
                                           KeyEvent.KEYCODE_DPAD_LEFT)){
                mark("LIVE_LINE_DPAD_FOCUS_UNWITNESSED");return false;
            }
            expected=current.expected();
            prior=null;
        }
        var result=entry.entered()||sawControl||!mayOpen?failures.result():"LIVE_LINE_SURFACE_NOT_WITNESSED";
        mark(expected!=null||sawMissingFocus&&result.equals("LIVE_LINE_SNAPSHOT_UNSTABLE")?
            "LIVE_LINE_DPAD_FOCUS_UNWITNESSED":result);
        return false;
    }

    private record OwnedFullscreen(int window,AccessibilityNodeInfo layout,AccessibilityNodeInfo video,
                                    AccessibilityNodeInfo focus,Rect viewport,Rect player) {}

    private static boolean under(AccessibilityNodeInfo node,AccessibilityNodeInfo ancestor,int window) {
        for(int depth=0;depth<12&&own(node)&&node.getWindowId()==window;depth++,node=node.getParent())
            if(node.equals(ancestor))return true;
        return false;
    }

    private static boolean fills(Rect outer,Rect inner) {
        return !inner.isEmpty()&&outer.contains(inner)&&inner.width()*100>=outer.width()*96&&
                inner.height()*100>=outer.height()*96;
    }

    private static OwnedFullscreen ownedVod(UiAutomation ui) {
        var active=ui.getRootInActiveWindow();
        if(!own(active)||active.getWindowId()<0)return null;
        int window=active.getWindowId();
        var windows=ui.getWindows();
        AccessibilityWindowInfo focused=null;
        for(var w:windows){
            if(w.getId()==window){
                if(focused!=null||w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION||
                        !w.isFocused()||!w.isActive())return null;
                focused=w;
            }else if(w.isFocused()||w.isActive())return null;
        }
        if(focused==null||!active.equals(focused.getRoot()))return null;
        Rect viewport=new Rect();focused.getBoundsInScreen(viewport);
        if(viewport.left<0||viewport.top<0||viewport.width()<320||viewport.height()<180||
                viewport.width()>4096||viewport.height()>4096)return null;
        // A still-listed popup on top of VideoActivity cannot authorize a
        // key merely because the popup has stopped owning input.
        for(var w:windows)if(w.getId()!=window&&w.getLayer()>=focused.getLayer()
                &&w.getType()==AccessibilityWindowInfo.TYPE_APPLICATION){
            Rect overlay=new Rect();w.getBoundsInScreen(overlay);
            if(Rect.intersects(viewport,overlay))return null;
        }
        // VideoActivity enters fullscreen by expanding the video child of
        // the VOD ProgressLayout and giving it focus. Drawer lookups are
        // plural: duplicate visible IDs do not mean hidden.
        for(String id:new String[]{"control","action","recycler","channel","scroll","episode","error"})
            if(!ids(active,id).isEmpty())return null;
        var layout=id(active,"progressLayout");var video=id(active,"video");
        var focus=active.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!own(layout)||layout.getWindowId()!=window||!own(video)||!video.isEnabled()||
                !under(video,layout,window)||!own(focus)||!focus.isFocused()||!focus.isEnabled()||
                !under(focus,video,window))return null;
        Rect vod=new Rect(),player=new Rect();
        layout.getBoundsInScreen(vod);video.getBoundsInScreen(player);
        if(!fills(viewport,vod)||!fills(viewport,player)||!fills(vod,player))return null;
        return new OwnedFullscreen(window,layout,video,focus,viewport,player);
    }

    static boolean engineReadyFullscreen(UiAutomation ui,int window) {
        var owned=ownedVod(ui);
        return owned!=null&&owned.window()==window;
    }

    private boolean readOwnedFullscreen(UiAutomation ui) throws InterruptedException {
        OwnedFullscreen first=null;
        for(int read=0;read<8;read++){
            Thread.sleep(125);
            var next=ownedVod(ui);
            if(first!=null){
                if(first.equals(next)){mark("OWNED_FULLSCREEN_READY");return true;}
                mark("OWNED_FULLSCREEN_CHANGED");return false;
            }
            first=next;
        }
        mark("OWNED_FULLSCREEN_NOT_READY");return false;
    }

    // An idle-waiting UI dump can time out while the VOD preview renders.
    // Read only the synthetic detail structure using the live SDK30 API.
    private static final String[] VOD_ROWS={"flag","quality","episode","array","part","quick"};
    private static final String[] VOD_EPISODES={"Atlas Episode One","Atlas Episode Two","Atlas Episode Three"};
    private record VodItem(AccessibilityNodeInfo node,Rect area,int episode) {}
    private record VodRead(AccessibilityNodeInfo root,AccessibilityNodeInfo layout,AccessibilityNodeInfo title,
                           List<AccessibilityNodeInfo> rows,List<VodItem> episodes,
                           AccessibilityNodeInfo sort,AccessibilityNodeInfo direction,AccessibilityNodeInfo focus,
                           Rect viewport,String wire) {}

    private static Rect vodArea(AccessibilityNodeInfo node,int window,Rect limit) {
        if(limit==null||!own(node)||node.getWindowId()!=window)return null;
        Rect area=new Rect();
        node.getBoundsInScreen(area);
        return !area.isEmpty()&&limit.contains(area)?area:null;
    }

    private static String vodCoords(Rect area) {
        return area.left+","+area.top+","+area.right+","+area.bottom;
    }

    private static boolean vodText(AccessibilityNodeInfo node,String wanted) {
        CharSequence value=node.getText();
        return value!=null&&wanted.contentEquals(value);
    }

    private static VodRead vodDetail(UiAutomation ui) {
        return vodDetail(ui,A04VodFixture.exact("VOD_DETAIL"));
    }

    private static VodRead vodDetail(UiAutomation ui,A04VodFixture.Spec fixture) {
        var root=ui.getRootInActiveWindow();
        if(!own(root)||root.getWindowId()<=0)return null;
        int window=root.getWindowId();
        var windows=ui.getWindows();
        AccessibilityWindowInfo active=null;
        for(var w:windows){
            if(w.getId()==window){
                if(active!=null||w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION||
                        !w.isActive()||!w.isFocused())return null;
                active=w;
            }else if(w.isActive()||w.isFocused())return null;
        }
        if(active==null||!root.equals(active.getRoot()))return null;
        Rect viewport=new Rect();
        active.getBoundsInScreen(viewport);
        if(viewport.left<0||viewport.top<0||viewport.right>4096||viewport.bottom>4096||
                viewport.width()<320||viewport.height()<180)return null;
        for(var w:windows)if(w.getId()!=window&&w.getLayer()>=active.getLayer()
                &&w.getType()==AccessibilityWindowInfo.TYPE_APPLICATION){
            Rect overlay=new Rect();w.getBoundsInScreen(overlay);
            if(Rect.intersects(viewport,overlay))return null;
        }

        // The harness independently brackets this invocation with the exact
        // VideoActivity/PID. Its root class/window title alone isn't an Activity name.
        var layout=id(root,"progressLayout");
        var vod=vodArea(layout,window,viewport);
        if(vod==null||!ids(layout,"control").isEmpty()||!ids(layout,"error").isEmpty())return null;
        AccessibilityNodeInfo title=null;
        for(var node:ids(layout,"name"))if(vodText(node,fixture.title())){
            if(title!=null)return null;
            title=node;
        }
        var titleArea=vodArea(title,window,vod);
        if(titleArea==null||!title.isEnabled()||!under(title,layout,window))return null;

        var rows=new LinkedHashMap<String,AccessibilityNodeInfo>();
        for(String role:VOD_ROWS){
            var found=ids(layout,role);
            if(found.size()>1)return null;
            if(found.size()==1){
                var n=found.get(0);
                if(vodArea(n,window,vod)==null||!under(n,layout,window))return null;
                rows.put(role,n);
            }
        }
        var episode=rows.get("episode");var array=rows.get("array");
        var episodeArea=vodArea(episode,window,vod);var arrayArea=vodArea(array,window,vod);
        if(episodeArea==null||arrayArea==null)return null;

        var items=new ArrayList<VodItem>();
        int mask=0;
        for(var n:ids(episode,"text")){
            for(int i=0;i<VOD_EPISODES.length;i++)if(vodText(n,VOD_EPISODES[i])){
                var area=vodArea(n,window,episodeArea);
                if(area==null||!n.isEnabled()||!under(n,episode,window)||(mask&(1<<i))!=0)return null;
                items.add(new VodItem(n,area,i+1));
                mask|=1<<i;
            }
        }
        if(mask!=7)return null;
        items.sort(Comparator.comparingInt(item->item.area().left));
        for(int i=1;i<items.size();i++)if(items.get(i-1).area().right>items.get(i).area().left)return null;
        AccessibilityNodeInfo sort=null,direction=null;
        for(var n:ids(array,"text")){
            if(vodText(n,"Reverse")||vodText(n,"倒序")){
                if(sort!=null)return null;
                sort=n;
            }
            if(vodText(n,"←")||vodText(n,"→")){
                if(direction!=null)return null;
                direction=n;
            }
        }
        var sortArea=vodArea(sort,window,arrayArea);var directionArea=vodArea(direction,window,arrayArea);
        if(sortArea==null||directionArea==null||sortArea.right>directionArea.left||
                !sort.isEnabled()||!direction.isEnabled()||!under(sort,array,window)||!under(direction,array,window))return null;
        String arrow=vodText(direction,"←")?"L":"R";

        String focusWire="N";
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(focus!=null){
            if(!own(focus)||!focus.isFocused()||!focus.isEnabled()||focus.getWindowId()!=window||
                    !under(focus,root,window))return null;
            String role=null;
            for(var row:rows.entrySet())if(under(focus,row.getValue(),window)){
                if(role!=null)return null;
                role=row.getKey();
            }
            if(role!=null){
                var box=vodArea(focus,window,vodArea(rows.get(role),window,vod));
                if(box==null)return null;
                String code="O";
                if(focus.equals(sort))code="S";
                else if(focus.equals(direction))code=arrow;
                else if(role.equals("array")&&(PREFIX+"text").equals(focus.getViewIdResourceName())&&vodText(focus,"1-3"))code="G";
                else for(var item:items)if(focus.equals(item.node()))code="E"+item.episode();
                focusWire=role+","+code+","+vodCoords(box);
            }else if((PREFIX+"video").equals(focus.getViewIdResourceName())){
                var video=id(layout,"video");
                var box=vodArea(video,window,vod);
                if(video!=null&&focus.equals(video)&&box!=null&&under(video,layout,window)&&
                        !fills(viewport,box)&&box.bottom<=episodeArea.top)
                    focusWire="video,O,"+vodCoords(box);
            }
        }
        StringBuilder order=new StringBuilder(3);
        for(var item:items)order.append(item.episode());
        var shape=new ArrayList<Rect>(List.of(titleArea,episodeArea,arrayArea,sortArea,directionArea));
        for(var item:items)shape.add(item.area());
        StringJoiner shapeWire=new StringJoiner("/");
        for(var box:shape)shapeWire.add(vodCoords(box));
        String wire="VOD_DETAIL_READY;"+window+";"+order+";"+arrow+";"+focusWire+";"+shapeWire;
        return new VodRead(root,layout,title,List.copyOf(rows.values()),List.copyOf(items),sort,direction,focus,viewport,wire);
    }

    private boolean readVodDetail(UiAutomation ui,A04VodFixture.Spec fixture) throws InterruptedException {
        VodRead first=null;
        for(int tries=0;tries<8;tries++){
            Thread.sleep(125);
            var current=vodDetail(ui,fixture);
            if(first!=null){
                if(first.equals(current)){mark(fixture.prefix()+current.wire());return true;}
                mark("VOD_DETAIL_CHANGED");return false;
            }
            first=current;
        }
        mark("VOD_DETAIL_NOT_READY");return false;
    }

    private record CueFrame(int window,AccessibilityNodeInfo video,Rect bounds,CuePixels.Result state){
        boolean matches(CueFrame other){
            return window==other.window&&video.equals(other.video)&&bounds.equals(other.bounds);
        }
    }

    private static AccessibilityNodeInfo cueSurface(ForegroundWindow.Ready<AccessibilityNodeInfo> seen) {
        var root=seen.root();
        if(seen.id()<0||!fullscreenShape(root)||!ids(root,"control").isEmpty()||
                !ids(root,"recycler").isEmpty()||!ids(root,"channel").isEmpty())return null;
        var video=id(root,"video");
        return own(video)&&video.getWindowId()==seen.id()?video:null;
    }

    private CueFrame cueState(UiAutomation ui) {
        var first=foreground(ui);
        var video=cueSurface(first);
        if(video==null)return null;
        Rect bounds=new Rect();video.getBoundsInScreen(bounds);
        if(bounds.isEmpty()||bounds.left<0||bounds.top<0)return null;
        Bitmap screen=ui.takeScreenshot();
        if(screen==null)return null;
        try{
            var fresh=foreground(ui);
            var still=cueSurface(fresh);
            if(fresh.id()!=first.id()||still==null||!still.equals(video))return null;
            Rect latest=new Rect();still.getBoundsInScreen(latest);
            if(!bounds.equals(latest)||bounds.right>screen.getWidth()||bounds.bottom>screen.getHeight()||
                    screen.getWidth()>4096||screen.getHeight()>4096)return null;
            int w=Math.min(bounds.width(),bounds.height()*16/9),h=w*9/16;
            int left=bounds.left+(bounds.width()-w)/2,top=bounds.top+(bounds.height()-h)/2;
            Bitmap pixels=screen.getConfig()==Bitmap.Config.HARDWARE?screen.copy(Bitmap.Config.ARGB_8888,false):screen;
            if(pixels==null)return null;
            try{return new CueFrame(first.id(),video,bounds,
                    CuePixels.judge((x,y)->pixels.getPixel(left+x,top+y),w,h));}
            finally{if(pixels!=screen)pixels.recycle();}
        }finally{screen.recycle();}
    }

    private boolean cuePixels(UiAutomation ui) throws InterruptedException {
        boolean overlay="CUEOVERLAY".equals(mode);
        var want=overlay?CuePixels.Result.OVERLAY:CuePixels.Result.EMPTY;
        CueFrame held=null;
        int streak=0;
        for(int attempt=0;attempt<10;attempt++){
            Thread.sleep(175);
            var frame=cueState(ui);
            if(frame==null||frame.state()==CuePixels.Result.UNVERIFIED){streak=0;continue;}
            // Each screenshot already brackets the exact window and surface.
            // Two screenshots from different valid windows are not a proof.
            if(held!=null&&!held.matches(frame))break;
            held=frame;
            if(frame.state()==want){
                if(++streak==2){mark(overlay?"TRACK_CUE_OVERLAY":"TRACK_CUE_EMPTY");return true;}
            }else streak=0;
        }
        mark("TRACK_CUE_NOT_WITNESSED");return false;
    }

    private boolean selectProof(AccessibilityNodeInfo r) {
        boolean audio=mode.startsWith("A");
        if (trackSurface(r)!=(audio?TrackSurface.AUDIO:TrackSurface.TEXT)) return false;
        AccessibilityNodeInfo expected=row(r,audio?FRENCH:ENGLISH);
        if(expected==null||!expected.refresh()||!own(expected)||!expected.isEnabled())return false;
        if(audio) {
            AccessibilityNodeInfo opposite=row(r,ENGLISH);
            if(opposite==null||opposite.equals(expected)||!opposite.refresh()||!own(opposite))return false;
            if(mode.endsWith("CHECK"))return expected.isSelected()&&!opposite.isSelected();
            if(!opposite.isSelected()||expected.isSelected())return false;
        }else{
            if ("TCHECK".equals(mode)) return expected.isSelected();
            if ("TSELECT".equals(mode)) {
                if (expected.isSelected()) return false;
                return expected.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            }
            if (expected.getWindowId()!=r.getWindowId()) return false;
            if ("TOFF".equals(mode)) return !expected.isSelected();
            if ("TRESET".equals(mode)) {
                // Reset only the uniquely identified, currently enabled test track.
                if (!expected.isSelected()) return false;
            } else if (expected.isSelected()) {
                subtitleTerminal=true;  // No click; this is not selection evidence.
                mark("TRACK_SUBTITLE_PRESELECTED");
                return false;
            }
            subtitleTerminal=true;  // A declined click may not be repeated by the poller.
        }
        return expected.performAction(AccessibilityNodeInfo.ACTION_CLICK);
    }
    private static GuideRows.Box guideBox(AccessibilityNodeInfo node) {
        Rect r=new Rect();
        node.getBoundsInScreen(r);
        return new GuideRows.Box(r.left,r.top,r.right,r.bottom);
    }

    private record GuideChannel(AccessibilityNodeInfo pane,AccessibilityNodeInfo label,
                                AccessibilityNodeInfo focus,GuideRows.Box box) {}
    private record GuideList(GuideChannel row,String refusal) {}

    private static GuideList liveGuideList(AccessibilityNodeInfo root,int window,boolean second) {
        if(!own(root)||root.getWindowId()!=window||!fullscreenShape(root)||!ids(root,"control").isEmpty())
            return new GuideList(null,"SHAPE_UNAVAILABLE");
        var drawer=ids(root,"recycler");
        var channels=ids(root,"channel");
        var guides=ids(root,"epgData");
        if(drawer.isEmpty()&&channels.isEmpty()&&guides.isEmpty())return new GuideList(null,"DRAWER_ABSENT");
        if(drawer.size()!=1||channels.size()!=1||!guides.isEmpty()||!under(channels.get(0),drawer.get(0),window))
            return new GuideList(null,"SHAPE_UNAVAILABLE");
        var pane=channels.get(0);
        AccessibilityNodeInfo label=null;
        String expected=second?"Fixture1":"Fixture0";
        for(var n:ids(pane,"name")){
            if(n.getText()==null||!expected.contentEquals(n.getText()))continue;
            if(label!=null)return new GuideList(null,"STATION_UNWITNESSED");
            label=n;
        }
        if(!under(label,pane,window))return new GuideList(null,"STATION_UNWITNESSED");
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!under(focus,pane,window)||!focus.isFocused()||!focus.isEnabled()||!focus.isFocusable()||!focus.isClickable())
            return new GuideList(null,"FOCUS_UNWITNESSED");
        var box=guideBox(focus);
        if(!focus.equals(pane)&&under(label,focus,window)&&guideBox(pane).contains(box)&&box.contains(guideBox(label)))
            return new GuideList(new GuideChannel(pane,label,focus,box),null);
        return new GuideList(null,"FOCUS_UNWITNESSED");
    }

    private static Object liveGuideShape(AccessibilityNodeInfo root,int window,String mode,String[] reason) {
        if(!own(root)||root.getWindowId()!=window)return null;
        boolean specific="LG_SECOND_ROWS".equals(mode);
        if(!fullscreenShape(root)||!ids(root,"control").isEmpty()){
            if(specific)reason[0]="PLAYER_CONTEXT";
            return null;
        }
        var channels=ids(root,"channel");
        var guides=ids(root,"epgData");
        if("LG_PLAYER".equals(mode))
            return channels.isEmpty()&&guides.isEmpty()&&ids(root,"recycler").isEmpty()&&ids(root,"group").isEmpty()
                    ?guideBox(root):null;
        boolean replay="LR_PAST".equals(mode);
        boolean midnight="LG_MIDNIGHT_ROWS".equals(mode),second="LG_SECOND_ROWS".equals(mode);
        if((!replay&&!midnight&&!second&&!"LG_ROWS".equals(mode))||guides.size()!=1||!channels.isEmpty()){
            if(specific)reason[0]=!channels.isEmpty()?"CHANNEL_PANE":"PROGRAMME_PANE";
            return null;
        }
        var pane=guides.get(0);
        if(pane.getWindowId()!=window)return null;
        var titles=ids(pane,"title");
        var times=ids(pane,"time");
        if(titles.size()!=2||times.size()!=2){
            if(specific)reason[0]="ROW_NODE_COUNT";
            return null;
        }
        var rows=new ArrayList<GuideRows.GuideRow>();
        var owners=new HashSet<AccessibilityNodeInfo>();
        var archive=new ArrayList<ReplayGuide.Row>();
        var focus=replay?root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT):null;
        for(var title:titles){
            var row=title.getParent();
            for(int i=0;i<3&&own(row)&&!pane.equals(row)&&row.getWindowId()==window;i++,row=row.getParent()){
                var time=id(row,"time"); var only=id(row,"title");
                if(!own(time)||!title.equals(only)||time.getWindowId()!=window)continue;
                if(!owners.add(row))return null;
                rows.add(new GuideRows.GuideRow(title.getText()==null?null:title.getText().toString(),
                        time.getText()==null?null:time.getText().toString(),guideBox(row),guideBox(title),guideBox(time)));
                if(replay)archive.add(new ReplayGuide.Row(title.getText()==null?null:title.getText().toString(),
                    time.getText()==null?null:time.getText().toString(),guideBox(row),guideBox(title),guideBox(time),
                    focus!=null&&focus.equals(row)&&focus.isFocused(),row.isClickable()&&row.isFocusable(),row.isEnabled()));
                break;
            }
        }
        if(replay){
            archive.sort(Comparator.comparingInt(a->a.frame().y()));
            return ReplayGuide.pastFocused(guideBox(pane),archive)?List.copyOf(archive):null;
        }
        rows.sort(Comparator.comparingInt(r->r.row().y()));
        var bounds=guideBox(pane);
        boolean exact=midnight?GuideRows.midnight(bounds,rows):second?GuideRows.exactSecond(bounds,rows):GuideRows.exact(bounds,rows);
        if(second&&!exact)reason[0]=GuideRows.secondIssue(bounds,rows).name();
        return exact?List.copyOf(rows):null;
    }

    private boolean readLiveGuide(UiAutomation ui) throws InterruptedException {
        Object previous=null;
        boolean second="LG_SECOND_LIST".equals(mode),listMode=second||"LG_LIST".equals(mode);
        boolean secondRows="LG_SECOND_ROWS".equals(mode);
        String refusal=null,stableRefusal=null;
        int window=-1;
        for(int tick=0;tick<18;tick++){
            Thread.sleep(125);
            var observed=foreground(ui);
            if(window>=0&&observed.id()>=0&&window!=observed.id()){
                stableRefusal=null;break;
            }
            var list=listMode&&observed.id()>=0?liveGuideList(observed.root(),observed.id(),second):null;
            String[] shapeReason={null};
            var current=listMode?(list==null?null:list.row()):liveGuideShape(observed.root(),observed.id(),mode,shapeReason);
            if(previous!=null&&current!=null&&window==observed.id()&&previous.equals(current)){
                mark("LIVE_GUIDE_STATE_WITNESSED");return true;
            }
            var detail=secondRows?shapeReason[0]:list==null?null:list.refusal();
            stableRefusal=detail!=null&&window==observed.id()&&detail.equals(refusal)?detail:null;
            if(observed.id()>=0)window=observed.id();
            refusal=detail;
            previous=current;
        }
        mark(stableRefusal==null?"LIVE_GUIDE_STATE_NOT_WITNESSED":
                (secondRows?"LIVE_GUIDE_SECOND_":"LIVE_GUIDE_LIST_")+stableRefusal);
        return false;
    }

    private record BgTarget(int window,AccessibilityNodeInfo node,Rect crop) {}
    private static BgTarget bgTarget(UiAutomation ui) {
        var detail=vodDetail(ui);
        if(detail==null)return null; // The owned synthetic detail, not fullscreen/another title/overlay.
        var root=detail.root();
        var window=root.getWindowId();
        var video=id(detail.layout(),"video");
        var box=vodArea(video,window,detail.viewport());
        if(box==null||!under(video,detail.layout(),window)||box.width()<160||box.height()<90)return null;
        int width=Math.min(box.width(),box.height()*16/9),height=width*9/16;
        if(width<160||height<90)return null;
        int x=box.centerX()-width/2,y=box.centerY()-height/2;
        return new BgTarget(window,video,new Rect(x,y,x+width,y+height));
    }


    private record EngineSettingRead(int window, AccessibilityNodeInfo row,String engine) {}

    private static EngineSettingRead focusedSetting(UiAutomation ui,String key,String first,String second) {
        var owner=foreground(ui);var root=owner.root();int window=owner.id();
        if(!"ACTIVE_TARGET".equals(owner.status())||window<0||!own(root))return null;
        var row=id(root,key);var label=id(row,key+"Text");
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!own(row)||!own(label)||!own(focus)||row.getWindowId()!=window||label.getWindowId()!=window||
                !row.isEnabled()||!row.isClickable()||!row.isFocusable()||
                !focus.equals(row)||!focus.isFocused()||!under(label,row,window))return null;
        Rect inside=new Rect(),outer=new Rect();
        row.getBoundsInScreen(outer);label.getBoundsInScreen(inside);
        if(inside.isEmpty()||!outer.contains(inside)||label.getText()==null)return null;
        String answer=label.getText().toString();
        return (first.equals(answer)||second.equals(answer))?new EngineSettingRead(window,row,answer):null;
    }

    private boolean readEngineSetting(UiAutomation ui) throws InterruptedException {
        var first=focusedSetting(ui,"engine","EXO","MPV");
        Thread.sleep(125);
        if(first!=null&&first.equals(focusedSetting(ui,"engine","EXO","MPV"))){
            mark("ENGINE_SETTING_"+first.engine());return true;
        }
        mark("ENGINE_SETTING_NOT_WITNESSED");return false;
    }

    private record EmptyEditorRead(int window,AccessibilityNodeInfo editor) {}

    private static EmptyEditorRead emptyStorageEditor(UiAutomation ui) {
        var owner=foreground(ui);
        var root=owner.root();int w=owner.id();
        if(w<0||!own(root)||!"ACTIVE_TARGET".equals(owner.status()))return null;
        var editor=id(root,"text");var positive=id(root,"positive");var choose=id(root,"choose");
        if(!under(editor,root,w)||!under(positive,root,w)||!under(choose,root,w)||
                !editor.isEditable()||editor.isPassword()||!editor.isEnabled())return null;
        return StorageHint.empty(editor.isShowingHintText(),editor.getHintText(),editor.getText())
                ?new EmptyEditorRead(w,editor):null;
    }

    private boolean readEmptyStorageEditor(UiAutomation ui) throws InterruptedException {
        var before=emptyStorageEditor(ui);
        Thread.sleep(125);
        if(before!=null&&before.equals(emptyStorageEditor(ui))){
            mark("STORAGE_EMPTY_CONFIG_EDITOR");return true;
        }
        mark("STORAGE_EMPTY_CONFIG_UNWITNESSED");return false;
    }

    private boolean readRenderSetting(UiAutomation ui) throws InterruptedException {
        var first=focusedSetting(ui,"render","Surface","Texture");
        Thread.sleep(125);
        if(first!=null&&first.equals(focusedSetting(ui,"render","Surface","Texture"))){
            mark("Texture".equals(first.engine())?"RENDER_PREF_TEXTURE":"RENDER_PREF_SURFACE");return true;
        }
        mark("RENDER_PREF_NOT_WITNESSED");return false;
    }

    private boolean readPager(UiAutomation ui) throws InterruptedException {
        PagerSurface.Seen previous=null;
        for(int i=0;i<11;i++){
            var next=PagerSurface.read(ui);
            if(PagerSurface.stable(previous,next)){
                // Private bounded host-only receipt. Across short-lived UI
                // automation connections the host binds the real Activity by
                // WindowManager token; only intra-call stability uses this ID.
                mark("VOD_PAGER_FIXED;"+(next.header()?"H":"N")+";"+next.pagerTop()+";"+
                        next.first()+","+next.last()+","+next.itemPage()+","+next.itemNumber());
                return true;
            }
            previous=next;
            Thread.sleep(100);
        }
        mark("VOD_PAGER_NOT_READY");return false;
    }

    private boolean readPalette(UiAutomation ui) throws InterruptedException {
        var start=ownedVod(ui);
        if(start==null){mark("PALETTE_OWNER_UNWITNESSED");return false;}
        Thread.sleep(125);
        if(!start.equals(ownedVod(ui))){mark("PALETTE_OWNER_UNWITNESSED");return false;}
        // Private synthetic QA only. Never persist or send image pixels.
        Bitmap scratch=ui.takeScreenshot();
        if(scratch==null){mark("PALETTE_CAPTURE_UNAVAILABLE");return false;}
        try{
            if(!start.equals(ownedVod(ui))){mark("PALETTE_OWNER_UNWITNESSED");return false;}
            Rect r=new Rect(start.player());
            if(r.isEmpty()||r.left<0||r.top<0||r.right>scratch.getWidth()||r.bottom>scratch.getHeight()){
                mark("PALETTE_CAPTURE_UNAVAILABLE");return false;
            }
            int w=Math.min(r.width(),r.height()*16/9), h=Math.min(r.height(),r.width()*9/16);
            if(w<96||h<54){mark("PALETTE_CAPTURE_UNAVAILABLE");return false;}
            int l=r.centerX()-w/2,t=r.centerY()-h/2;
            java.util.function.IntBinaryOperator pixels=(x,y)->scratch.getPixel(l+x*w/160,t+y*h/90);
            String val=VisiblePalette.phase(pixels,160,90);
            if(!mode.equals(val)){
                if("PALETTE_EARLY".equals(val)||"PALETTE_LATE".equals(val))
                    mark("PALETTE_ALTERNATE_PHASE");
                else mark(VisiblePalette.refusalDetail(pixels,160,90));
                return false;
            }
            mark(val);return true;
        }finally{scratch.recycle();}
    }

    private record DecoderShape(int window,AccessibilityNodeInfo auto,AccessibilityNodeInfo hard,
                                AccessibilityNodeInfo ff,String selection) {}

    private static MpvDecoderPanel.Row decoderRow(AccessibilityNodeInfo node,int window) {
        if(!own(node)||node.getWindowId()!=window)return null;
        var title=id(node,"title");
        if(!under(title,node,window)||title.getText()==null||!guideBox(node).contains(guideBox(title)))return null;
        return new MpvDecoderPanel.Row(title.getText().toString(),node.isSelected(),true,
                                       node.isEnabled(),node.isFocusable(),node.isClickable());
    }

    private static DecoderShape decoderShape(UiAutomation ui) {
        var owner=foreground(ui);var root=owner.root();int window=owner.id();
        if(!own(root)||window<0||root.getWindowId()!=window||!ids(root,"tabGroup").isEmpty()||
                !ids(root,"tabAudio").isEmpty()||!ids(root,"software").isEmpty())return null;
        var a=id(root,"auto");var h=id(root,"hardware");var f=id(root,"ffmpeg");
        if(!under(a,root,window)||!under(h,root,window)||!under(f,root,window))return null;
        var group=a.getParent();
        if(a.equals(h)||a.equals(f)||h.equals(f)||!under(group,root,window)||
                !group.equals(h.getParent())||!group.equals(f.getParent()))return null;
        String selected=MpvDecoderPanel.selection(true,decoderRow(a,window),decoderRow(h,window),decoderRow(f,window));
        return selected==null?null:new DecoderShape(window,a,h,f,selected);
    }

    private static boolean sameDecoderOwner(DecoderShape a,DecoderShape b) {
        return a!=null&&b!=null&&a.window()==b.window()&&a.auto().equals(b.auto())&&
               a.hard().equals(b.hard())&&a.ff().equals(b.ff());
    }

    private static boolean injectDecoderKey(UiAutomation ui,int key) {
        long t=SystemClock.uptimeMillis();
        var down=new KeyEvent(t,t,KeyEvent.ACTION_DOWN,key,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
        boolean first=ui.injectInputEvent(down,true),
                second=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
        return first&&second;
    }

    private boolean prepareMpvHardware(UiAutomation ui,boolean readOnly) throws InterruptedException {
        var initial=ownedVod(ui);
        if(initial==null){mark("DECODER_START_SURFACE_UNWITNESSED");return false;}
        if(!openTrack(ui))return false;
        DecoderShape prior=null, bound=null;
        boolean askedFocus=false, clicked=false, back=false;
        for(int i=0;i<32;i++){
            Thread.sleep(125);
            var sample=decoderShape(ui);
            if(back){
                var video=ownedVod(ui);
                if(video!=null&&video.window()==initial.window()&&video.video().equals(initial.video())){
                    mark("MPV_HARDWARE_PREFERENCE_READBACK");return true;
                }
                continue;
            }
            if(!sameDecoderOwner(sample,prior)||sample==null||!sample.equals(prior)){
                if(bound!=null&&!sameDecoderOwner(sample,bound)){mark("DECODER_OWNER_CHANGED");return false;}
                prior=sample;continue;
            }
            if(bound==null)bound=sample;
            if(!sameDecoderOwner(sample,bound)){mark("DECODER_OWNER_CHANGED");return false;}
            var exact=decoderShape(ui);
            if(!sample.equals(exact)){mark("DECODER_OWNER_CHANGED");return false;}
            if(clicked||readOnly){
                if(!"HARDWARE".equals(exact.selection())){
                    if(readOnly){mark("DECODER_HARDWARE_NOT_WITNESSED");return false;}
                    continue;
                }
                back=injectDecoderKey(ui,KeyEvent.KEYCODE_BACK);
                if(!back){mark("DECODER_BACK_REFUSED");return false;}
                continue;
            }
            if(!"AUTO".equals(exact.selection())){mark("DECODER_START_NOT_AUTO");return false;}
            var focus=exact.hard();
            if(!focus.isFocused()){
                if(askedFocus)continue;
                if(!actionAvailable(focus,AccessibilityNodeInfo.ACTION_FOCUS)||!focus.performAction(AccessibilityNodeInfo.ACTION_FOCUS)){
                    mark("DECODER_HARDWARE_FOCUS_REFUSED");return false;
                }
                askedFocus=true;continue;
            }
            clicked=injectDecoderKey(ui,KeyEvent.KEYCODE_DPAD_CENTER);
            if(!clicked){mark("DECODER_CONFIRM_REFUSED");return false;}
        }
        mark("DECODER_HARDWARE_NOT_WITNESSED");return false;
    }

    private static CommentTint.Detail commentTint(UiAutomation ui,OwnedFullscreen owner) {
        if(owner==null||!owner.equals(ownedVod(ui)))return CommentTint.Detail.UNWITNESSED;
        var raw=ui.takeScreenshot();
        if(raw==null)return CommentTint.Detail.UNWITNESSED;
        try{
            if(!owner.equals(ownedVod(ui)))return CommentTint.Detail.UNWITNESSED;
            Rect box=new Rect(owner.player());
            int w=Math.min(box.width(),box.height()*16/9), h=w*9/16;
            if(w<320||h<180||box.left<0||box.top<0||box.right>raw.getWidth()||
                    box.bottom>raw.getHeight()||raw.getWidth()>4096||raw.getHeight()>4096)return CommentTint.Detail.UNWITNESSED;
            Bitmap pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
            if(pic==null)return CommentTint.Detail.UNWITNESSED;
            try{
                int l=box.centerX()-w/2,t=box.centerY()-h/2;
                // Use only the top 29% of the owned gray video to observe the
                // two authored, fixed-position synthetic colours.
                var state=CommentTint.detail((x,y)->pic.getPixel(l+(x*w)/CommentTint.W,t+(y*h)/180),
                                           CommentTint.W,CommentTint.H);
                return owner.equals(ownedVod(ui))?state:CommentTint.Detail.UNWITNESSED;
            }finally{if(pic!=raw)pic.recycle();}
        }finally{raw.recycle();}
    }

    private boolean readCommentTint(UiAutomation ui,boolean detailed) throws InterruptedException {
        var owner=ownedVod(ui);
        var first=commentTint(ui,owner);
        Thread.sleep(125);
        var second=commentTint(ui,owner);
        if(detailed){
            if(first==second&&second!=CommentTint.Detail.UNWITNESSED){
                mark("COMMENT_TINT_DETAIL_"+second.name());
                return true;
            }
            mark("COMMENT_TINT_DETAIL_UNWITNESSED");
            return false;
        }
        var before=CommentTint.legacy(first);
        var after=CommentTint.legacy(second);
        if(before==after&&after!=CommentTint.Kind.UNWITNESSED){
            mark("COMMENT_TINT_"+after.name());
            return true;
        }
        mark("COMMENT_TINT_UNWITNESSED");
        return false;
    }

    private boolean readFrameDiagnosis(UiAutomation ui) throws InterruptedException {
        var anchor=ownedVod(ui);
        if(anchor==null){mark(GridDiagnostic.UNKNOWN);return false;}
        Thread.sleep(125);
        if(!anchor.equals(ownedVod(ui))){mark(GridDiagnostic.UNKNOWN);return false;}
        Bitmap raw=ui.takeScreenshot();
        if(raw==null){mark(GridDiagnostic.UNKNOWN);return false;}
        try{
            if(!anchor.equals(ownedVod(ui))){mark(GridDiagnostic.UNKNOWN);return false;}
            Rect box=new Rect(anchor.player());
            if(raw.getWidth()>4096||raw.getHeight()>4096||box.left<0||box.top<0||
                    box.right>raw.getWidth()||box.bottom>raw.getHeight()||box.width()<160||box.height()<90){
                mark(GridDiagnostic.UNKNOWN);return false;
            }
            int w=Math.min(box.width(),box.height()*16/9),h=w*9/16;
            if(w<160||h<90){mark(GridDiagnostic.UNKNOWN);return false;}
            int l=box.centerX()-w/2,t=box.centerY()-h/2;
            Bitmap pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
            if(pic==null){mark(GridDiagnostic.UNKNOWN);return false;}
            try{
                String expected="GRID_DIAG_EARLY".equals(mode)?FrameGrid.FIRST:FrameGrid.SECOND;
                String receipt=GridDiagnostic.observe((x,y)->pic.getPixel(l+(2*x+1)*w/320,t+(2*y+1)*h/180),expected);
                if(!anchor.equals(ownedVod(ui))){mark(GridDiagnostic.UNKNOWN);return false;}
                mark(receipt);
                return !GridDiagnostic.UNKNOWN.equals(receipt);  // Classification, not media success.
            }finally{if(pic!=raw)pic.recycle();}
        }finally{raw.recycle();}
    }

    private record LocalFrame(int window,AccessibilityNodeInfo root,AccessibilityNodeInfo video,Rect box) {}
    private static LocalFrame localFrame(UiAutomation ui) {
        var win=foreground(ui);
        var root=win.root();
        int window=win.id();
        if(!"ACTIVE_TARGET".equals(win.status())||window<0||
                liveGuideShape(root,window,"LG_PLAYER",new String[1])==null)return null;
        var video=id(root,"video");
        var widget=id(root,"widget");
        if(!own(video)||(own(widget)&&!under(widget,video,window)))return null;
        Rect b=new Rect(),viewport=new Rect();
        video.getBoundsInScreen(b);root.getBoundsInScreen(viewport);
        if(!fills(viewport,b))return null;
        for(var w:ui.getWindows()){
            if(w.getId()==window)continue;
            if(w.getType()==AccessibilityWindowInfo.TYPE_APPLICATION&&(w.isActive()||w.isFocused()))return null;
        }
        return new LocalFrame(window,root,video,b);
    }

    private record LocalError(LocalFrame frame,AccessibilityNodeInfo error,AccessibilityNodeInfo text,String value) {}
    private static LocalError localEmptyError(UiAutomation ui) {
        var frame=localFrame(ui);
        if(frame==null)return null;
        var error=id(frame.video(),"error");
        var message=id(error,"text");
        if(!own(error)||!own(message)||!under(error,frame.video(),frame.window())||
                 !under(message,error,frame.window())||message.getText()==null)return null;
        String value=message.getText().toString();
        if(!Set.of("Container Unsupported","Container Malformed","IO Unspecified","Read Position Out Of Range").contains(value))
            return null;
        Rect panel=new Rect(),label=new Rect();error.getBoundsInScreen(panel);message.getBoundsInScreen(label);
        return panel.isEmpty()||label.isEmpty()||!frame.box().contains(panel)||!panel.contains(label)?
                null:new LocalError(frame,error,message,value);
    }

    private boolean localEmptyReady(LocalError error,boolean exit) {
        return error!=null&&(!exit||(ids(error.frame().root(),"bottom").isEmpty()&&
                ids(error.frame().root(),"digital").isEmpty()));
    }

    private boolean localEmptyProof(UiAutomation ui,boolean exit) throws InterruptedException {
        var first=localEmptyError(ui);
        if(!localEmptyReady(first,exit))return false;
        Thread.sleep(160);
        var again=localEmptyError(ui);
        if(!localEmptyReady(again,exit)||!first.equals(again))return false;
        mark(mode);return true; // emit only one allowed finite proof, never raw error/path
    }

    private boolean localGrid(UiAutomation ui,boolean early) throws InterruptedException {
        var anchor=localFrame(ui);
        if(anchor==null)return false;
        Thread.sleep(150);
        if(!anchor.equals(localFrame(ui)))return false;
        Bitmap raw=ui.takeScreenshot();
        if(raw==null)return false;
        try {
            if(!anchor.equals(localFrame(ui)))return false;
            Rect box=anchor.box();
            if(raw.getWidth()>4096||raw.getHeight()>4096||box.left<0||box.top<0||
                    box.right>raw.getWidth()||box.bottom>raw.getHeight())return false;
            int w=Math.min(box.width(),box.height()*16/9),h=w*9/16;
            if(w<160||h<90)return false;
            int l=box.centerX()-w/2,t=box.centerY()-h/2;
            Bitmap pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
            if(pic==null)return false;
            try {
                String phase=FrameGrid.phase((x,y)->pic.getPixel(l+(2*x+1)*w/320,
                                            t+(2*y+1)*h/180),160,90);
                if(!(early?FrameGrid.FIRST:FrameGrid.SECOND).equals(phase)||!anchor.equals(localFrame(ui)))
                    return false;
                mark(mode);return true;
            } finally {if(pic!=raw)pic.recycle();}
        } finally {raw.recycle();}
    }

    private boolean readFrameGrid(UiAutomation ui) throws InterruptedException {
        var anchor=ownedVod(ui);
        if(anchor==null){mark("GRID_OWNER_UNWITNESSED");return false;}
        Thread.sleep(125);
        if(!anchor.equals(ownedVod(ui))){mark("GRID_OWNER_UNWITNESSED");return false;}
        Bitmap raw=ui.takeScreenshot();
        if(raw==null){mark("GRID_CAPTURE_UNAVAILABLE");return false;}
        try{
            if(!anchor.equals(ownedVod(ui))){mark("GRID_OWNER_UNWITNESSED");return false;}
            Rect box=new Rect(anchor.player());
            if(raw.getWidth()>4096||raw.getHeight()>4096||box.left<0||box.top<0||box.right>raw.getWidth()||
                    box.bottom>raw.getHeight()||box.width()<96||box.height()<54){
                mark("GRID_CAPTURE_UNAVAILABLE");return false;
            }
            // Read only the same owned 16:9 player region as the prior
            // test. Do not broaden the crop after a mismatch.
            int w=Math.min(box.width(),box.height()*16/9),h=Math.min(box.height(),box.width()*9/16);
            if(w<96||h<54){mark("GRID_CAPTURE_UNAVAILABLE");return false;}
            int l=box.centerX()-w/2,t=box.centerY()-h/2;
            Bitmap pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
            if(pic==null){mark("GRID_CAPTURE_UNAVAILABLE");return false;}
            try{
                String phase=FrameGrid.phase((x,y)->pic.getPixel(l+x*w/160,t+y*h/90),160,90);
                if(!anchor.equals(ownedVod(ui))){mark("GRID_OWNER_UNWITNESSED");return false;}
                if(!mode.equals(phase)){
                    mark(FrameGrid.NONE.equals(phase)?FrameGrid.NONE:"GRID_ALTERNATE_PHASE");return false;
                }
                mark(phase);return true;
            }finally{if(pic!=raw)pic.recycle();}
        }finally{raw.recycle();}
    }

    private boolean bgClock(UiAutomation ui) throws InterruptedException {
        BgTarget bound=null;
        StringJoiner samples=new StringJoiner("/","BG_CLOCK_PRIVATE;","");
        long until=SystemClock.elapsedRealtime()+3500;
        int count=0;
        for(int i=0;i<14&&count<9&&SystemClock.elapsedRealtime()<until;i++){
            var target=bgTarget(ui);
            if(target==null){if(bound!=null)return false;}
            else{
                if(bound!=null&&!bound.equals(target))return false;
                bound=target;
                long at=SystemClock.elapsedRealtime();
                Bitmap raw=ui.takeScreenshot();
                long seen=SystemClock.elapsedRealtime();
                if(raw==null)return false;
                try{
                    if(!target.equals(bgTarget(ui)))return false;
                    var b=target.crop();
                    if(raw.getWidth()>4096||raw.getHeight()>4096||b.left<0||b.top<0||
                            b.right>raw.getWidth()||b.bottom>raw.getHeight())return false;
                    Bitmap pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
                    if(pic==null)return false;
                    try{
                        int tick=BgClock.decode((x,y)->pic.getPixel(b.left+(2*x+1)*b.width()/320,
                                b.top+(2*y+1)*b.height()/180));
                        if(tick>=0&&seen-at<=120){samples.add(at+","+seen+","+tick);count++;}
                    }finally{if(pic!=raw)pic.recycle();}
                }finally{raw.recycle();}
            }
            if(i<13&&count<9)Thread.sleep(200);
        }
        if(count<3)return false;
        mark(samples.toString());return true; // Private pipe; host publishes only a finite interpretation.
    }

    private boolean speedClock(UiAutomation ui) throws InterruptedException {
        OwnedFullscreen bound=null;
        StringJoiner samples=new StringJoiner("/","SPEED_CLOCK_PRIVATE;","");
        final long start=SystemClock.elapsedRealtime();
        int count=0;
        for(int i=0;i<35&&count<7;i++){
            if(SystemClock.elapsedRealtime()-start>=6600)break;
            var target=ownedVod(ui);  // No screenshots of visible menus or other windows.
            if(target==null){if(bound!=null)return false;Thread.sleep(125);continue;}
            if(bound!=null&&!bound.equals(target))return false;
            bound=target;
            long pre=SystemClock.elapsedRealtime();
            var raw=ui.takeScreenshot();
            long post=SystemClock.elapsedRealtime();
            if(raw==null)return false;
            try{
                if(!bound.equals(ownedVod(ui)))return false;
                var box=bound.player();
                if(raw.getWidth()>4096||raw.getHeight()>4096||box.left<0||box.top<0||
                        box.right>raw.getWidth()||box.bottom>raw.getHeight())return false;
                int w=Math.min(box.width(),box.height()*16/9),h=w*9/16;
                if(w<160||h<90)return false;
                int l=box.centerX()-w/2,t=box.centerY()-h/2;
                var pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
                if(pic==null)return false;
                try{
                    int tick=BgClock.decode((x,y)->pic.getPixel(l+(2*x+1)*w/320,t+(2*y+1)*h/180));
                    if(tick>=0&&post-pre<=120){samples.add(pre+","+post+","+tick);count++;}
                }finally{if(pic!=raw)pic.recycle();}
            }finally{raw.recycle();}
            if(count>=5&&SystemClock.elapsedRealtime()-start>=6250)break;
            if(count<7)Thread.sleep(350);
        }
        if(count<5)return false;
        mark(samples.toString());return true; // Numeric private pipe only; no image or UI data leave device.
    }

    private boolean p10Clock(UiAutomation ui) throws InterruptedException {
        OwnedFullscreen bound=null;
        StringJoiner frames=new StringJoiner("/","P10_CLOCK_PRIVATE;","");
        long stop=SystemClock.elapsedRealtime()+3300;
        int count=0;
        for(int i=0;i<15&&count<7&&SystemClock.elapsedRealtime()<stop;i++){
            var target=ownedVod(ui);
            if(target==null){if(bound!=null)return false;Thread.sleep(125);continue;}
            if(bound!=null&&!bound.equals(target))return false;
            bound=target;
            long before=SystemClock.elapsedRealtime();
            Bitmap raw=ui.takeScreenshot();
            long after=SystemClock.elapsedRealtime();
            if(raw==null)return false;
            try{
                if(!bound.equals(ownedVod(ui)))return false;
                var b=bound.player();
                if(raw.getWidth()>4096||raw.getHeight()>4096||b.left<0||b.top<0||
                    b.right>raw.getWidth()||b.bottom>raw.getHeight())return false;
                int w=Math.min(b.width(),b.height()*16/9),h=w*9/16;
                if(w<160||h<90)return false;
                int x=b.centerX()-w/2,y=b.centerY()-h/2;
                Bitmap pic=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
                if(pic==null)return false;
                try{
                    int tick=BgClock.p10((cx,cy)->pic.getPixel(x+(2*cx+1)*w/320,y+(2*cy+1)*h/180));
                    if(tick>=0&&after-before<=120){frames.add(before+","+after+","+tick);count++;}
                }finally{if(pic!=raw)pic.recycle();}
            }finally{raw.recycle();}
            if(count<7)Thread.sleep(230);
        }
        if(count<5)return false;
        // Only a bounded numeric fixture clock crosses the process pipe.
        // No screenshot or tree is retained, written or transferred.
        mark(frames.toString());return true;
    }

    private static final Set<String> KEEP_MODES=Set.of("KP_ADD","KP_REMOVE","KP_HOME_OPEN","KP_CARD_PRESENT","KP_CARD_OPEN","KP_EMPTY");
    private static final String KEEP_SERIES="Atlas Series 593", KEEP_SOURCE="Atlas TV Source";
    private static final Set<String> KEEP_SAVED=Set.of("Keep, saved","收藏，已收藏");
    private static final Set<String> KEEP_UNSAVED=Set.of("Keep, not saved","收藏，未收藏");
    private static final Set<String> KEEP_BUTTON=Set.of("Keep","收藏");
    private static final Set<String> KEEP_EMPTY=Set.of("Nothing here 👀","這裡什麼都沒有 👀","这里什麽都没有 👀");

    private static boolean label(AccessibilityNodeInfo node,Set<String> names) {
        return own(node)&&node.isEnabled()&&node.getText()!=null&&names.contains(node.getText().toString());
    }

    private static AccessibilityNodeInfo keepNode(AccessibilityNodeInfo root,int window,String mode,boolean after) {
        if(!own(root)||root.getWindowId()!=window)return null;
        if("KP_ADD".equals(mode)||"KP_REMOVE".equals(mode)){
            var title=id(root,"name");var control=id(root,"keep");
            if(!label(title,Set.of(KEEP_SERIES))||!label(control,KEEP_BUTTON)||!control.isClickable()||
                    control.getWindowId()!=window||title.getWindowId()!=window||control.getContentDescription()==null)return null;
            var desired=("KP_ADD".equals(mode)==after)?KEEP_SAVED:KEEP_UNSAVED;
            return desired.contains(control.getContentDescription().toString())?control:null;
        }
        var grid=id(root,"recycler");
        if("KP_EMPTY".equals(mode)){
            var empty=id(root,"text");
            return ids(root,"recycler").isEmpty()&&label(empty,KEEP_EMPTY)&&empty.getWindowId()==window?empty:null;
        }
        if(!own(grid)||grid.getWindowId()!=window)return null;
        if("KP_HOME_OPEN".equals(mode)){
            var title=id(root,"title");
            if(!label(title,Set.of(KEEP_SOURCE))||title.getWindowId()!=window)return null;
            AccessibilityNodeInfo exact=null;
            for(var hit:ids(grid,"text"))if(label(hit,KEEP_BUTTON)){
                if(exact!=null)return null;
                exact=hit;
            }
            if(exact==null)return null;
            AccessibilityNodeInfo target=null;
            for(int i=0;i<7&&own(exact)&&!grid.equals(exact)&&exact.getWindowId()==window;i++,exact=exact.getParent()){
                if(target==null&&exact.isEnabled()&&exact.isClickable()&&exact.isFocusable())target=exact;
                var klass=exact.getClassName();
                if("com.fongmi.android.tv:id/row_content".contentEquals(
                        exact.getViewIdResourceName()==null?"":exact.getViewIdResourceName())||
                        (klass!=null&&"androidx.leanback.widget.HorizontalGridView".contentEquals(klass)))
                    return target!=null&&guideBox(exact).contains(guideBox(target))?target:null;
            }
            return null;
        }
        final var name=id(grid,"name");
        if(!label(name,Set.of(KEEP_SERIES))||name.getWindowId()!=window)return null;
        var row=name.getParent();
        for(int i=0;i<6&&own(row)&&!grid.equals(row)&&row.getWindowId()==window;i++,row=row.getParent()){
            final var site=id(row,"site");
            if(label(site,Set.of(KEEP_SOURCE))&&site.getWindowId()==window&&row.isEnabled()&&
                    row.isClickable()&&row.isFocusable()&&ids(row,"delete").isEmpty()&&
                    guideBox(row).contains(guideBox(name))&&guideBox(row).contains(guideBox(site)))return row;
        }
        return null;
    }

    private boolean keepRead(UiAutomation ui) throws InterruptedException {
        var change="KP_ADD".equals(mode)||"KP_REMOVE".equals(mode);
        var action=change||"KP_HOME_OPEN".equals(mode)||"KP_CARD_OPEN".equals(mode);
        AccessibilityNodeInfo held=null;int owner=-1;
        for(int i=0;i<22;i++){
            Thread.sleep(125);
            var f=foreground(ui);
            var selected=keepNode(f.root(),f.id(),mode,false);
            if(held!=null&&owner!=f.id()){mark("KEEP_STATE_WINDOW_CHANGED");return false;}
            if(selected!=null&&selected.equals(held)&&selected.refresh()&&own(selected)){
                var settled=foreground(ui);
                var exact=keepNode(settled.root(),settled.id(),mode,false);
                if(!selected.equals(exact)||settled.id()!=f.id()){mark("KEEP_STATE_WINDOW_CHANGED");return false;}
                if(action&&!exact.performAction(AccessibilityNodeInfo.ACTION_CLICK)){
                    mark("KEEP_STATE_ACTION_REFUSED");return false;
                }
                if(change){
                    boolean changed=false;
                    for(int t=0;t<16;t++){
                        Thread.sleep(125);
                        var later=foreground(ui);
                        if(later.id()!=owner){mark("KEEP_STATE_WINDOW_CHANGED");return false;}
                        var after=keepNode(later.root(),owner,mode,true);
                        if(after!=null&&after.equals(exact)&&after.refresh()&&own(after)){
                            if(changed){mark("KEEP_STATE_WITNESSED");return true;}
                            changed=true;
                        }else changed=false;
                    }
                    mark("KEEP_STATE_NOT_WITNESSED");return false;
                }
                mark("KEEP_STATE_WITNESSED");return true;
            }
            held=selected;owner=f.id();
        }
        mark("KEEP_STATE_NOT_WITNESSED");return false;
    }

    private record LineRemoteOwner(int window,AccessibilityNodeInfo root) {}
    private record LineRemoteFocus(LineRemoteOwner owner,AccessibilityNodeInfo input) {}

    private static LineRemoteOwner lineRemoteOwner(UiAutomation ui) {
        var root=ui.getRootInActiveWindow();
        if(!own(root)||root.getWindowId()<0)return null;
        var windows=ui.getWindows();
        if(windows.isEmpty()||windows.size()>24)return null;
        AccessibilityWindowInfo target=null;
        for(var win:windows){
            if(win.getId()==root.getWindowId()){
                if(target!=null||win.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION||
                        !win.isActive()||!win.isFocused()||!root.equals(win.getRoot()))return null;
                target=win;
            }else if(win.isActive()||win.isFocused())return null;
        }
        if(target==null)return null;
        Rect screen=new Rect();target.getBoundsInScreen(screen);
        if(screen.isEmpty())return null;
        for(var win:windows)if(win.getId()!=target.getId()&&win.getLayer()>=target.getLayer()&&
                win.getType()==AccessibilityWindowInfo.TYPE_APPLICATION){
            Rect area=new Rect();win.getBoundsInScreen(area);
            if(Rect.intersects(screen,area))return null;
        }
        return new LineRemoteOwner(target.getId(),root);
    }

    private static boolean noLineInputFocus(LineRemoteOwner owner) {
        // A missing findFocus() is not enough if the window tree contradicts
        // it or cannot be read. Do not guess Android's touch mode.
        var pending=new ArrayDeque<AccessibilityNodeInfo>();
        var visited=new HashSet<AccessibilityNodeInfo>();
        pending.add(owner.root());
        while(!pending.isEmpty()){
            var n=pending.remove();
            if(n.isFocused()||n.getWindowId()!=owner.window()||!visited.add(n)||visited.size()>320)return false;
            if(!n.isVisibleToUser())continue;
            if(!own(n)||n.getChildCount()>100)return false;
            for(int i=0;i<n.getChildCount();i++){
                var child=n.getChild(i);
                if(child==null||pending.size()+visited.size()>=320)return false;
                pending.add(child);
            }
        }
        return true;
    }

    private static LineRemoteFocus lineRemoteFocus(UiAutomation ui,LineRemoteOwner held) {
        var owner=lineRemoteOwner(ui);
        if(owner==null||held!=null&&!owner.equals(held)||!liveExitClear(owner.root(),owner.window()))return null;
        var focus=owner.root().findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(focus==null){
            return noLineInputFocus(owner)?new LineRemoteFocus(owner,null):null;
        }
        var video=id(owner.root(),"video");
        if(!under(focus,video,owner.window())||!focus.isFocused()||!focus.isEnabled()||
                !focus.isFocusable()||!guideBox(video).contains(guideBox(focus)))return null;
        return new LineRemoteFocus(owner,focus);
    }

    private static boolean lineRemoteGesture(UiAutomation ui,boolean tab) {
        long now=SystemClock.uptimeMillis();
        var down=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,tab?KeyEvent.KEYCODE_TAB:KeyEvent.KEYCODE_DPAD_CENTER,
                0,0,-1,0,0,tab?InputDevice.SOURCE_KEYBOARD:InputDevice.SOURCE_DPAD);
        boolean first=false,repeated=tab,up;
        try{
            first=ui.injectInputEvent(down,true);
            if(first&&!tab)repeated=ui.injectInputEvent(KeyEvent.changeTimeRepeat(down,now,1,KeyEvent.FLAG_LONG_PRESS),true);
        }finally{
            // A partial DOWN attempt must also be released; never retry it.
            up=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
        }
        return first&&repeated&&up;
    }

    private boolean remoteLine(UiAutomation ui,boolean select) throws InterruptedException {
        final long cut=SystemClock.uptimeMillis()+7400;
        LineRemoteOwner owner=null;
        LineRemoteFocus prior=null;
        boolean tabbed=false,sawFocus=false;
        for(int round=0;round<22&&SystemClock.uptimeMillis()<cut;round++){
            Thread.sleep(125);
            var view=lineRemoteFocus(ui,owner);
            if(view==null){mark("LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");return false;}
            owner=view.owner();
            if(view.input()!=null){
                if(sawFocus&&prior!=null&&!view.equals(prior)){
                    mark("LIVE_LINE_REMOTE_FOCUS_CHANGED");return false;
                }
                sawFocus=true;
            }else if(sawFocus){mark("LIVE_LINE_REMOTE_FOCUS_CHANGED");return false;}
            if(!view.equals(prior)){prior=view;continue;}
            if(view.input()==null&&tabbed)continue;
            var exact=lineRemoteFocus(ui,owner);
            if(!view.equals(exact)||SystemClock.uptimeMillis()>=cut){
                mark("LIVE_LINE_REMOTE_FOCUS_CHANGED");return false;
            }
            if(view.input()==null){
                if(!lineRemoteGesture(ui,true)){mark("LIVE_LINE_REMOTE_TAB_REFUSED");return false;}
                tabbed=true;
                prior=null;
                continue;
            }
            if(!lineRemoteGesture(ui,false)){mark("LIVE_LINE_REMOTE_LONG_OK_REFUSED");return false;}
            // Observe the chosen control immediately in the same UiAutomation
            // connection, before the ordinary 5s auto-hide can win a second
            // instrumentation startup. This does not count the long OK as a switch.
            return liveLineDpad(ui,select,false,owner,cut);
        }
        mark("LIVE_LINE_REMOTE_FOCUS_UNWITNESSED");return false;
    }

    private void mark(String label) {
        Bundle b=new Bundle();b.putString("probe",label);sendStatus(1,b);
    }
    public void onStart() {
        boolean done=false;
        boolean closing="ACLOSE".equals(mode)||"TCLOSE".equals(mode);
        boolean cue="CUEEMPTY".equals(mode)||"CUEOVERLAY".equals(mode);
        boolean live="LNAV".equals(mode);
        boolean liveExit="LIVE_EXIT_READY".equals(mode);
        boolean lineRemote="LIVE_LINE_SELECT_REMOTE".equals(mode)||"LIVE_LINE_READ_REMOTE".equals(mode);
        boolean ownedFullscreen="OWNED_FULLSCREEN".equals(mode);
        A04VodFixture.Spec fixture=A04VodFixture.exact(mode);
        boolean vodDetail=fixture!=null;
        boolean redrawRows=RedrawRows.MODE.equals(mode);
        boolean engine=mode!=null&&EngineRemote.MODES.contains(mode);
        boolean p10Engine="P10_OPEN_ENGINE".equals(mode);
        boolean queue="QUEUE_NEXT".equals(mode)||"QUEUE_PREV".equals(mode);
        boolean palette="PALETTE_EARLY".equals(mode)||"PALETTE_LATE".equals(mode);
        boolean pager="VOD_PAGER".equals(mode);
        boolean engineSettingMode="ENGINE_SETTING".equals(mode);
        boolean gridPhase=FrameGrid.FIRST.equals(mode)||FrameGrid.SECOND.equals(mode);
        boolean keep=KEEP_MODES.contains(mode==null?"":mode);
        boolean guide=Set.of("LG_PLAYER","LG_LIST","LG_ROWS","LG_MIDNIGHT_ROWS","LG_SECOND_LIST","LG_SECOND_ROWS","LR_PAST").contains(mode==null?"":mode);
        try{
            must(Build.VERSION.SDK_INT==30&&mode!=null&&MODES.contains(mode));
            UiAutomation ui=getUiAutomation();
            AccessibilityServiceInfo svc=ui.getServiceInfo();
            svc.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS|AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS|
                    AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
            ui.setServiceInfo(svc);
            if(closing)done=closeTrack(ui);
            else if(cue)done=cuePixels(ui);
            else if(live)done=liveNavigation(ui);
            else if(liveExit)done=liveExitRead(ui);
            else if("LIVE_LINE_SELECT".equals(mode)||"LIVE_LINE_READ".equals(mode))done=liveLine(ui,"LIVE_LINE_SELECT".equals(mode));
            else if("LIVE_LINE_SELECT_DPAD".equals(mode)||"LIVE_LINE_READ_DPAD".equals(mode))
                done=liveLineDpad(ui,"LIVE_LINE_SELECT_DPAD".equals(mode));
            else if(lineRemote)done=remoteLine(ui,"LIVE_LINE_SELECT_REMOTE".equals(mode));
            else if("LIVE_LINE_SELECT_OPEN".equals(mode)||"LIVE_LINE_READ_OPEN".equals(mode))
                done=liveLineDpad(ui,"LIVE_LINE_SELECT_OPEN".equals(mode),false);
            else if(ownedFullscreen)done=readOwnedFullscreen(ui);
            else if("OFFSET_READ_ONLY".equals(mode)) {
                String snapshot=OffsetUi.stable(ui);
                mark(snapshot);
                done=snapshot.startsWith(OffsetUi.READY);
            }
            else if(ManualV10Mode.exact(mode)!=null) {
                String signal=ManualV10Mode.android(mode,ui,()->ownedVod(ui)!=null);
                mark(signal);
                done=signal.equals(ManualV10Mode.expected(mode));
            }
            else if(vodDetail)done=readVodDetail(ui,fixture);
            else if(redrawRows){
                var signal=RedrawRows.read(ui);
                mark(signal);
                done=signal.startsWith(RedrawRows.PREFIX);
            }
            else if("BG_CLOCK".equals(mode))done=bgClock(ui);
            else if("SPEED_CLOCK".equals(mode))done=speedClock(ui);
            else if("P10_CLOCK".equals(mode))done=p10Clock(ui);
            else if("NUMERIC_12".equals(mode)){
                var trial=NumericRemote.android(ui);
                done="TV_NUMERIC_INPUT_WITNESSED".equals(trial.status());
                if(done)mark("TV_NUMERIC_PRIVATE;"+trial.firstDown()+","+trial.okUpSent()+","+trial.okAck());
            }
            else if(guide)done=readLiveGuide(ui);
            else if(keep)done=keepRead(ui);
            else if("SPEED_TOGGLE".equals(mode))done=openTrack(ui);
            else if(palette)done=readPalette(ui);
            else if("A07_LOCAL_EMPTY_EXIT_READY".equals(mode)||"A07_LOCAL_EMPTY_FILE_ERROR".equals(mode))
                done=localEmptyProof(ui,"A07_LOCAL_EMPTY_EXIT_READY".equals(mode));
            else if("A07_LOCAL_GRID_EARLY".equals(mode)||"A07_LOCAL_GRID_LATE".equals(mode))
                done=localGrid(ui,"A07_LOCAL_GRID_EARLY".equals(mode));
            else if(gridPhase)done=readFrameGrid(ui);
            else if("GRID_DIAG_EARLY".equals(mode)||"GRID_DIAG_LATE".equals(mode))done=readFrameDiagnosis(ui);
            else if("COMMENT_TINT".equals(mode)||"COMMENT_TINT_DETAIL".equals(mode))
                done=readCommentTint(ui,"COMMENT_TINT_DETAIL".equals(mode));
            else if("MPV_HARDWARE_PREPARE".equals(mode)||"MPV_HARDWARE_READ".equals(mode))
                done=prepareMpvHardware(ui,"MPV_HARDWARE_READ".equals(mode));
            else if("AV1_CAPS".equals(mode)){
                String advertised=Av1Advertised.read();
                mark(advertised);
                done=!Av1Advertised.UNKNOWN.equals(advertised);
            }
            else if(pager)done=readPager(ui);
            else if(engineSettingMode)done=readEngineSetting(ui);
            else if("RENDER_SETTING".equals(mode))done=readRenderSetting(ui);
            else if("STORAGE_EMPTY_EDITOR".equals(mode))done=readEmptyStorageEditor(ui);
            else if("REPEAT_ARM".equals(mode)){
                var reply=RepeatAndroid.run(ui);
                mark(reply.name());
                done=reply==RepeatAction.Result.REPEAT_SELECTED_READBACK;
            }
            else if(queue){
                String receipt=EngineRemote.androidQueue(ui,mode);
                mark(receipt);
                done="QUEUE_KEY_SENT".equals(receipt);
            }
            else if(p10Engine){
                String receipt=EngineRemote.openP10(ui);
                mark(receipt);
                done=EngineRemote.P10_READY.equals(receipt);
            }
            else if(engine){
                String receipt=EngineRemote.android(ui,mode);
                mark(receipt);
                done=EngineRemote.WITNESS.equals(receipt);
            }
            else{
                if("AUDIO".equals(mode)||"TEXT".equals(mode)){
                    done=openTrack(ui);
                    if(!done)throw new IllegalStateException();
                }
                for(int tick=0;tick<15&&!done&&!subtitleTerminal;tick++){
                    Thread.sleep(180);
                    AccessibilityNodeInfo root=foreground(ui).root();
                    if(own(root))done=check(root);
                }
            }
        }catch(Throwable withheld){
            done=false;
            if(closing)mark("TRACK_CLOSE_UNAVAILABLE");
            if(cue)mark("TRACK_CUE_UNAVAILABLE");
            if(live)mark("LIVE_NAV_UNAVAILABLE");
            if(liveExit)mark("LIVE_EXIT_UNAVAILABLE");
            if(lineRemote)mark("LIVE_LINE_REMOTE_UNAVAILABLE");
            if(ownedFullscreen)mark("OWNED_FULLSCREEN_UNAVAILABLE");
            if("OFFSET_READ_ONLY".equals(mode))mark("OFFSET_READ_ONLY_UNWITNESSED");
            if(vodDetail)mark("VOD_DETAIL_UNAVAILABLE");
            if(redrawRows)mark("V10_REDRAW_ROW_UNAVAILABLE");
            if(queue)mark("QUEUE_HELPER_UNAVAILABLE");
            if("REPEAT_ARM".equals(mode))mark("REPEAT_HELPER_UNAVAILABLE");
            if(palette)mark("PALETTE_CAPTURE_UNAVAILABLE");
            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");
            if(pager)mark("VOD_PAGER_UNAVAILABLE");
            if(engineSettingMode)mark("ENGINE_SETTING_UNAVAILABLE");
            if(guide)mark("LIVE_GUIDE_STATE_UNAVAILABLE");
            if(keep)mark("KEEP_STATE_UNAVAILABLE");
            if(engine)mark("ENGINE_REMOTE_UNAVAILABLE");
            if(p10Engine)mark("P10_ENGINE_HELPER_UNAVAILABLE");
        }
        Bundle out=new Bundle();
        out.putString("signal",done?"WITNESSED":"NO_MATCH");
        finish(done?Activity.RESULT_OK:Activity.RESULT_CANCELED,out);
    }
}
