import android.view.*;
import androidx.recyclerview.widget.RecyclerView;
import androidx.media3.common.MediaChapter;
import com.fongmi.android.tv.ui.adapter.ChapterAdapter;
import java.util.*;

public final class ChapterRowProof {
    static int all,passed;
    static final class Fixture {
        final List<MediaChapter> selected=new ArrayList<>();
        final ChapterAdapter adapter=new ChapterAdapter(selected::add);
        final Object timeline=new Object();
        final List<MediaChapter> rows=new ArrayList<>();
        Fixture(){
            for(int i=0;i<30;i++)rows.add(new MediaChapter(timeline,i,i==2||i==3?"Same label":"Chapter "+(i+1),i*10_000_000L,i==4));
            adapter.addAll(rows);
        }
        ChapterAdapter.ViewHolder holder(int row){
            var h=adapter.onCreateViewHolder(new ViewGroup(),0);
            bind(h,row);return h;
        }
        void bind(ChapterAdapter.ViewHolder h,int row){
            h.layout=row;h.bindingPosition=row;h.adapter=adapter;adapter.onBindViewHolder(h,row);
        }
        void none(){need(selected.isEmpty(),"unexpected chapter callback");}
        void one(int pos){need(selected.size()==1&&selected.get(0)==rows.get(pos),"wrong displayed chapter callback");}
    }
    interface Case {void run()throws Exception;}
    static void need(boolean x,String why){if(!x)throw new AssertionError(why);}
    static void test(String name,Case c){all++;try{c.run();passed++;}catch(Throwable e){System.out.println("FAIL "+name+": "+e.getClass().getSimpleName()+" "+e.getMessage());}}
    public static void main(String[] args){
        test("ordinary timeline chapter label, selected state and explicit confirmation",()->{
            var f=new Fixture();var h=f.holder(4);need(f.adapter.getSelected()==4&&h.itemView.selected&&h.itemView.text.equals("Chapter 5 [40000]"),"normal chapter row display");h.itemView.click();f.one(4);
        });
        test("same display label still uses exact row by identity",()->{var f=new Fixture();var h=f.holder(3);h.itemView.click();f.one(3);});
        test("binding position, not stale layout position, owns visible row",()->{var f=new Fixture();var h=f.holder(3);h.layout=2;h.itemView.click();f.one(3);});
        test("layout position exists but binding position is absent",()->{var f=new Fixture();var h=f.holder(3);h.bindingPosition=RecyclerView.NO_POSITION;h.itemView.click();f.none();});
        test("temporarily absent layout and binding positions do not crash",()->{var f=new Fixture();var h=f.holder(0);h.layout=h.bindingPosition=RecyclerView.NO_POSITION;h.itemView.click();f.none();});
        test("retired changed list does not turn old row click into new row",()->{
            var f=new Fixture();var h=f.holder(0);var old=h.itemView.callback;
            var replacement=new MediaChapter(new Object(),0,"Other",0,false);f.adapter.addAll(List.of(replacement));
            old.onClick(h.itemView);f.none();h.bindingPosition=h.layout=0;f.adapter.onBindViewHolder(h,0);h.itemView.click();
            need(f.selected.size()==1&&f.selected.get(0)==replacement,"new visible row not accepted exactly once");
        });
        test("scroll and holder rebind rejects captured old confirmation",()->{
            var f=new Fixture();var h=f.holder(0);var old=h.itemView.callback;h.itemView.pressed=true;int cancelled=h.itemView.cancelled;
            f.bind(h,20);old.onClick(h.itemView);f.none();need(h.itemView.cancelled==cancelled+1&&!h.itemView.pressed,"normal rebind did not retire pending confirmation");
            h.itemView.click();f.one(20);
        });
        test("ordinary recycle removes callback and pending press",()->{
            var f=new Fixture();var h=f.holder(0);var old=h.itemView.callback;h.itemView.pressed=true;int cancelled=h.itemView.cancelled;
            f.adapter.onViewRecycled(h);old.onClick(h.itemView);f.none();need(h.itemView.callback==null&&h.itemView.cancelled==cancelled+1&&!h.itemView.pressed,"retired holder callback retained");
        });
        test("foreign adapter holder not accepted",()->{var f=new Fixture();var h=f.holder(2);h.adapter=new ChapterAdapter(f.selected::add);h.itemView.click();f.none();});
        test("detached chapter row cannot dispatch",()->{var f=new Fixture();var h=f.holder(2);h.itemView.attached=false;h.itemView.click();f.none();});
        test("hidden chapter row cannot dispatch",()->{var f=new Fixture();var h=f.holder(2);h.itemView.shown=false;h.itemView.click();f.none();});
        test("disabled chapter row cannot dispatch",()->{var f=new Fixture();var h=f.holder(2);h.itemView.enabled=false;h.itemView.click();f.none();});
        test("wrong view cannot invoke currently bound row",()->{var f=new Fixture();var h=f.holder(0);h.itemView.callback.onClick(new View());f.none();});
        test("same item rebind does not cancel legitimate pending press",()->{
            var f=new Fixture();var h=f.holder(10);h.itemView.pressed=true;var old=h.itemView.callback;int count=h.itemView.cancelled;f.bind(h,10);
            need(count==h.itemView.cancelled&&h.itemView.pressed,"unnecessary pending press cancellation");old.onClick(h.itemView);f.one(10);
        });
        test("ordinary empty catalog retains normal no-row behavior",()->{var f=new Fixture();f.adapter.addAll(List.of());need(f.adapter.getItemCount()==0&&f.adapter.getSelected()==0,"empty adapter changed");});
        System.out.println("TV_ORDINARY_CHAPTER_ROWS "+passed+"/"+all+" (inert chapter DTO, exact adapter, view doubles only)");
        if(passed!=all)System.exit(1);
    }
}
