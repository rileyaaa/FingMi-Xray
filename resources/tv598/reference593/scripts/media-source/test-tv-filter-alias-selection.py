#!/usr/bin/env python3
"""Ordinary TV filter value aliases: exact View/row click methods, parsed
synthetic DTOs, inert Android/Leanback and query recorder. No real provider,
network, user config, Activity/Android session or media."""
import argparse,re,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
p.add_argument("--baseline",action="store_true")
a=p.parse_args();root=a.root
lean=root/"app/src/leanback/java/com/fongmi/android/tv"
common=root/"app/src/main/java/com/fongmi/android/tv/bean"
def exact(path,oid=None):
    if oid is not None:
        assert subprocess.check_output(["git","hash-object",str(path)],text=True).strip()==oid, path
    return path.read_text()
value=exact(common/"Value.java","28f45daa43cb627b9ad002aab211794a6c76eb30")
filter_=exact(common/"Filter.java","479f3b5f97670c4b6f6f5512834554e9757112bb")
presenter=exact(lean/"ui/presenter/FilterPresenter.java","a4cdc616835090e2f6b02cae96dd7050961db244")
type_=exact(lean/"ui/fragment/TypeFragment.java","576a240d454c5289ded68739a900da4fd465f5ad" if a.baseline else None)
folder=exact(lean/"ui/fragment/FolderFragment.java","455f2f4fe06ef97bb36b1f6dc900e657855b0530")
def extract(s,sig):
    assert s.count(sig)==1,sig
    start=s.index(sig);brace=s.index("{",start);d=1;i=brace+1
    while d:
        d+=(s[i]=="{")-(s[i]=="}");i+=1
    return s[start:i]
