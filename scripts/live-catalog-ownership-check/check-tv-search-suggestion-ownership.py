# SPDX-License-Identifier: GPL-3.0-only
"""Execute the Leanback search callbacks and word-row binding without network or Android."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'app/src/leanback/java/com/fongmi/android/tv/ui'


def source_methods(path, required, optional=()):
    text = path.read_text(encoding='utf-8')
    out = []
    for name in (*required, *optional):
        hit = re.findall(r'(?ms)^    (?:private |protected |public )?(?:static )?[\w<>]+ '
                         + name + r'\([^\n]*\) \{.*?^    \}', text)
        if (len(hit) != 1 and name in required) or len(hit) > 1:
            raise ValueError(f'{path.name}: {name} ({len(hit)} declarations)')
        out.extend(hit)
    return '\n'.join(out)


actor_source = UI / 'activity/SearchActivity.java'
actor = source_methods(actor_source, ('empty', 'getWord', 'getHot', 'getSuggest', 'getCallback', 'setAdapter',
                                       'onItemClick', 'onDestroy'),
                       ('cancelWordCall', 'requestWords', 'ownsWords', 'showWords', 'onWordClick'))
model = actor_source.read_text(encoding='utf-8')
selection = 'onWordClick' if ' void onWordClick(' in model else 'onItemClick'
fields = '\n'.join(re.findall(r'(?m)^    private (?:static )?(?:Call|long|boolean) (?:mWord|sHot)\w+;',model))
adapter = source_methods(UI / 'adapter/WordAdapter.java', ('onBindViewHolder',))

JAVA = r'''
import java.io.*;
import java.util.*;
import java.util.function.Consumer;

class SearchOwnership {
    @interface NonNull {}
    static final class View {
        Consumer<View> click;
        String text="";
        void setText(String s){text=s;}
        void setOnClickListener(Consumer<View> c){click=c;}
        void tap(){click.accept(this);}
    }
    static final class R {static final class string {static final int search_hot=1,search_suggest=2;}}
    static final class Uri {static String encode(String s){return s;}}
    static final class ZhuToPin {static String get(String s){return s;}}
    static final class HttpHeaders {static final String REFERER="Referer";}
    static final class TextUtils {static boolean isEmpty(String s){return s==null||s.isEmpty();}}
    static final class Setting {
        static String hot;
        static int writes;
        static String getHot(){return hot;}
        static void putHot(String s){hot=s;writes++;}
    }
    static final class App {
        static final ArrayDeque<Runnable> tasks=new ArrayDeque<>();
        static void post(Runnable r){tasks.add(r);}
        static void flush(){while(!tasks.isEmpty())tasks.remove().run();}
    }
    static final class ResponseBody {
        final String value;
        boolean read;
        ResponseBody(String s){value=s;}
        String string(){if(read)throw new AssertionError("response read twice");read=true;return value;}
    }
    static final class Response implements AutoCloseable {
        final boolean successful;
        final ResponseBody body;
        boolean closed;
        Response(int status,String s){successful=status==200;body=s==null?null:new ResponseBody(s);}
        boolean isSuccessful(){return successful;}
        ResponseBody body(){return body;}
        public void close(){closed=true;}
    }
    static class Callback {
        public void onResponse(Call call,Response response) throws IOException {}
        public void onFailure(Call call,IOException e) {}
    }
    static final class Call {
        final String query;Callback cb;boolean cancelled;
        Call(String query){this.query=query;}
        void enqueue(Callback c){cb=c;}
        void cancel(){cancelled=true;}
        Response deliver(int status,String data) throws IOException {
            // The response may already have been delivered/queued when cancel() wins the race.
            Response r=new Response(status,data);
            cb.onResponse(this,r);return r;
        }
    }
    static final class OkHttp {
        static final List<Call> calls=new ArrayList<>();
        static Call newCall(String url){return make(url.substring(url.indexOf("key=")+4));}
        static Call newCall(String url,Map<String,String> headers){return make("");}
        static Call make(String query){Call c=new Call(query);calls.add(c);return c;}
    }
    static final class Word {
        final List<Data> data;
        Word(String raw){data=raw==null||raw.isEmpty()?List.of():List.of(new Data(raw));}
        static Word objectFrom(String raw){return new Word(raw);}
        List<Data> getData(){return data;}
        record Data(String title){String getTitle(){return title;}}
    }
    static final class WordAdapter {
        List<Word.Data> displayed=List.of();
        final ArrayDeque<Runnable> commits=new ArrayDeque<>();
        boolean defer;
        void setItems(List<Word.Data> data){setItems(data,()->{});}
        void setItems(List<Word.Data> data,Runnable end){
            Runnable r=()->{displayed=data;end.run();};
            if(defer)commits.add(r);else r.run();
        }
        void clear(){setItems(List.of());}
        String first(){return displayed.isEmpty()?"":displayed.get(0).title();}
    }
    static class Base {
        boolean destroyed,finishing;
        boolean isDestroyed(){return destroyed;}
        boolean isFinishing(){return finishing;}
        protected void onDestroy(){destroyed=true;}
    }
    static final class Binding {
        static final class Keyword {String text="";String getText(){return text;}}
        static final class Label {int label;void setText(int i){label=i;}}
        static final class Mic {boolean destroyed;void destroy(){destroyed=true;}}
        final Keyword keyword=new Keyword();final Label word=new Label(); final Mic mic=new Mic();
    }
    static final class Harness extends Base {
        final Binding mBinding=new Binding();final WordAdapter mWordAdapter=new WordAdapter();
        final List<String> searches=new ArrayList<>();
        void setKeyword(String text){type(text);}
        void onSearch(){searches.add(mBinding.keyword.text);}
        void type(String text){mBinding.keyword.text=text;getWord(text);}
        void suggested(String title){ __SELECTION__(title); }
        String shown(){return mWordAdapter.first();}
        __FIELDS__
        __ACTOR__
    }
    static final class HolderBinding {
        final View text=new View();final View root=new View();View getRoot(){return root;}
    }
    static final class AdapterHarness {
        interface Listener {void onItemClick(String s);}
        final List<String> clicked=new ArrayList<>();
        final Listener listener=clicked::add;
        List<Word.Data> rows;
        Word.Data getItem(int position){return rows.get(position);}
        int getItemCount(){return rows.size();}
        static final class ViewHolder {
            final HolderBinding binding=new HolderBinding();int pos=0;
            int getBindingAdapterPosition(){return pos;}
        }
        __ADAPTER__
    }
    interface Case {void run(Harness h) throws Exception;}
    static void eq(Object a,Object b){if(!Objects.equals(a,b))throw new AssertionError(a+" != "+b);}
    static Call last(){return OkHttp.calls.get(OkHttp.calls.size()-1);}
    static void reply(Call c,String data) throws IOException {c.deliver(200,data);App.flush();}
    static int passed,total;
    static void run(String label,Case c){
        App.tasks.clear();OkHttp.calls.clear();Setting.hot="CACHED_HOT";Setting.writes=0;
        total++;
        try{c.run(new Harness());passed++;}
        catch(AssertionError ex){System.out.println("FAIL "+label+" "+ex.getMessage());}
        catch(Exception e){System.out.println("FAIL "+label+" "+e.getClass().getSimpleName());}
    }
    public static void main(String[] args){
        run("late-query-does-not-replace-latest",h->{
            h.type("a");Call a=last();h.type("b");Call b=last();reply(b,"B");reply(a,"A");eq(h.shown(),"B");});
        run("no-old-query-while-new-loading",h->{
            h.type("a");Call a=last();h.type("b");reply(a,"A");eq(h.shown(),"");});
        run("same-query-new-owner-A-B-A",h->{
            h.type("a");Call first=last();h.type("b");h.type("a");Call third=last();reply(third,"NEW-A");reply(first,"OLD-A");eq(h.shown(),"NEW-A");});
        run("late-hot-cannot-replace-suggestions-or-cache",h->{
            h.type("");Call hot=last();h.type("b");reply(last(),"B");reply(hot,"STALE-HOT");eq(h.shown(),"B");eq(Setting.hot,"CACHED_HOT");});
        run("fresh-hot-cache-appears-before-network",h->{h.type("");eq(h.shown(),"CACHED_HOT");reply(last(),"NEW-HOT");eq(h.shown(),"NEW-HOT");eq(Setting.writes,1);});
        run("concurrent-hot-screens-share-the-newest-good-cache",a->{
            a.type("");Call old=last();Harness b=new Harness();b.type("");reply(last(),"NEW-HOT");reply(old,"OLD-HOT");
            eq(a.shown(),"NEW-HOT");eq(b.shown(),"NEW-HOT");eq(Setting.hot,"NEW-HOT");eq(Setting.writes,1);});
        run("other-screen-failure-does-not-discard-valid-hot-results",a->{
            a.type("");Call old=last();Harness b=new Harness();b.type("");last().deliver(503,"UNAVAILABLE");App.flush();reply(old,"VALID-HOT");
            eq(a.shown(),"VALID-HOT");eq(Setting.hot,"VALID-HOT");eq(Setting.writes,1);});
        run("cached-commit-does-not-rearm-clicks-after-same-query-refresh",h->{
            h.mWordAdapter.defer=true;h.type("");reply(last(),"LIVE-HOT");h.mWordAdapter.commits.remove().run();
            eq(h.shown(),"CACHED_HOT");h.suggested("CACHED_HOT");eq(h.searches,List.of());
            h.mWordAdapter.commits.remove().run();h.suggested("LIVE-HOT");eq(h.searches,List.of("LIVE-HOT"));});
        run("late-suggestions-cannot-replace-hot",h->{
            h.type("a");Call a=last();h.type("");reply(a,"A");eq(h.shown(),"CACHED_HOT");});
        run("already-posted-old-result-cannot-publish",h->{
            h.type("a");last().deliver(200,"A");h.type("b");App.flush();eq(h.shown(),"");});
        run("replaced-network-call-cancelled",h->{ h.type("a");Call a=last();h.type("b");eq(a.cancelled,true);eq(last().cancelled,false);});
        run("owner-response-body-is-closed-even-on-http-error",h->{
            h.type("");Response invalid=last().deliver(503,"ERROR-DATA");App.flush();eq(h.shown(),"CACHED_HOT");eq(Setting.writes,0);eq(invalid.closed,true);});
        run("finishing-activity-ignores-result",h->{h.type("a");h.finishing=true;reply(last(),"A");eq(h.shown(),"");});
        run("destroy-cancels-and-invalidates-queued-result",h->{
            h.type("a");Call a=last();a.deliver(200,"A");h.onDestroy();App.flush();eq(h.shown(),"");eq(a.cancelled,true);eq(h.mBinding.mic.destroyed,true);});
        run("trim-matches-search-and-hot-mode",h->{h.type("   ");eq(last().query,"");eq(h.shown(),"CACHED_HOT");h.type(" xy ");eq(last().query,"xy");});
        run("stale-visible-row-not-selectable-during-replacement",h->{
            h.type("a");reply(last(),"A");h.mWordAdapter.defer=true;h.type("b");eq(h.shown(),"A");h.suggested("A");eq(h.searches,List.of());});
        run("old-list-diff-does-not-rearm-clicks",h->{
            h.mWordAdapter.defer=true;h.type("a");reply(last(),"A");h.type("b");h.mWordAdapter.commits.remove().run();
            while (h.shown().isEmpty() && !h.mWordAdapter.commits.isEmpty()) h.mWordAdapter.commits.remove().run();
            eq(h.shown(),"A");h.suggested("A");eq(h.searches,List.of());});
        run("new-owned-row-selectable-after-commit",h->{h.type("b");reply(last(),"B");h.suggested("B");eq(h.searches,List.of("B"));});
        run("search-history-entry-remains-selectable-while-loading",h->{h.type("new");h.onItemClick("RECORDED");eq(h.searches,List.of("RECORDED"));});
        run("stale-bound-holder-does-not-send-old-or-new-text",h->{
            AdapterHarness a=new AdapterHarness();var v=new AdapterHarness.ViewHolder();a.rows=List.of(new Word.Data("OLD"));a.onBindViewHolder(v,0);
            a.rows=List.of(new Word.Data("FRESH"));v.binding.text.tap();eq(a.clicked,List.of());});
        run("detached-word-holder-is-inert",h->{
            AdapterHarness a=new AdapterHarness();var v=new AdapterHarness.ViewHolder();a.rows=List.of(new Word.Data("OLD"));a.onBindViewHolder(v,0);v.pos=-1;
            v.binding.text.tap();eq(a.clicked,List.of());});
        run("same-visible-word-keeps-working-after-diff",h->{
            AdapterHarness a=new AdapterHarness();var v=new AdapterHarness.ViewHolder();a.rows=List.of(new Word.Data("SAME"));a.onBindViewHolder(v,0);
            a.rows=List.of(new Word.Data("SAME"));v.binding.text.tap();eq(a.clicked,List.of("SAME"));});
        System.out.println("TV_SEARCH_SUGGESTION_OWNERSHIP "+passed+"/"+total+"; exact TV methods, synthetic requests, no device");
        if(passed!=total)System.exit(1);
    }
}
'''

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / 'SearchOwnership.java'
    p.write_text(JAVA.replace('__ACTOR__', actor).replace('__ADAPTER__', adapter)
                 .replace('__FIELDS__', fields).replace('__SELECTION__', selection), encoding='utf-8')
    raise SystemExit(subprocess.run([os.environ.get('JAVA', 'java'), p], timeout=35).returncode)
