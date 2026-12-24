import java.util.*;
class InteractionHarness{
 static int pass,total;
 static void check(boolean v,String m){if(!v)throw new AssertionError(m);}
 static void test(String n,Runnable r){
  total++;SearchProjection.Setting.hot="valid";SearchProjection.Setting.recent="";SearchProjection.sHotSaved=0;SearchProjection.App.delayed=0;SearchProjection.CollectActivity.opens=0;
  try{r.run();pass++;System.out.println("PASS "+n);}catch(Throwable e){System.out.println("FAIL "+n+" "+e.getMessage());}
 }
 public static void main(String[] args){
  test("old successful hot cache survives malformed new response",()->{var s=new SearchProjection();s.renderCache();s.deliver("malformed","",1);check(SearchProjection.Setting.hot.equals("valid")&&s.mWordAdapter.shown.size()==1,"cache erased");});
  test("mixed public suggestions omit null/empty rows",()->{var s=new SearchProjection();s.deliver("mixed","term",1);check(s.mWordAdapter.shown.size()==1&&s.mWordAdapter.shown.getFirst().getTitle().equals("Good"),"bad rows");});
  test("mixed cached recommendations omit invalid rows",()->{SearchProjection.Setting.hot="mixed";var s=new SearchProjection();s.renderCache();check(s.mWordAdapter.shown.size()==1,"bad rows");});
  test("valid fresh hot response updates actual cache",()->{var s=new SearchProjection();s.deliver("late","",1);check(SearchProjection.Setting.hot.equals("late")&&s.mWordAdapter.shown.getFirst().getTitle().equals("Later"),"fresh lost");});
  test("older hot response does not replace accepted newer cache",()->{SearchProjection.sHotSaved=3;SearchProjection.Setting.hot="late";var s=new SearchProjection();s.deliver("valid","",2);check(SearchProjection.Setting.hot.equals("late")&&s.mWordAdapter.shown.getFirst().getTitle().equals("Later"),"old cache");});
  test("literal null previous recent setting no longer throws",()->{SearchProjection.Setting.recent="null";var s=new SearchProjection();check(s.mRecordAdapter.mItems!=null&&s.mRecordAdapter.getItemCount()==0,"null list");});
  test("malformed previous recent setting no longer throws",()->{SearchProjection.Setting.recent="{bad";var s=new SearchProjection();check(s.mRecordAdapter.getItemCount()==0,"malformed list");});
  test("normal result launch writes despite broken historical preference",()->{SearchProjection.Setting.recent="null";var c=new SearchProjection.CollectActivity();c.keyword="New";try{var m=c.getClass().getDeclaredMethod("saveKeyword");m.setAccessible(true);m.invoke(c);}catch(Exception e){throw new AssertionError(e);}check(SearchProjection.Setting.recent.equals("[\"New\"]"),"new not saved");});
  test("normal return sees actual latest persistent records",()->{SearchProjection.Setting.recent="[\"A\"]";var s=new SearchProjection();SearchProjection.Setting.recent="[\"B\",\"A\"]";s.onResume();check(s.mRecordAdapter.mItems.equals(List.of("B","A"))&&s.mRecordAdapter.generation==1,"old display");});
  test("unchanged record list does not rebind",()->{SearchProjection.Setting.recent="[\"A\"]";var s=new SearchProjection();s.onResume();check(s.mRecordAdapter.notifications==0,"unnecessary rebind");});
  test("ordinary search starts result without optimistic delayed history write",()->{var s=new SearchProjection();s.mBinding.keyword.value="New";s.onSearch();check(SearchProjection.CollectActivity.opens==1&&SearchProjection.App.delayed==0,"unowned delayed optimistic display");});
  System.out.println("TV_SEARCH_NORMAL_CONTRACT "+pass+"/"+total);if(pass!=total)System.exit(1);
 }
}
