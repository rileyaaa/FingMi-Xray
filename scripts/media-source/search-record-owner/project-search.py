from pathlib import Path
import re,sys
phase=sys.argv[1]
def source(name):return Path(phase+'/'+name+'.java').read_text()
def method(s,n,optional=False):
 m=re.search(r'^    (?:private|public|protected) (?:static )?[\w.<>]+ '+n+r'\(',s,re.M)
 if optional and not m:return ''
 assert m,n
 start=s.index('{',m.start());i=start+1;depth=1
 while depth:
  depth+=(s[i]=='{')-(s[i]=='}');i+=1
 return s[m.start():i]
s=source('SearchActivity');r=source('RecordAdapter');c=source('CollectActivity')
out=Path('project');out.mkdir(exist_ok=True)
p=out/'SearchProjection.java'
p.write_text('''
import java.util.*;
import org.json.*;
import com.fongmi.android.tv.utils.TvSearchRecords;
class SearchProjection {
 static class Setting{static String recent="",hot="";static String getKeyword(){return recent;}static void putKeyword(String s){recent=s;} static String getHot(){return hot;}static void putHot(String s){hot=s;}}
 static class TypeToken{static TypeToken getParameterized(Object a,Object b){return new TypeToken();}Object getType(){return null;}}
 // Real platform JSONArray reads the synthetic fixture; this is a Gson boundary double,
 // not a test of any provider's parser or library.
 static class Gson{
  @SuppressWarnings("unchecked") <T>T fromJson(String data,Object type){if(data.equals("null"))return null;try{var array=new JSONArray(data);List<String> rows=new ArrayList<>();for(int i=0;i<array.length();i++){Object v=array.opt(i);if(v==JSONObject.NULL)rows.add(null);else if(v instanceof String||v instanceof Number||v instanceof Boolean)rows.add(v.toString());else throw new IllegalArgumentException("bad old field");}return (T)rows;}catch(JSONException e){throw new IllegalArgumentException(e);}}
  String toJson(List<String> values){return new JSONArray(values).toString();}
 }
 static class App{static Gson gson(){return new Gson();}static int delayed;static void post(Runnable work,int ms){delayed++;}}
 static class Util{static void hideKeyboard(Object b){}}
 static class Call {}
 static class Word {
  record Data(String title){String getTitle(){return title==null?"":title;}}
  List<Data> data;Word(List<Data> d){data=d;}List<Data> getData(){return data;}
  static Word objectFrom(String s){return switch(s){case "valid"->new Word(List.of(new Data("Good")));case "late"->new Word(List.of(new Data("Later")));case "mixed"->new Word(Arrays.asList(null,new Data(""),new Data("  "),new Data("Good")));default->new Word(List.of());};}
 }
 static class WordAdapter{List<Word.Data> shown=new ArrayList<>();void setItems(List<Word.Data> rows,Runnable commit){shown=new ArrayList<>(rows);for(var row:shown)row.getTitle();commit.run();}}
 static class Text{String value="";Object getText(){return value;}void requestFocus(){}}
 static class Mic{void setFocusable(boolean b){}}
 static class Binding{Text keyword=new Text();Mic mic=new Mic();}
 static class Base{void onResume(){}}
 static long sHotSaved=0;
 Call mWordCall=new Call();long mWordRevision=1,mWordRender;boolean mWordSelectionReady;
 Binding mBinding=new Binding();WordAdapter mWordAdapter=new WordAdapter();
 boolean isFinishing(){return false;}boolean isDestroyed(){return false;}
 static class SettingsHost {void onResume(){}}
 static class RecordAdapter{
  List<String> mItems=getItems();long generation;int notifications;
  interface Listener{void onDataChanged(int n);} Listener listener=n->{};
  void notifyDataSetChanged(){notifications++;} int getItemCount(){return mItems.size();}
'''+method(r,"getItems")+"\n"+method(r,"reload",True)+"\n"+method(r,"checkToAdd",True)+"\n"+method(r,"add",True)+'''
 }
 static class CollectActivity{
  String keyword;String getKeyword(){return keyword;}static int opens;
  static void start(Object activity,String s){opens++;}
 '''+method(c,"saveKeyword")+'''
 }
 RecordAdapter mRecordAdapter=new RecordAdapter();
 boolean empty(){return mBinding.keyword.value.trim().isEmpty();}
'''+method(s,"ownsWords")+"\n"+method(s,"setAdapter")+"\n"+method(s,"usableWords",True)+"\n"+method(s,"showWords")+"\n"+method(s,"onSearch").replace("@Override","")+"\n"+method(s,"onResume").replace("super.onResume();","") +'''
 void deliver(String data,String q,long request){mBinding.keyword.value=q;Call call=mWordCall;setAdapter(call,data,q,mWordRevision,request);}
 void renderCache(){'''+("showWords(usableWords(Setting.getHot()), \"\", mWordRevision);" if "usableWords" in s else "showWords(Setting.getHot(), \"\", mWordRevision);")+'''}
}''')
