#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run the production category entry, site dispatch and task runner.

Android lifecycle and executor time are controlled. The HTTP provider is genuine
loopback only; no network configuration or external address is accepted.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"


def methods(source, *names):
    selected = []
    for name in names:
        matches = re.findall(r"(?ms)^    (?:public|private|protected) [^\n]*?\b" + name
                             + r"\([^;\n]*\)(?: throws Exception)? \{.*?^    \}", source)
        if not matches:
            raise ValueError(name)
        selected.extend(matches)
    return "\n".join(selected)


def projection():
    vm = (ROOT / "model/SiteViewModel.java").read_text()
    api = (ROOT / "api/SiteApi.java").read_text()
    owner = re.findall(r"(?ms)^    private record CategoryOwner\(.*?^    \}", vm)
    return """
package com.fongmi.android.tv.model;

import com.github.catvod.utils.Task;
import com.google.gson.Gson;
import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

public final class CategoryOwnerWitness {
    @interface NonNull {}
    record Config(String id) {}
    record Result(String body) { static Result empty(){return new Result("");} }
    static class MutableLiveData<T> {
        final List<T> changes=new ArrayList<>();
        void setValue(T value){changes.add(value);}
    }
    static class Constant {static final long TIMEOUT_VOD=15000;}
    static class Util {
        static boolean tv=true;
        static boolean isLeanback(){return tv;}
        static final int URL_SAFE=0;
        static String base64(String value,int ignored){return Base64.getUrlEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_8));}
    }
    static class VodConfig {
        static final VodConfig catalog=new VodConfig();
        Config profile;
        Site site;
        static VodConfig get(){return catalog;}
        Site getSite(String key){return site!=null&&key.equals(site.getKey())?site:new Site("", "", false, 1);}
        Config getSelectedConfig(){return profile;}
    }
    record Site(String key,String path,boolean plugin,int type) {
        String getKey(){return key;}
        boolean isEmpty(){return key.isEmpty();}
        int getType(){return type;}
        Site recent(){return this;}
        Site spider(){return this;}
        String categoryContent(String tid,String page,boolean filter,HashMap<String,String> extend){
            String snapshot=App.gson().toJson(extend);
            extend.put("provider_mutation","owned_by_provider");
            return "spider:"+tid+":"+page+":"+filter+":"+snapshot;
        }
    }
    static class App {
        static final Gson gson=new Gson();
        static Gson gson(){return gson;}
        static final Deque<Runnable> delivered=new ArrayDeque<>();
        static void post(Runnable action){delivered.addLast(action);}
    }
    static class ArrayMap<K,V> extends LinkedHashMap<K,V> {}
    static class SpiderDebug {static void log(String event,String format,Object...args){}}
    static class SiteApi {
        static boolean isSpider(Site site){return site.plugin();}
        static Result readSpiderResult(String style,String raw){return new Result(raw);}
        static String ac(int type){return type==1?"detail":"list";}
        static Result callResult(Site site,ArrayMap<String,String> params,String action) throws Exception {
            StringJoiner query=new StringJoiner("&");
            params.forEach((k,v)->query.add(k+"="+URLEncoder.encode(v,StandardCharsets.UTF_8)));
            URL url=URI.create("http://127.0.0.1:"+port+site.path()+"?"+query).toURL();
            var connection=(HttpURLConnection)url.openConnection(Proxy.NO_PROXY);
            connection.setConnectTimeout(2000);
            connection.setReadTimeout(2000);
            try {
                if(connection.getResponseCode()!=200) throw new IllegalStateException("synthetic provider unavailable");
                try(var input=connection.getInputStream()){
                    return new Result(new String(input.readAllBytes(),StandardCharsets.UTF_8));
                }
            } finally {connection.disconnect();}
        }
""" + methods(api, "categoryContent") + """
    }
    enum TaskType {RESULT}
    static class SiteViewModel {
        final MutableLiveData<Result> result=new MutableLiveData<>();
        final ViewModelTaskRunner<TaskType> tasks=new ViewModelTaskRunner<>(TaskType.class,App::post);
        int errors;
        void execute(TaskType type,MutableLiveData<Result> output,Callable<Result> call){
            tasks.execute(type,Constant.TIMEOUT_VOD,call,output::setValue,error->handleError(type,output,error));
        }
        void handleError(TaskType type,MutableLiveData<Result> output,Throwable error){errors++;}
""" + methods(vm, "categoryContent") + "\n".join(owner) + """
    }

    static int port, checks, failures;
    static final VodConfig catalog=VodConfig.get();
    static final List<String> requests=new CopyOnWriteArrayList<>();
    static final Site A=new Site("same-key","/a",false,1),B=new Site("same-key","/b",false,4);
    static void check(String id,boolean passed){
        checks++;
        if(!passed){failures++;System.out.println("CATEGORY_FAIL "+id);}
    }
    static SiteViewModel start(Site site){
        requests.clear();
        catalog.profile=new Config("same-profile-id");
        catalog.site=site;
        Util.tv=true;
        if(!Task.queued.isEmpty()||!App.delivered.isEmpty())throw new AssertionError("unsettled previous fixture");
        return new SiteViewModel();
    }
    static HashMap<String,String> filter(String value){
        return new HashMap<>(Map.of("genre",value));
    }
    static void flush(){
        while(!Task.queued.isEmpty())Task.run();
        while(!App.delivered.isEmpty())App.delivered.removeFirst().run();
    }
    static void page(SiteViewModel vm,String n,HashMap<String,String> filters){
        vm.categoryContent("same-key","films",n,true,filters);
    }
    static void normal() {
        var vm=start(A);
        page(vm,"1",filter("classic"));flush();
        check("actual provider receives page and original filters",
                requests.equals(List.of("/a:films:1:classic"))&&vm.result.changes.equals(List.of(new Result("/a"))));
        page(vm,"2",filter("classic"));flush();
        check("same catalog pages continue on same provider",
                requests.equals(List.of("/a:films:1:classic","/a:films:2:classic"))&&vm.result.changes.size()==2);
    }
    static void filterSnapshot(boolean plugin,boolean tv){
        var vm=start(plugin?new Site("same-key","/a",true,1):A);Util.tv=tv;
        var selections=filter("classic");
        page(vm,"2",selections);
        selections.put("genre","future");
        flush();
        if(plugin) check("spider sees the snapshot and cannot edit the TV controls",
                vm.result.changes.size()==1&&vm.result.changes.get(0).body().equals("spider:films:2:true:{\\"genre\\":\\"classic\\"}")
                &&selections.equals(filter("future")));
        else check("queued worker sees accepted filters tv="+tv,requests.equals(List.of("/a:films:2:classic")));
    }
    static void swap(String phase,boolean sameProfile,boolean sameSite) {
        var vm=start(A);
        page(vm,"7",filter("old"));
        if(!phase.equals("before"))Task.run(); // real loopback already completed, UI result still queued
        if(!sameProfile)catalog.profile=new Config("same-profile-id");
        if(!sameSite)catalog.site=B;
        flush();
        if(phase.equals("before"))check("retired request never reaches another provider",requests.isEmpty());
        else check("already admitted worker used captured provider",requests.equals(List.of("/a:films:7:old")));
        check("retired results/errors never publish "+phase+" sameProfile="+sameProfile+" sameSite="+sameSite,
                vm.result.changes.isEmpty()&&vm.errors==0);
        page(vm,"1",filter("new"));flush();
        check("a request after catalog switch remains functional",!requests.isEmpty()&&requests.get(requests.size()-1)
                .equals((sameSite?"/a":"/b")+":films:1:new")&&vm.result.changes.size()==1);
    }
    static void races(){
        var vm=start(A);
        page(vm,"1",filter("cancelled"));
        page(vm,"2",filter("desired"));flush();
        check("superseded request never sends",requests.equals(List.of("/a:films:2:desired"))&&vm.result.changes.size()==1);
        vm=start(A);
        page(vm,"1",filter("late"));
        Task.run();
        page(vm,"2",filter("new"));
        flush();
        check("already queued late callback cannot append old page",
                requests.equals(List.of("/a:films:1:late","/a:films:2:new"))&&vm.result.changes.size()==1);
        vm=start(A);
        page(vm,"503",filter("offline"));flush();
        check("current errors still report normally",requests.equals(List.of("/a:films:503:offline"))&&vm.errors==1);
        vm=start(A);
        page(vm,"503",filter("offline"));Task.run();catalog.site=B;flush();
        check("retired provider error does not report for new source",vm.errors==0&&vm.result.changes.isEmpty());
        vm=start(A);
        page(vm,"1",null);
        flush();
        check("a restored view without optional filters still loads",requests.equals(List.of("/a:films:1:none"))
                &&vm.result.changes.equals(List.of(new Result("/a")))&&vm.errors==0);
        vm=start(null);
        page(vm,"1",filter("missing"));catalog.site=B;flush();
        check("missing site ends without borrowing a later provider",requests.isEmpty()&&vm.result.changes.equals(List.of(Result.empty())));
    }
    public static void main(String... args) throws Exception {
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",exchange->{
            try(exchange) {
                String path=exchange.getRequestURI().getPath();
                var params=new HashMap<String,String>();
                for(String field:exchange.getRequestURI().getRawQuery().split("&")){
                    String[] parts=field.split("=",2);
                    params.put(parts[0],URLDecoder.decode(parts[1],StandardCharsets.UTF_8));
                }
                String encoded=params.getOrDefault("f",params.get("ext"));
                if(params.containsKey("ext"))encoded=new String(Base64.getUrlDecoder().decode(encoded),StandardCharsets.UTF_8);
                var category=App.gson().fromJson(encoded,com.google.gson.JsonObject.class);
                String genre=category==null||!category.has("genre")?"none":category.get("genre").getAsString();
                requests.add(path+":"+params.get("t")+":"+params.get("pg")+":"+genre);
                byte[] body=path.getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(params.get("pg").equals("503")?503:200,body.length);
                exchange.getResponseBody().write(body);
            }
        });
        server.start();
        port=server.getAddress().getPort();
        try {
            normal();
            filterSnapshot(true,true);
            filterSnapshot(false,true);
            filterSnapshot(false,false);
            swap("before",false,false);
            swap("after",false,false);
            swap("before",true,false);
            swap("after",false,true);
            races();
        } finally {server.stop(0);}
        System.out.println("CATEGORY_REQUEST_OWNER "+(checks-failures)+"/"+checks+" loopback/JVM assertions");
        if(failures!=0)System.exit(1);
    }
}
"""


