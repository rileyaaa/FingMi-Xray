# SPDX-License-Identifier: GPL-3.0-only
"""Run actual favorite/history card methods with deterministic view and storage substitutes."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2] / 'app/src/leanback/java/com/fongmi/android/tv/ui'

def extract(text,name):
    return re.findall(r'(?ms)^    (?:private |protected |public )?[\w<.>]+ '
                      + name + r'\([^\n]*\) \{.*?^    \}',text)

def methods(path, required, optional=()):
    text = path.read_text(encoding='utf-8')
    found=[]
    for name in (*required,*optional):
        hits=extract(text,name)
        assert len(hits)==1 or (name in optional and not hits),(path.name,name)
        found.extend(hits)
    fields='\n'.join(re.findall(r'(?m)^    private long (?:modeRevision|actionMode);',text))
    return fields+'\n'+'\n'.join(found)

keeps=methods(ROOT/'adapter/KeepAdapter.java',('isDelete','setDelete','setClickListener','onBindViewHolder'),('ownsAction','onViewRecycled'))
history=methods(ROOT/'presenter/HistoryPresenter.java',('isDelete','setDelete','setClickListener','onBindViewHolder','onUnbindViewHolder'),('ownsAction',))
home=(ROOT/'activity/HomeActivity.java').read_text(encoding='utf-8')
anchor,=(m for m in extract(home,'onLongClick') if 'onLongClick(History item)' in m)
current,=extract(home,'isCurrentHistory')
current=current.replace('HistoryPresenter source','Recents source')

JAVA=r'''
import java.util.*;
import java.util.function.*;
class DeleteOwnership {
    @interface NonNull {}
    static final class View {
        static final int VISIBLE=0,GONE=8;
        int visibility;
        Consumer<View> click;
        Predicate<View> hold;
        void setOnClickListener(Consumer<View> fn){click=fn;}
        void setOnLongClickListener(Predicate<View> fn){hold=fn;}
        void setVisibility(int v){visibility=v;}
        void setText(String ignored){}
        void tap(){if(click!=null)click.accept(this);}
        boolean longPress(){return hold!=null&&hold.test(this);}
    }
    static class Binding {
        final View name=new View(),site=new View(),remark=new View(),delete=new View(),image=new View(),root=new View();
        View getRoot(){return root;}
    }
    static class Row {
        final String key;
        final int cid;
        final long time;
        Row(String k,int c,long t){key=k;cid=c;time=t;}
        int getCid(){return cid;}
        String getKey(){return key;}
        long getCreateTime(){return time;}
        String getVodName(){return key;}
        String getVodPic(){return "synthetic-poster";}
        String getSiteName(){return "fixture";}
        public boolean equals(Object obj){return obj instanceof Row a&&key.equals(a.key);}
        public int hashCode(){return key.hashCode();}
    }
    static class Keep extends Row {
        Keep(String k,int c,long t){super(k,c,t);}
        boolean isSameContent(Keep k){return time==k.time;}
    }
    static class History extends Row {
        History(String k,int c,long t){super(k,c,t);}
        String getVodRemarks(){return "progress";}
        int getSiteVisible(){return View.VISIBLE;}
    }
    static class ImgUtil {static void load(String a,String b,View w){}}
    static class Glide {static Glide with(View w){return new Glide();}void clear(View w){}}
    static class BaseKeep {public void onViewRecycled(Object holder){}}
    static class Keeps extends BaseKeep {
        static final class ViewHolder {
            final Binding binding=new Binding();final View itemView=binding.root;
            int position=0;
            Object bindingOwner;
            int getBindingAdapterPosition(){return position;}
        }
        List<Keep> items=List.of(new Keep("A",7,100));
        final ViewHolder holder=new ViewHolder();
        final Listener listener=new Listener();
        final List<String> opened=new ArrayList<>(),removed=new ArrayList<>();
        private boolean delete;
        int notifications,holds;
        Keep getItem(int i){return items.get(i);}
        int getItemCount(){return items.size();}
        void notifyItemRangeChanged(int a,int b){notifications++;}
        void bind(){onBindViewHolder(holder,holder.position);}
        void recycle(){onViewRecycled(holder);}
        class Listener {
            void onItemDelete(Keep k){removed.add(k.key);}
            void onItemClick(Keep k){opened.add(k.key);}
            boolean onLongClick(){holds++;setDelete(true);return true;}
        }
        __KEEPS__
    }
    static class Presenter {
        static class ViewHolder {final View view;ViewHolder(View v){view=v;}}
    }
    static class Recents extends Presenter {
        static final class ViewHolder extends Presenter.ViewHolder {
            final Binding binding;
            Object bindingOwner;
            ViewHolder(Binding b){super(b.root);binding=b;}
        }
        final ViewHolder holder=new ViewHolder(new Binding());
        final History row=new History("H",7,100);
        final HomeListener listener=new HomeListener(this,row);
        private boolean delete;
        void bind(){onBindViewHolder(holder,row);}
        void unbind(){onUnbindViewHolder(holder);}
        __HISTORY__
    }
    static class VodConfig {static int getCid(){return 7;}}
    static class HomeListener {
        final Recents mPresenter;
        final List<History> mHistoryAdapter=new ArrayList<>();
        int cleared=-1;
        final List<String> opened=new ArrayList<>(),removed=new ArrayList<>();
        HomeListener(Recents m,History item){mPresenter=m;mHistoryAdapter.add(item);}
        void clearHistory(int cid){cleared=cid;mPresenter.setDelete(false);mHistoryAdapter.clear();}
        void setHistoryDelete(boolean delete){mPresenter.setDelete(delete);}
        __CURRENT__
        void onItemClick(History h){opened.add(h.key);}
        void onItemDelete(History h){removed.add(h.key);mHistoryAdapter.remove(h);}
        __HOME__
    }
    static int pass,total;
    static void eq(Object a,Object b){if(!Objects.equals(a,b))throw new AssertionError(a+" != "+b);}
    static void test(String label,Runnable r){total++;try{r.run();pass++;}catch(AssertionError e){System.out.println("FAIL "+label+" "+e.getMessage());}}
    public static void main(String[] args){
        test("favorite-browse-to-delete-before-rebind",()->{
            var k=new Keeps();k.bind();k.setDelete(true);eq(k.holder.binding.delete.visibility,View.GONE);
            k.holder.itemView.tap();eq(k.removed,List.of());eq(k.opened,List.of());});
        test("favorite-delete-to-browse-before-rebind",()->{
            var k=new Keeps();k.setDelete(true);k.bind();k.setDelete(false);eq(k.holder.binding.delete.visibility,View.VISIBLE);
            k.holder.itemView.tap();eq(k.removed,List.of());eq(k.opened,List.of());});
        test("favorite-mode-roundtrip-still-requires-fresh-binding",()->{
            var k=new Keeps();k.bind();k.setDelete(true);k.setDelete(false);k.holder.itemView.tap();eq(k.opened,List.of());});
        test("favorite-same-bound-key-open",()->{var k=new Keeps();k.bind();k.holder.itemView.tap();eq(k.opened,List.of("A"));});
        test("favorite-after-visible-delete-accept-once",()->{
            var k=new Keeps();k.bind();eq(k.holder.itemView.longPress(),true);k.bind();eq(k.holder.binding.delete.visibility,View.VISIBLE);
            k.holder.itemView.tap();k.holder.itemView.tap();eq(k.removed,List.of("A"));eq(k.opened,List.of());});
        test("favorite-holder-row-replaced",()->{
            var k=new Keeps();k.setDelete(true);k.bind();k.items=List.of(new Keep("OTHER",7,100));
            k.holder.itemView.tap();eq(k.removed,List.of());});
        test("favorite-no-position-and-retired-long-click",()->{
            var k=new Keeps();k.bind();k.holder.position=-1;k.holder.itemView.tap();eq(k.holder.itemView.longPress(),true);
            eq(k.holds,0);eq(k.opened,List.of());eq(k.delete,false);});
        test("favorite-catalog-identity-not-key-alone",()->{
            var k=new Keeps();k.setDelete(true);k.bind();k.items=List.of(new Keep("A",9,100));k.holder.itemView.tap();eq(k.removed,List.of());});
        test("favorite-recreated-record-is-not-original-row",()->{
            var k=new Keeps();k.setDelete(true);k.bind();k.items=List.of(new Keep("A",7,101));k.holder.itemView.tap();eq(k.removed,List.of());});
        test("favorite-equivalent-diff-object-stays-usable",()->{
            var k=new Keeps();k.bind();k.items=List.of(new Keep("A",7,100));k.holder.itemView.tap();eq(k.opened,List.of("A"));});
        test("favorite-recycle-or-queued-click-after-rebind",()->{
            var k=new Keeps();k.setDelete(true);k.bind();var old=k.holder.itemView.click;k.recycle();old.accept(k.holder.itemView);
            k.bind();old.accept(k.holder.itemView);eq(k.removed,List.of());});
        test("history-rapid-second-hold-does-not-clear-before-indicator",()->{
            var h=new Recents();h.bind();eq(h.holder.view.longPress(),true);eq(h.holder.binding.delete.visibility,View.GONE);
            eq(h.holder.view.longPress(),true);eq(h.listener.cleared,-1);eq(h.delete,true);});
        test("history-visible-delete-mode-still-clears-own-catalog",()->{
            var h=new Recents();h.bind();h.holder.view.longPress();h.bind();eq(h.holder.binding.delete.visibility,View.VISIBLE);
            eq(h.holder.view.longPress(),true);eq(h.listener.cleared,7);});
        test("history-transition-cannot-delete-normal-card",()->{
            var h=new Recents();h.bind();h.setDelete(true);h.holder.view.tap();eq(h.listener.removed,List.of());});
        test("history-exit-delete-cannot-open-during-layout",()->{
            var h=new Recents();h.setDelete(true);h.bind();h.setDelete(false);h.holder.view.tap();eq(h.listener.opened,List.of());});
        test("history-returned-mode-does-not-reactivate-old-binding",()->{
            var h=new Recents();h.bind();h.setDelete(true);h.setDelete(false);h.holder.view.tap();eq(h.listener.opened,List.of());});
        test("history-visible-current-row-deletes-normally",()->{
            var h=new Recents();h.setDelete(true);h.bind();h.holder.view.tap();eq(h.listener.removed,List.of("H"));});
        test("history-visible-normal-row-opens-normally",()->{
            var h=new Recents();h.bind();h.holder.view.tap();eq(h.listener.opened,List.of("H"));});
        test("history-unbind-inerts-click-even-if-host-item-still-current",()->{
            var h=new Recents();h.setDelete(true);h.bind();var old=h.holder.view.click;h.unbind();old.accept(h.holder.view);
            eq(h.listener.removed,List.of());});
        test("history-old-queued-long-press-after-rebind",()->{
            var h=new Recents();h.setDelete(true);h.bind();var old=h.holder.view.hold;h.bind();eq(old.test(h.holder.view),true);
            eq(h.listener.cleared,-1);});
        test("history-existing-host-ownership-guard-preserved",()->{
            var h=new Recents();h.setDelete(true);h.bind();h.listener.mHistoryAdapter.clear();h.holder.view.tap();eq(h.holder.view.longPress(),true);
            eq(h.listener.removed,List.of());eq(h.listener.cleared,-1);});
        test("history-same-key-new-time-cannot-delete-replacement",()->{
            var h=new Recents();h.setDelete(true);h.bind();h.listener.mHistoryAdapter.set(0,new History("H",7,101));
            h.holder.view.tap();eq(h.listener.removed,List.of());});
        test("history-same-key-new-time-cannot-clear-catalog",()->{
            var h=new Recents();h.setDelete(true);h.bind();h.listener.mHistoryAdapter.set(0,new History("H",7,101));
            eq(h.holder.view.longPress(),true);eq(h.listener.cleared,-1);});
        test("history-same-key-other-catalog-never-owns-old-action",()->{
            var h=new Recents();h.setDelete(true);h.bind();h.listener.mHistoryAdapter.set(0,new History("H",9,100));
            h.holder.view.tap();eq(h.listener.removed,List.of());});
        test("history-equivalent-diff-same-version-stays-usable",()->{
            var h=new Recents();h.setDelete(true);h.bind();h.listener.mHistoryAdapter.set(0,new History("H",7,100));
            h.holder.view.tap();eq(h.listener.removed,List.of("H"));});
        System.out.println("TV_DELETE_MODE_OWNERSHIP "+pass+"/"+total+"; exact TV listeners and Home bulk-delete gesture; stores in memory");
        if(pass!=total)System.exit(1);
    }
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp)/'DeleteOwnership.java'
    src.write_text(JAVA.replace('__KEEPS__',keeps).replace('__HISTORY__',history).replace('__HOME__',anchor).replace('__CURRENT__',current),encoding='utf-8')
    raise SystemExit(subprocess.run([os.environ.get('JAVA','java'),src],timeout=35).returncode)
