import java.util.*;
import com.fongmi.android.tv.bean.*;
import com.fongmi.android.tv.api.config.*;
import com.fongmi.android.tv.db.AppDatabase;
class OwnerHarness{
 static int pass,total;static AppDatabase db=AppDatabase.get();static BaseConfig[] types={VodConfig.get(),LiveConfig.get(),WallConfig.get()};
 static void check(boolean v,String m){if(!v)throw new AssertionError(m);}
 static Config add(int id,int t,String name){var c=new Config(id,t,"fixture:"+name);db.add(c);return c;}
 static Config active(){var a=add(1,0,"active");types[0].select(a);return a;}
 static void preserved(int id){check(db.contains(id)&&db.watch.contains(id)&&db.keep.contains(id)&&db.calls.isEmpty(),"unrelated source/history/keep removed");}
 static void test(String n,Runnable r){
  total++;db.reset();com.fongmi.android.tv.utils.Notify.count=0;for(BaseConfig t:types){t.select(null);t.fallback(null);}
  try{r.run();pass++;System.out.println("PASS "+n);}catch(Throwable e){System.out.println("FAIL "+n+" "+e.getMessage());}
 }
 public static void main(String[] args){
  test("stale inactive ID reassigned to different source",()->{active();var b=add(2,0,"old-B");var route=new Route(0,false);var row=route.row(0);db.rows.remove(b);add(2,0,"new-C");row.delete.performClick();preserved(2);});
  test("stale same URL moved to a different inactive ID",()->{active();var b=add(2,0,"old-B");var route=new Route(0,false);var row=route.row(0);db.rows.remove(b);add(3,0,"old-B");row.delete.performClick();preserved(3);check(db.watch.contains(2)&&db.keep.contains(2),"old CID cleanup was not authorized");});
  test("backup replacement with identical row identity retires old dialog",()->{active();var b=add(2,0,"same");var route=new Route(0,false);var row=route.row(0);
   History.restoreHistoryStore(()->{db.reset();active();add(2,0,"same");});
   row.delete.performClick();preserved(2);});
  test("different nonactive name or time means stale displayed row",()->{active();var b=add(2,0,"same");var route=new Route(0,false);var row=route.row(0);b.label("renamed").at(101);row.delete.performClick();preserved(2);});
  test("stale source selection does not load reassigned row",()->{active();var b=add(2,0,"old-B");var route=new Route(0,false);var row=route.row(0);db.rows.remove(b);add(2,0,"new-C");row.text.performClick();check(route.host.selected==0&&route.window.showing,"stale navigation accepted");});
  test("backup replacement also retires stale read-only selection",()->{active();add(2,0,"same");var route=new Route(0,true);var row=route.row(1);History.restoreHistoryStore(()->{db.reset();active();add(2,0,"same");});row.text.performClick();check(route.host.selected==0&&route.window.showing,"stale restore selection accepted");});
  test("read-only explicit current source selection still works",()->{active();var route=new Route(0,true);route.row(0).text.performClick();check(route.host.selected==1&&route.host.last.getId()==1,"normal read-only selection lost");});
  test("normal source selection accepts exact current record",()->{active();add(2,0,"select");var route=new Route(0,false);route.row(0).text.performClick();check(route.host.selected==1&&route.host.last.getId()==2&&route.dismissed==1,"normal selection lost");});
  test("ordinary inactive row deleted with its own history and favorite",()->{active();add(2,0,"remove");add(3,1,"remove");var route=new Route(0,false);route.row(0).delete.performClick();check(!db.contains(2)&&!db.watch.contains(2)&&!db.keep.contains(2)&&db.contains(3)&&db.watch.contains(3)&&db.keep.contains(3),"wrong removal");});
  test("normal current selection change preserves active row and does not double act",()->{active();var b=add(2,0,"B");add(3,0,"C");var route=new Route(0,false);var row=route.row(0);types[0].select(b);row.delete.performClick();row.delete.performClick();preserved(2);check(route.adapter.getItemCount()==1,"retired row redisplayed");});
  test("state-saved history dialog refuses queued source action",()->{active();add(2,0,"B");var route=new Route(0,false);var row=route.row(0);route.stateSaved=true;row.delete.performClick();row.text.performClick();preserved(2);check(route.host.selected==0&&route.window.showing,"saved window accepted action");});
  test("read-only dialog cannot delete",()->{active();add(2,0,"read-only");var route=new Route(0,true);route.row(1).delete.performClick();preserved(2);});
  test("queued deleted-key callback cannot target a recycled previous card",()->{active();add(2,0,"B");add(3,0,"C");var route=new Route(0,false);var holder=route.holder(0);var row=route.binding(holder);Runnable old=row.delete.snapshot();route.bind(holder,1);old.run();preserved(2);preserved(3);row.delete.performClick();check(db.contains(2)&&!db.contains(3),"correct focused row not removed");});
  test("recycled holder rejects old queued source navigation",()->{active();add(2,0,"B");add(3,0,"C");var route=new Route(0,false);var holder=route.holder(0);Runnable old=route.binding(holder).text.snapshot();route.adapter.onViewRecycled(holder);holder.pos=-1;old.run();check(route.host.selected==0,"recycled old navigation accepted");});
  test("deleted row callback cannot delete another row",()->{active();add(2,0,"B");add(3,0,"C");var route=new Route(0,false);var row=route.row(0);row.delete.performClick();row.delete.performClick();check(!db.contains(2)&&db.contains(3)&&db.calls.size()==3,"repeat mutated next");});
  test("transaction rollback leaves three related tables unchanged",()->{active();add(2,0,"B");var route=new Route(0,false);db.failAfterConfig=true;route.row(0).delete.performClick();preserved(2);check(com.fongmi.android.tv.utils.Notify.count==1&&route.adapter.getItemCount()==1,"failure UI did not retain row");});
  System.out.println("TV_CONFIG_HISTORY_OWNER "+pass+"/"+total);if(pass!=total)System.exit(1);
 }
}