TASK = """
package com.github.catvod.utils;
import com.google.common.util.concurrent.*;
import java.util.*;
import java.util.concurrent.Callable;
import java.util.function.Consumer;
public final class Task {
    public static final Deque<Runnable> queued=new ArrayDeque<>();
    public static <R> ListenableFuture<R> submit(Callable<R> body,long timeoutMillis){
        var result=SettableFuture.<R>create();
        queued.addLast(()->{
            if(result.isCancelled())return;
            try{result.set(body.call());}catch(Exception error){result.setException(error);}
        });
        return result;
    }
    public static void run(){queued.removeFirst().run();}
    public static <R> FutureCallback<R> callback(Consumer<R> success,Consumer<Throwable> error){
        return new FutureCallback<>(){
            public void onSuccess(R value){success.accept(value);}
            public void onFailure(Throwable value){error.accept(value);}
        };
    }
}
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jdk", type=Path)
    parser.add_argument("classpath")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="category-owner-") as temp:
        work = Path(temp)
        main = work / "CategoryOwnerWitness.java"
        task = work / "Task.java"
        main.write_text(projection(), encoding="utf-8")
        task.write_text(TASK, encoding="utf-8")
        subprocess.run([args.jdk / "bin/javac", "--release", "17", "--add-modules", "jdk.httpserver",
                        "-cp", args.classpath, "-d", work, main, task, ROOT / "model/ViewModelTaskRunner.java"],
                       check=True, timeout=30)
        subprocess.run([args.jdk / "bin/java", "--add-modules", "jdk.httpserver", "-cp",
                        f"{work}:{args.classpath}", "com.fongmi.android.tv.model.CategoryOwnerWitness"],
                       check=True, timeout=30)
