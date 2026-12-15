#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise production TrackDialog events and rendering against in-memory TV views.

No Android, external source, Media3 playback or native module is launched.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
DIALOG = Path("app/src/main/java/com/fongmi/android/tv/ui/dialog/TrackDialog.java")


def production(source, *names):
    methods = []
    for name in names:
        search = re.compile(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{name}\([^;{{}}]*\) \{{.*?^    \}}")
        hits = search.findall(source)
        if not hits:
            raise ValueError(name)
        methods.extend(hits)
    return "\n".join(methods)


def fixture(source):
    logic = production(source, "observeTranslationAvailability", "onEvents", "setRecyclerView", "onTrackPreDraw",
                       "isPinnedRender", "matchesPinnedInventory", "visibleInventory", "captureSubtitleRoles", "onPinnedRowClick")
    if "void refreshPinnedInventory(" in source:
        logic += production(source, "refreshPinnedInventory")
    if "void releaseTrackFocus(" in source:
        logic += production(source, "releaseTrackFocus")
    return """
import java.util.*;
import java.util.function.BooleanSupplier;

class TvTrackRefresh {
    @interface Nullable {}
    static class C {
        static final int TRACK_TYPE_AUDIO=1, TRACK_TYPE_VIDEO=2, TRACK_TYPE_TEXT=3;
    }
    static class Util {
        static boolean tv=true;
        static boolean isLeanback(){return tv;}
    }
    static class Player {
        static final int EVENT_TRACKS_CHANGED=1, EVENT_TRACK_SELECTION_PARAMETERS_CHANGED=2,
            EVENT_PLAYBACK_STATE_CHANGED=3, EVENT_TIMELINE_CHANGED=4, EVENT_MEDIA_ITEM_TRANSITION=5;
        interface Listener {}
        static class Events {
            final int code;
            Events(int code){this.code=code;}
            boolean containsAny(int... values){for(int n:values)if(n==code)return true;return false;}
        }
        int listeners;
        void addListener(Object ignored){listeners++;}
    }
    record TrackGroup(String id) {}
    record TrackSelectionOverride(int index) {}
    static class SubtitleSelectionState {
        final TrackSelectionOverride activeSecondarySelection;
        static final SubtitleSelectionState EMPTY=new SubtitleSelectionState(null);
        SubtitleSelectionState(TrackSelectionOverride active){activeSecondarySelection=active;}
    }
    static class Tracks {
        static class Group {
            final TrackGroup key; final int type; final int length; final int active;
            Group(String key,int type,int length,int active){
                this.key=new TrackGroup(key);this.type=type;this.length=length;this.active=active;
            }
            int getType(){return type;}
            boolean isTrackSelected(int i){return active==i;}
            TrackGroup getMediaTrackGroup(){return key;}
        }
        final Group group;
        Tracks(Group group){this.group=group;}
        List<Group> getGroups(){return List.of(group);}
    }
    static class Manager {
        boolean optical, owned=true;
        int choices;
        boolean setScopedTrackChoice(Object scope, BooleanSupplier owns, Track displayed){
            if(!owned||!owns.getAsBoolean())return false;
            choices++;
            return true;
        }
        final Player source=new Player();
        final int type;
        Tracks tracks;
        Manager(int type){this.type=type; inventory("same",1,0);}
        void inventory(String id,int size,int active){tracks=new Tracks(new Tracks.Group(id,type,size,active));}
        boolean isReleased(){return false;}
        Tracks getCurrentTracks(){return tracks;}
        Player getPlayer(){return source;}
    }
    static final class PlaybackDialog {
        static TrackSelectionGuard captureTrackSelection(TvTrackRefresh dialog,Manager player) {
            return new TrackSelectionGuard(player,Util.isLeanback(),player.optical);
        }
        record TrackSelectionGuard(Manager player,boolean tv,boolean optical) {
            boolean isCurrent(){return player.owned;}
            Object scope(){return player;}
        }
    }
    static class View {
        static final int VISIBLE=0,GONE=8;
        boolean focused, focusable;
        int focusRequests;
        int visibility=VISIBLE;
        void setVisibility(int v){visibility=v;}
        boolean hasFocus(){return focused;}
        boolean isFocused(){return focused;}
        void setFocusableInTouchMode(boolean value){focusable=value;}
        void setFocusable(boolean value){focusable=value;}
        boolean requestFocus(){focused=true;focusRequests++;return true;}
    }
    static class RecyclerView extends View {
        static class RecycledViewPool {}
        final Queue<Runnable> queued=new ArrayDeque<>();
        final List<Runnable> draws=new ArrayList<>();
        final LayoutManager layout=new LayoutManager();
        TrackAdapter adapter;
        int installed;
        void setAdapter(TrackAdapter a){adapter=a;if(a!=null)installed++;}
        TrackAdapter getAdapter(){return adapter;}
        void setRecycledViewPool(RecycledViewPool p){}
        void setItemAnimator(Object o){}
        void setHasFixedSize(boolean value){}
        void post(Runnable r){queued.add(r);}
        void drain(){while(!queued.isEmpty())queued.remove().run();}
        // Mirrors CustomRecyclerView: the public scroll API posts an unowned focus request.
        void scrollToPosition(int i){layout.scrollToPosition(i);queued.add(layout.row::requestFocus);}
        LayoutManager getLayoutManager(){return layout;}
    }
    static class LayoutManager {
        final View row=new View();
        int position=-1;
        boolean rowReady=true;
        void scrollToPosition(int i){position=i;}
        View findViewByPosition(int i){return rowReady?row:null;}
    }
    static class OneShotPreDrawListener {
        static void add(RecyclerView r,Runnable action){r.draws.add(action);}
    }
    static class DialogTrackBinding {
        final RecyclerView recycler=new RecyclerView();
        final View root=new View();
        View getRoot(){return root;}
    }
    static class Track {}
    static class TrackAdapter {
        int count,selected;
        Handler clicks;
        record Items(int count,int selected){}
        interface Handler {void accept(Track item, BooleanSupplier stillOwned);}
        TrackAdapter(TvTrackRefresh ignore){}
        static TrackAdapter pinnedTvRows(Items items,Handler listener){
            TrackAdapter adapter=new TrackAdapter(null).addAll(items);
            adapter.clicks=listener;
            return adapter;
        }
        TrackAdapter addAll(Items items){count=items.count();selected=items.selected();return this;}
        int getItemCount(){return count;}
        int getSelected(){return selected;}
    }
    record PinnedRows(PlaybackDialog.TrackSelectionGuard guard,List<VisibleGroup> groups,SubtitleRoles roles) {}
    record VisibleGroup(TrackGroup identity,List<Boolean> selected) {}
    record SubtitleRoles(TrackSelectionOverride secondary,List<Integer> visibleRoles) {
        static final SubtitleRoles NONE=new SubtitleRoles(null,List.of());
    }

    final int type;
    Manager player;
    Player translationSource;
    DialogTrackBinding binding=new DialogTrackBinding(),pendingTrackFocus;
    PinnedRows pinnedRows;
    SubtitleSelectionState roles=SubtitleSelectionState.EMPTY;
    int translationUpdates;
    TvTrackRefresh(int type){this.type=type;player=new Manager(type);setRecyclerView();observeTranslationAvailability();}
    boolean hasSetting(){return type==C.TRACK_TYPE_AUDIO||type==C.TRACK_TYPE_TEXT||type==C.TRACK_TYPE_VIDEO;}
    void updateTranslationVisibility(){translationUpdates++;}
    int dismissals;
    boolean isAdded(){return binding!=null;}
    void dismiss(){dismissals++;}
    void dismissAllowingStateLoss(){dismissals++;}
    SubtitleSelectionState readSubtitleSelection(){return roles;}
    int getSubtitleRole(SubtitleSelectionState state, Tracks.Group group,int index){return index==state.activeSecondarySelection.index()?1:2;}
    TrackAdapter.Items getTrack(){return getTrack(player.getCurrentTracks(),roles);}
    TrackAdapter.Items getTrack(Tracks t,SubtitleSelectionState roles){return new TrackAdapter.Items(t.group.length,t.group.active);}

""" + logic + """
    static int passed, total;
    static void expect(String label, boolean value){
        total++;
        if(value)passed++;
        else System.out.println("FAILED "+label);
    }
    void send(int event){onEvents(player.getPlayer(),new Player.Events(event));}
    static void freshAudio(boolean text){
        var t=new TvTrackRefresh(text?C.TRACK_TYPE_TEXT:C.TRACK_TYPE_AUDIO);
        var r=t.binding.recycler;
        t.binding.root.focused=false; // User moved to a separate action button.
        t.player.inventory("same",2,1);
        t.send(Player.EVENT_TRACKS_CHANGED);
        expect("render remains deferred "+text,r.installed==1);
        var retired=r.adapter;
        r.drain();
        expect("same document inventory refreshed "+text,r.installed==2&&r.adapter.count==2&&r.adapter.selected==1);
        expect("header focus not moved "+text,t.binding.root.focusRequests==1&&r.draws.size()==1);
        r.draws.get(0).run();
        expect("old adapter pre-draw not allowed "+text,r.layout.row.focusRequests==0);
        retired.clicks.accept(new Track(),()->true);
        expect("old row click cannot mutate same document "+text,t.player.choices==0);
        r.adapter.clicks.accept(new Track(),()->true);
        expect("current row click can mutate same document "+text,t.player.choices==1);
    }
    static void rejectsOldView(String kind){
        var t=new TvTrackRefresh(C.TRACK_TYPE_TEXT);
        var old=t.binding;
        var r=old.recycler;
        t.player.inventory("same",2,1);
        t.send(Player.EVENT_TRACKS_CHANGED);
        switch(kind){
            case "retired" -> t.player.owned=false;
            case "replaced-view" -> t.binding=new DialogTrackBinding();
            case "destroyed" -> t.binding=null;
            case "old-player" -> t.translationSource=new Player();
            default -> throw new AssertionError(kind);
        }
        r.drain();
        expect("retired render not replaced "+kind,r.installed==1);
    }
    public static void main(String[] args){
        freshAudio(false);
        freshAudio(true);
        for(String kind:List.of("retired","replaced-view","destroyed","old-player")){
            rejectsOldView(kind);
        }

        var v=new TvTrackRefresh(C.TRACK_TYPE_VIDEO);
        v.binding.recycler.focused=true;
        // Discard initial draw to count the one new draw only.
        v.binding.recycler.draws.clear();
        v.player.inventory("same",2,1);
        v.send(Player.EVENT_TRACKS_CHANGED);
        v.send(Player.EVENT_TRACK_SELECTION_PARAMETERS_CHANGED);
        v.binding.recycler.drain();
        expect("TV video observes and refreshes once",v.player.source.listeners==1&&v.binding.recycler.installed==2);
        expect("selected row owns current focus",v.binding.recycler.draws.size()==1);
        if(!v.binding.recycler.draws.isEmpty())v.binding.recycler.draws.get(0).run();
        expect("current pre-draw focuses new row",v.binding.recycler.layout.position==1&&v.binding.recycler.layout.row.focusRequests==1);

        var quiet=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
        quiet.send(Player.EVENT_TIMELINE_CHANGED);
        quiet.player.inventory("same",2,1);
        quiet.send(777);
        quiet.onEvents(new Player(), new Player.Events(Player.EVENT_TRACKS_CHANGED));
        quiet.binding.recycler.drain();
        expect("stable, unrelated and foreign events no rebuild",quiet.binding.recycler.installed==1);

        var selected=new TvTrackRefresh(C.TRACK_TYPE_TEXT);
        selected.player.inventory("same",1,-1);
        selected.send(Player.EVENT_TRACK_SELECTION_PARAMETERS_CHANGED);
        selected.binding.recycler.drain();
        expect("selection state change without new group refreshed",selected.binding.recycler.installed==2);

        var a=new TvTrackRefresh(C.TRACK_TYPE_TEXT);
        var stale=a.binding;
        a.binding=null;
        try{stale.recycler.draws.get(0).run();expect("destroyed view pre-draw ignored",stale.recycler.layout.row.focusRequests==0);}
        catch(NullPointerException e){expect("destroyed view pre-draw ignored",false);}

        var header=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
        header.binding.root.focused=false;
        header.binding.recycler.draws.get(0).run();
        expect("header choice after initial render focus not stolen",
                header.binding.recycler.layout.row.focusRequests==0 && !header.binding.root.focusable);

        for(String action:List.of("header","replacement","same","twice-missing")){
            var delay=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
            var r=delay.binding.recycler;
            r.layout.rowReady=false;
            r.draws.get(0).run();
            expect("missing row uses one guarded retry "+action,r.queued.isEmpty()&&r.draws.size()==2);
            if(action.equals("header"))delay.binding.root.focused=false;
            if(action.equals("replacement"))delay.binding=new DialogTrackBinding();
            r.layout.rowReady=!action.equals("twice-missing");
            if(r.draws.size()==2)r.draws.get(1).run();
            r.drain();
            expect("late row focus only on same owned render "+action,
                    r.layout.row.focusRequests==(action.equals("same")?1:0)&&r.draws.size()==2);
        }

        var fifo=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
        var rv=fifo.binding.recycler;
        TrackAdapter old=rv.adapter;
        rv.post(()->old.clicks.accept(new Track(),()->true));
        fifo.player.inventory("same",2,1);
        fifo.send(Player.EVENT_TRACKS_CHANGED);
        rv.drain();
        expect("FIFO old click cannot dismiss or write during scheduled same-document redraw",
                fifo.dismissals==0 && fifo.player.choices==0 && rv.installed==2);
        rv.adapter.clicks.accept(new Track(),()->false);
        expect("detached holder does not dismiss or write",fifo.dismissals==0&&fifo.player.choices==0);
        fifo.player.owned=false;
        rv.adapter.clicks.accept(new Track(),()->true);
        expect("different playback owner dismisses without mutation",fifo.dismissals==1&&fifo.player.choices==0);

        var pending=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
        var pr=pending.binding.recycler;
        pending.player.inventory("changed-before-traversal",2,1);
        pending.send(Player.EVENT_TRACKS_CHANGED);
        pr.draws.get(0).run();
        expect("old traversal cannot focus inventory while refresh is pending",
                pr.layout.row.focusRequests==0 && pending.binding.root.focusable);
        pr.drain();
        if(pr.draws.size()==2)pr.draws.get(1).run();
        expect("new inventory finishes still-owned focus handoff",pr.installed==2 && pr.layout.row.focusRequests==1 && !pending.binding.root.focusable);

        for(String exit:List.of("same","header","retired")){
            var revert=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
            var rr=revert.binding.recycler;
            revert.player.inventory("temporary",2,1);
            revert.send(Player.EVENT_TRACKS_CHANGED);
            rr.draws.get(0).run();
            revert.player.inventory("same",1,0);
            if(exit.equals("header"))revert.binding.root.focused=false;
            if(exit.equals("retired"))revert.player.owned=false;
            revert.send(Player.EVENT_TRACKS_CHANGED);
            rr.drain();
            expect("reverted inventory ends only its own handoff "+exit,rr.installed==1 &&
                    rr.layout.row.focusRequests==(exit.equals("same")?1:0) && !revert.binding.root.focusable);
        }

        var empty=new TvTrackRefresh(C.TRACK_TYPE_TEXT);
        var er=empty.binding.recycler;
        empty.player.inventory("now-empty",0,-1);
        empty.send(Player.EVENT_TRACKS_CHANGED);
        er.drain();
        er.draws.get(0).run();
        expect("empty inventory releases root focus handoff",
                er.installed==2 && er.adapter.count==0 && er.layout.row.focusRequests==0 && !empty.binding.root.focusable);

        var retired=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
        retired.player.owned=false;
        retired.binding.recycler.draws.get(0).run();
        expect("retired playback pre-draw ignored",retired.binding.recycler.layout.row.focusRequests==0);

        Util.tv=false;
        var mobile=new TvTrackRefresh(C.TRACK_TYPE_AUDIO);
        mobile.player.inventory("next",2,1);
        mobile.send(Player.EVENT_TRACKS_CHANGED);
        mobile.binding.recycler.drain();
        expect("non-TV remains unchanged",mobile.binding.recycler.installed==1&&mobile.pinnedRows==null);
        Util.tv=true;

        System.out.println("TV_TRACK_DIALOG_RENDER "+passed+"/"+total+"; production onEvents and render; JVM substitutes only");
        if(passed!=total)System.exit(1);
    }
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jdk", required=True, type=Path)
    parser.add_argument("--source", default=ROOT / DIALOG, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tv-track-ui-fixture-") as work:
        folder = Path(work)
        (folder / "TvTrackRefresh.java").write_text(fixture(args.source.read_text(encoding="utf-8")), encoding="utf-8")
        subprocess.run([args.jdk / "bin/javac", "--release", "17", "-d", folder, folder / "TvTrackRefresh.java"],
                       check=True, timeout=30)
        run = subprocess.run([args.jdk / "bin/java", "-cp", folder, "TvTrackRefresh"], check=False, timeout=20)
        raise SystemExit(run.returncode)


if __name__ == "__main__":
    main()