val_methods=[
"private Value(String v) {","private Value(String n, String v) {","public static Value create(String v) {","public static Value create(String n, String v) {",
"public String getN() {","public String getV() {","public boolean isSelected() {","public void setSelected(boolean selected) {","public void setSelected(Value item) {",
"public Value copy() {","public Value trans() {","public boolean equals(@Nullable Object obj) {","public int hashCode() {"]
filter_methods=["public String getKey() {","public String getName() {","public String getInit() {","public List<Value> getValue() {","public String setSelected(String v) {","public Filter copy() {"]
type_methods=["private void setFilters() {","private void setClick(ArrayObjectAdapter adapter, String key, Value item) {","private void getVideo() {","private void getVideo(String typeId, String page) {","private ListRow getRow(Filter filter, FragmentTypeBinding binding, int revision) {","private boolean isCurrentFilterView(FragmentTypeBinding binding, int revision) {","public void onRefresh() {","private void showFilter() {","private void hideFilter() {","private boolean hasCategoryView() {","public void toggleFilter(boolean visible) {"]
tv_methods="\n".join(extract(type_,m) for m in type_methods)
fp=presenter[presenter.index("public class FilterPresenter"):]
fp=fp.replace("public class FilterPresenter","static class FilterPresenter",1)
code=r'''
import java.util.*;
public class Harness{
 static class TextUtils{static boolean isEmpty(CharSequence value){return value==null||value.length()==0;}}
 static class Trans{static String s2t(String value){return value;}}
 static class Value{
   String n,v;boolean selected;
   @@VALUE@@
 }
 static class Filter{
   String key,name,init;List<Value> value;
   @@FILTER@@
 }
 static class View{
   interface OnClickListener{void onClick(View v);}
   OnClickListener listener; boolean selected;String text="";
   void setText(String value){text=value;}
   void setSelected(boolean value){selected=value;}
   void setOnClickListener(OnClickListener value){listener=value;}
   void performClick(){if(listener!=null)listener.onClick(this);}
   boolean requestFocus(){return true;}
 }
 static class ViewGroup extends View{Object getContext(){return this;}}
 static class LayoutInflater{static LayoutInflater from(Object context){return new LayoutInflater();}}
 static class AdapterFilterBinding{
   final View root=new View();final View text=new View();View getRoot(){return root;}
   static AdapterFilterBinding inflate(LayoutInflater i,ViewGroup p,boolean attach){return new AdapterFilterBinding();}
 }
 static abstract class Presenter{
   static class ViewHolder{final View view;ViewHolder(View view){this.view=view;}}
   abstract ViewHolder onCreateViewHolder(ViewGroup parent);
   abstract void onBindViewHolder(ViewHolder holder,Object item);
   abstract void onUnbindViewHolder(ViewHolder holder);
   void setOnClickListener(ViewHolder holder,View.OnClickListener action){holder.view.setOnClickListener(action);}
 }
 @@PRESENTER@@
 static class ObjectAdapter{}
 static class ArrayObjectAdapter extends ObjectAdapter{
   final FilterPresenter presenter;final List<Object> items=new ArrayList<>();final List<FilterPresenter.ViewHolder> holders=new ArrayList<>();
   ArrayObjectAdapter(FilterPresenter presenter){this.presenter=presenter;}
   ArrayObjectAdapter(){this(null);}
   int size(){return items.size();}
   Object get(int i){return items.get(i);}
   void setItems(List<Value> values,Object callback){
     items.clear();items.addAll(values);holders.clear();
     for(int i=0;i<items.size();i++){var holder=(FilterPresenter.ViewHolder)presenter.onCreateViewHolder(new ViewGroup());holders.add(holder);presenter.onBindViewHolder(holder,items.get(i));}
   }
   void addAll(int index,List<?> rows){items.addAll(index,rows);}
   void removeItems(int index,int count){items.subList(index,index+count).clear();}
   void notifyArrayItemRangeChanged(int start,int count){
     for(int i=start;i<start+count;i++)presenter.onBindViewHolder(holders.get(i),items.get(i));
   }
   void click(int i){holders.get(i).view.performClick();}
   List<String> checked(){List<String> labels=new ArrayList<>();for(var h:holders)if(h.binding.text.selected)labels.add(h.binding.text.text);return labels;}
 }
 static class ListRow{final ArrayObjectAdapter adapter;ListRow(ArrayObjectAdapter a){adapter=a;}ObjectAdapter getAdapter(){return adapter;}}
 static class ClassType{String getTypeId(){return "synthetic-category";}}
 static class Folder{
   final ClassType mType=new ClassType();final List<Filter> defs;
   Folder(List<Filter> defs){this.defs=defs;}
   List<Filter> getCategoryFilters(String type){return defs;}
   boolean hasCurrentCategoryProfile(){return true;}
   @@EXTEND@@
 }
 static class Recycler {
   boolean hasFocus(){return false;}
   Object getAdapter(){return this;}
   void postDelayed(Runnable callback,int delay){callback.run();}
   void scrollToPosition(int position){}
   void showHeader(){}
 }
 static class Progress {boolean isEmpty(){return false;}void showContent(){}void showEmpty(){}}
 static class FragmentTypeBinding{final View root=new View();final Recycler recycler=new Recycler();final Progress progressLayout=new Progress();View getRoot(){return root;}}
 static class Activity{View findViewById(int id){return new View();}}
 static class R{static class id{static final int recycler=1;}}
 static class Result{static Result empty(){return new Result();}}
 static class SiteViewModel{
   final List<Map<String,String>> queries=new ArrayList<>();
   void categoryContent(String key,String typeId,String page,boolean current,HashMap<String,String> filters){
     if(!key.equals("synthetic-site")||!typeId.equals("synthetic-category")||!page.equals("1")||!current)throw new AssertionError();
     queries.add(new HashMap<>(filters)); // inert exact request boundary
   }
 }
 static class CustomScroller{void beginFirstPage(){}boolean isLoading(){return false;}}
 static class TypeFragment{
   final FragmentTypeBinding mBinding=new FragmentTypeBinding();
   final SiteViewModel mViewModel=new SiteViewModel();
   final CustomScroller mScroller=new CustomScroller();
   final ArrayObjectAdapter mAdapter=new ArrayObjectAdapter();
   final Folder folder;
   List<Filter> mFilters;HashMap<String,String> mExtends;Object mLast;boolean filterVisible;int filterRevision=1;
   TypeFragment(Folder folder){this.folder=folder;mExtends=folder.getExtend();mFilters=folder.defs.stream().map(Filter::copy).toList();setFilters();toggleFilter(true);}
   View getView(){return mBinding.root;}boolean isHidden(){return false;}boolean getUserVisibleHint(){return true;}
   Activity getActivity(){return new Activity();}Folder getParent(){return folder;}
   String getKey(){return "synthetic-site";}String getTypeId(){return "synthetic-category";}
   void checkFilter(){}void setAdapter(Result result){throw new AssertionError("not current");}
   @@TYPE@@
   ArrayObjectAdapter row(int i){return ((ListRow)mAdapter.get(i)).adapter;}
 }
 static Filter filter(String key,String init,String...pairs){
   var f=new Filter();f.key=key;f.name=key;f.init=init;f.value=new ArrayList<>();
   for(int i=0;i<pairs.length;i+=2)f.value.add(Value.create(pairs[i],pairs[i+1]));
   return f;
 }
 static class Fixture{
   final TypeFragment fragment;
   ArrayObjectAdapter row;
   Fixture(String init,boolean duplicate){
      Filter f=duplicate?filter("genre",init,"A","shared","B"," shared ","C","other"):filter("genre",init,"A","shared","C","other");
      var year=filter("year","2020","2020","2020","2021","2021");
      fragment=new TypeFragment(new Folder(List.of(f,year)));row=fragment.row(0);
   }
   void click(int i){row.click(i);}
   void rebuild(){fragment.toggleFilter(false);fragment.toggleFilter(true);row=fragment.row(0);}
   Map<String,String> sent(){return fragment.mViewModel.queries.isEmpty()?new HashMap<>(fragment.mExtends):fragment.mViewModel.queries.getLast();}
   List<String> displayed(){return row.checked();}
   boolean agrees(String wanted,List<String> labels){return Objects.equals(sent().get("genre"),wanted)&&sent().get("year").equals("2020")&&displayed().equals(labels);}
 }
 static int total,passed;
 static void check(String label,Fixture f,String wanted,List<String> labels){
    total++;boolean okay=f.agrees(wanted,labels);
    if(okay)passed++;
    System.out.println((okay?"PASS ":"FAIL ")+label+" rendered="+f.displayed()+" requested="+f.sent().get("genre")+" other_filter_preserved="+"2020".equals(f.sent().get("year")));
 }
 public static void main(String[] args){
   var f1=new Fixture("shared",false);f1.click(0);check("ordinary_unique_toggle_off",f1,null,List.of());
   var f2=new Fixture("shared",false);f2.click(1);check("ordinary_unique_other_value",f2,"other",List.of("C"));
   var f3=new Fixture("shared",true);check("ordinary_alias_initial_selects_first",f3,"shared",List.of("A"));
   f3.click(0);check("ordinary_alias_toggle_off_removes_all_displayed_selection",f3,null,List.of());
   f3.click(1);check("ordinary_alias_after_clear_selects_the_clicked_label",f3,"shared",List.of("B"));
   var f4=new Fixture("shared",true);f4.click(1);check("ordinary_alias_switch_to_other_label",f4,"shared",List.of("B"));
   var f5=new Fixture(null,true);f5.click(1);check("ordinary_unfiltered_to_alias_single_visual_choice",f5,"shared",List.of("B"));
   var f6=new Fixture("shared",true);f6.click(2);check("ordinary_alias_to_different_value",f6,"other",List.of("C"));
   var f7=new Fixture(null,false);f7.click(0);check("ordinary_unfiltered_unique_select",f7,"shared",List.of("A"));
   var f8=new Fixture("shared",true);f8.click(1);f8.click(1);check("ordinary_alias_switch_then_cancel",f8,null,List.of());
   var f9=new Fixture(null,true);f9.click(1);f9.rebuild();check("ordinary_reopen_filter_retains_actual_alias",f9,"shared",List.of("B"));
   f9.click(1);check("ordinary_reopened_alias_cancel",f9,null,List.of());
   var f10=new Fixture("shared",true);f10.click(1);
   f10.fragment.row(1).click(1);
   total++;boolean otherRow=f10.sent().equals(Map.of("genre","shared","year","2021"))&&f10.displayed().equals(List.of("B"));
   if(otherRow)passed++;System.out.println((otherRow?"PASS ":"FAIL ")+"ordinary_second_filter_independent");
   var f11=new Fixture("shared",true);int queries=f11.fragment.mViewModel.queries.size();
   f11.fragment.setClick(f11.row,"genre",Value.create("retired","shared"));
   total++;boolean missing=f11.displayed().equals(List.of("A"))&&"shared".equals(f11.sent().get("genre"))&&f11.fragment.mViewModel.queries.size()==queries;
   if(missing)passed++;System.out.println((missing?"PASS ":"FAIL ")+"defensive_clicked_object_not_in_live_row_rejected");
   var blank=new TypeFragment(new Folder(List.of(filter("genre",null,"All","","Drama","d"))));var blankRow=blank.row(0);
   blankRow.click(0);total++;boolean blankSelected=blankRow.checked().equals(List.of("All"))&&blank.mViewModel.queries.getLast().containsKey("genre")&&blank.mViewModel.queries.getLast().get("genre").isEmpty();
   if(blankSelected)passed++;System.out.println((blankSelected?"PASS ":"FAIL ")+"ordinary_literal_empty_value_preserved");
   blankRow.click(0);total++;boolean blankOff=blankRow.checked().isEmpty()&&!blank.mViewModel.queries.getLast().containsKey("genre");
   if(blankOff)passed++;System.out.println((blankOff?"PASS ":"FAIL ")+"ordinary_literal_empty_value_cancel");
   var equalLabels=new TypeFragment(new Folder(List.of(filter("genre",null,"Same","shared","Same"," shared "))));var equalRow=equalLabels.row(0);
   equalRow.click(1);total++;boolean exactRow=!((Value)equalRow.get(0)).isSelected()&&((Value)equalRow.get(1)).isSelected()&&equalLabels.mViewModel.queries.getLast().equals(Map.of("genre","shared"));
   if(exactRow)passed++;System.out.println((exactRow?"PASS ":"FAIL ")+"ordinary_same_label_and_value_actual_row_identity");

   var d=new TypeFragment(new Folder(List.of(filter("genre","shared","Primary","shared","Other","other"),filter("genre","shared","Alias","shared","Third","third"),filter("year","2020","2020","2020","2021","2021"))));
   var r1=d.row(0);var r2=d.row(1);
   total++;boolean init=r1.checked().equals(List.of("Primary"))&&r2.checked().isEmpty()&&"shared".equals(d.mExtends.get("genre"));
   if(init)passed++;System.out.println((init?"PASS ":"FAIL ")+"same_key_initial_first_matching_option");
   r1.click(0);
   boolean cleared=r1.checked().isEmpty()&&r2.checked().isEmpty()&&!d.mViewModel.queries.getLast().containsKey("genre")&&d.mViewModel.queries.size()==1;
   total++;if(cleared)passed++;
   System.out.println((cleared?"PASS ":"FAIL ")+"same_key_multiple_rows_clear first="+r1.checked()+" second="+r2.checked()+" query="+d.mViewModel.queries.getLast().get("genre"));
   var e=new TypeFragment(new Folder(List.of(filter("genre","shared","Primary","shared","Other","other"),filter("genre","shared","Alias","shared","Third","third"),filter("year","2020","2020","2020","2021","2021"))));
   var e1=e.row(0);var e2=e.row(1);e2.click(1);
   boolean switched=e1.checked().isEmpty()&&e2.checked().equals(List.of("Third"))&&"third".equals(e.mViewModel.queries.getLast().get("genre"))&&e.mViewModel.queries.size()==1&&"2020".equals(e.mViewModel.queries.getLast().get("year"));
   total++;if(switched)passed++;
   System.out.println((switched?"PASS ":"FAIL ")+"same_key_multiple_rows_switch first="+e1.checked()+" second="+e2.checked()+" query="+e.mViewModel.queries.getLast().get("genre"));
   var h=new TypeFragment(new Folder(List.of(filter("genre","shared","Primary","shared"),filter("genre","shared","Alias","shared"))));
   var original=h.row(1);original.click(0);
   h.toggleFilter(false);h.toggleFilter(true);
   total++;boolean retained=h.row(0).checked().isEmpty()&&h.row(1).checked().equals(List.of("Alias"))&&h.mViewModel.queries.getLast().equals(Map.of("genre","shared"));
   if(retained)passed++;System.out.println((retained?"PASS ":"FAIL ")+"same_key_switch_alias_reopen");
   int queryCount=h.mViewModel.queries.size();original.click(0);
   total++;boolean retired=h.mViewModel.queries.size()==queryCount;
   if(retired)passed++;System.out.println((retired?"PASS ":"FAIL ")+"retired_filter_panel_still_refuses_its_old_row_click");
   h.row(1).click(0);
   total++;boolean cancel=h.row(0).checked().isEmpty()&&h.row(1).checked().isEmpty()&&h.mViewModel.queries.getLast().isEmpty();
   if(cancel)passed++;System.out.println((cancel?"PASS ":"FAIL ")+"same_key_reopened_alias_cancel");
   var second=new TypeFragment(new Folder(List.of(filter("genre","onlySecond","None","one"),filter("genre","onlySecond","Match","onlySecond"),filter("year","one","Year","one"))));
   total++;boolean fallback=second.row(0).checked().isEmpty()&&second.row(1).checked().equals(List.of("Match"))&&second.row(2).checked().equals(List.of("Year"))&&second.mExtends.equals(Map.of("genre","onlySecond","year","one"));
   if(fallback)passed++;System.out.println((fallback?"PASS ":"FAIL ")+"same_key_default_first_matching_row_not_first_row");
   var distinct=new TypeFragment(new Folder(List.of(filter("genre","x","Genre","x"),filter("year","x","Year","x"))));
   distinct.row(0).click(0);
   total++;boolean independent=distinct.row(0).checked().isEmpty()&&distinct.row(1).checked().equals(List.of("Year"))&&distinct.mViewModel.queries.getLast().equals(Map.of("year","x"));
   if(independent)passed++;System.out.println((independent?"PASS ":"FAIL ")+"different_keys_with_same_value_remain_independent");
   System.out.println("TV_FILTER_ALIAS_LOCAL "+passed+"/"+total+" not_android=true");
   if(total!=passed)System.exit(2);
 }
}
'''
code=code.replace("@@VALUE@@","\n".join(extract(value,m) for m in val_methods)).replace("@@FILTER@@","\n".join(extract(filter_,m) for m in filter_methods)).replace("@@TYPE@@",tv_methods).replace("@@EXTEND@@",extract(folder,"private HashMap<String, String> getExtend() {")).replace("@@PRESENTER@@",fp)
code=code.replace("@Nullable ","").replace("@NonNull ","").replace("@NonNull\n","")
assert "@@" not in code
with tempfile.TemporaryDirectory(prefix="tv-filter-alias-") as d:
    path=Path(d)/"Harness.java";path.write_text(code)
    subprocess.run(["java","-XX:-UsePerfData","-m","jdk.compiler/com.sun.tools.javac.Main","-d",d,str(path)],check=True,timeout=30)
    raise SystemExit(subprocess.run(["java","-XX:-UsePerfData","-cp",d,"Harness"],timeout=10).returncode)
