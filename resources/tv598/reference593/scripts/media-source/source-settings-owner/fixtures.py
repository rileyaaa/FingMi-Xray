"""Ordinary Android/Glide/Room/Media3 boundary doubles. No SDK, device, network or private fixture.
All decisions under test are the actual TV Java classes and methods extracted by check.py.
"""
PICKER = {'android/app/Activity.java': 'package android.app;public class Activity{public static final int '
                              'RESULT_OK=-1,RESULT_CANCELED=0;}\n',
 'android/app/Dialog.java': 'package android.app; public class Dialog {public boolean showing=true; public boolean '
                            'isShowing(){return showing;} public android.view.Window getWindow(){return new '
                            'android.view.Window();}}',
 'android/content/ActivityNotFoundException.java': 'package android.content;public class ActivityNotFoundException '
                                                   'extends RuntimeException{}\n',
 'android/content/Intent.java': 'package android.content;\n'
                                'import android.net.Uri;\n'
                                'public class Intent {public Uri uri;public Uri getData(){return uri;}public Intent '
                                'setData(Uri u){uri=u;return this;}}',
 'android/net/Uri.java': 'package android.net;public class Uri {\n'
                         ' final String value;private Uri(String s){value=s;}public static Uri parse(String s){return '
                         'new Uri(s);}\n'
                         ' public String toString(){return value;}\n'
                         '}\n',
 'android/os/Bundle.java': 'package android.os;\n'
                           'public class Bundle {\n'
                           ' final java.util.HashMap<String,Object> values=new java.util.HashMap<>();\n'
                           ' public Bundle(){} public Bundle(Bundle other){values.putAll(other.values);}\n'
                           ' public void putInt(String k,int v){values.put(k,v);} public void putBoolean(String '
                           'k,boolean v){values.put(k,v);}\n'
                           ' public void putByteArray(String k,byte[] v){values.put(k,v);} public byte[] '
                           'getByteArray(String k){return (byte[])values.get(k);}\n'
                           ' public Object get(String k){return values.get(k);}\n'
                           '}\n',
 'android/text/TextUtils.java': 'package android.text;public class TextUtils {\n'
                                ' public static boolean equals(CharSequence a,CharSequence b){return '
                                'java.util.Objects.equals(a,b);}\n'
                                ' public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}\n'
                                '}\n',
 'android/view/View.java': 'package android.view;\n'
                           'public class View {\n'
                           ' public interface OnClickListener {void onClick(View v);}\n'
                           ' public OnClickListener listener;\n'
                           ' public boolean enabled=true;\n'
                           ' public void setOnClickListener(OnClickListener next){listener=next;}\n'
                           ' public boolean performClick(){if(!enabled||listener==null)return '
                           'false;listener.onClick(this);return true;}\n'
                           ' public void setEnabled(boolean value){enabled=value;}\n'
                           '}',
 'android/view/Window.java': 'package android.view; public class Window {public WindowManager.LayoutParams '
                             'getAttributes(){return new WindowManager.LayoutParams();} public void '
                             'setAttributes(WindowManager.LayoutParams attrs){}}',
 'android/view/WindowManager.java': 'package android.view; public interface WindowManager {class LayoutParams {public '
                                    'int width;}}',
 'android/view/inputmethod/EditorInfo.java': 'package android.view.inputmethod; public class EditorInfo{public static '
                                             'final int IME_ACTION_DONE=6;}',
 'androidx/activity/result/ActivityResult.java': 'package androidx.activity.result;\n'
                                                 'import android.content.Intent;\n'
                                                 'public record ActivityResult(int getResultCode,Intent getData){}\n',
 'androidx/activity/result/ActivityResultLauncher.java': 'package androidx.activity.result;\n'
                                                         'import java.util.function.Consumer;\n'
                                                         'public class ActivityResultLauncher<I> {\n'
                                                         ' public final Consumer<ActivityResult> result;\n'
                                                         ' public int launches;\n'
                                                         ' public ActivityResultLauncher(Consumer<ActivityResult> '
                                                         'r){result=r;}\n'
                                                         ' public void deliver(ActivityResult a){result.accept(a);}\n'
                                                         '}\n',
 'androidx/activity/result/contract/ActivityResultContracts.java': 'package androidx.activity.result.contract;public '
                                                                   'class ActivityResultContracts{public static class '
                                                                   'StartActivityForResult{}}',
 'androidx/annotation/NonNull.java': 'package androidx.annotation; public @interface NonNull{}',
 'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable{}',
 'androidx/fragment/app/DialogFragment.java': '\n'
                                              'package androidx.fragment.app;\n'
                                              'import android.app.Dialog;\n'
                                              'import android.content.Intent;\n'
                                              'import android.os.Bundle;\n'
                                              'import androidx.activity.result.ActivityResultLauncher;\n'
                                              'import '
                                              'androidx.activity.result.contract.ActivityResultContracts.StartActivityForResult;\n'
                                              'import java.util.function.Consumer;\n'
                                              'public class DialogFragment {\n'
                                              ' protected Bundle args;\n'
                                              ' protected FragmentActivity activity;\n'
                                              ' public boolean dismissed, stateSaved;\n'
                                              ' protected Dialog dialog;\n'
                                              ' public boolean isStateSaved(){return stateSaved;}\n'
                                              ' public Object getLayoutInflater(){return this;}\n'
                                              ' public Bundle getArguments(){return args;}\n'
                                              ' public void setArguments(Bundle b){args=b;}\n'
                                              ' public Bundle requireArguments(){if(args==null)throw new '
                                              'IllegalStateException();return args;}\n'
                                              ' public boolean isAdded(){return activity!=null&&!dismissed;}\n'
                                              ' public FragmentActivity requireActivity(){return activity;}\n'
                                              ' public FragmentActivity getActivity(){return activity;}\n'
                                              ' public Dialog getDialog(){return dialog;}\n'
                                              ' public Dialog onCreateDialog(Bundle state){return new Dialog();}\n'
                                              ' public void onSaveInstanceState(Bundle state){}\n'
                                              ' public void '
                                              'dismiss(){dismissed=true;if(dialog!=null)dialog.showing=false;}\n'
                                              ' public void show(FragmentActivity.Manager m,String '
                                              'tag){host(m,null);onStart();}\n'
                                              ' public void host(FragmentActivity.Manager m, Bundle '
                                              'saved){activity=m.activity;m.visible=this;dialog=onCreateDialog(saved);}\n'
                                              ' public void onStart(){if(dialog!=null)dialog.showing=true;}\n'
                                              ' public void onStop(){if(dialog!=null)dialog.showing=false;}\n'
                                              ' protected ActivityResultLauncher<Intent> '
                                              'registerForActivityResult(StartActivityForResult '
                                              'ignored,Consumer<androidx.activity.result.ActivityResult> '
                                              'onResult){return new ActivityResultLauncher<>(onResult);}\n'
                                              '}',
 'androidx/fragment/app/FragmentActivity.java': 'package androidx.fragment.app;\n'
                                                'public class FragmentActivity {public final Manager manager=new '
                                                'Manager(this);\n'
                                                ' public Manager getSupportFragmentManager(){return manager;}\n'
                                                ' public boolean isDestroyed(){return false;}\n'
                                                ' public boolean isFinishing(){return false;}\n'
                                                ' public static class Manager {public final FragmentActivity '
                                                'activity;\n'
                                                ' public Object visible;\n'
                                                ' public Manager(FragmentActivity a){activity=a;}\n'
                                                ' }\n'
                                                '}',
 'androidx/viewbinding/ViewBinding.java': 'package androidx.viewbinding;import android.view.View;public interface '
                                          'ViewBinding {View getRoot();}',
 'com/fongmi/android/tv/R.java': 'package com.fongmi.android.tv;\n'
                                 'public class R{ public static class string{public static final int '
                                 'dialog_edit=1,dialog_positive=2,dialog_source_edit_changed=3,error_file_open=4;} }',
 'com/fongmi/android/tv/api/config/LiveConfig.java': 'package com.fongmi.android.tv.api.config;public class '
                                                     'LiveConfig{public static String selected; public static String '
                                                     'getUrl(){return selected;}}',
 'com/fongmi/android/tv/api/config/VodConfig.java': 'package com.fongmi.android.tv.api.config;public class '
                                                    'VodConfig{public static String selected; public static String '
                                                    'getUrl(){return selected;}}',
 'com/fongmi/android/tv/api/config/WallConfig.java': 'package com.fongmi.android.tv.api.config;public class '
                                                     'WallConfig{public static String selected; public static String '
                                                     'getUrl(){return selected;}}',
 'com/fongmi/android/tv/bean/Config.java': 'package com.fongmi.android.tv.bean;\n'
                                           'import java.util.*;\n'
                                           'public class Config {\n'
                                           ' public record Key(int type,String url) {}\n'
                                           ' public static final Map<Key,Integer> rows=new HashMap<>();\n'
                                           ' public static final List<String> calls=new ArrayList<>();\n'
                                           ' private static int next;\n'
                                           ' public final int id,type;\n'
                                           ' public String name="";\n'
                                           ' private final String old;\n'
                                           ' public String value;\n'
                                           ' private Config(int id,int type,String '
                                           'url){this.id=id;this.type=type;this.old=url;value=url;}\n'
                                           ' public Config url(String url){value=url;return this;}\n'
                                           ' public String getUrl(){return value;}\n'
                                           ' public Config name(String s){name=s;return this;}\n'
                                           ' public static Config create(int type){return new Config(0,type,"");}\n'
                                           ' public static java.util.List<Config> getAll(int type){return '
                                           'rows.entrySet().stream().filter(e->e.getKey().type()==type).map(e->new '
                                           'Config(e.getValue(),type,e.getKey().url())).toList();}\n'
                                           ' public static Config find(String url,int type){\n'
                                           '  calls.add("FIND("+type+","+url+")");\n'
                                           '  int id=(url==null||url.isEmpty())?0:rows.computeIfAbsent(new '
                                           'Key(type,url),k->++next);\n'
                                           '  return new Config(id,type,url);\n'
                                           ' }\n'
                                           ' public static Config find(String url,String name,int type){var '
                                           'a=find(url,type);a.name=name;return a;}\n'
                                           ' public static void delete(String url,int '
                                           'type){calls.add("DELETE("+type+","+url+")");rows.remove(new '
                                           'Key(type,url));}\n'
                                           ' public Config update(){\n'
                                           '  calls.add("UPDATE("+type+","+old+","+value+")");\n'
                                           '  if(!value.isEmpty()){rows.remove(new Key(type,old));rows.put(new '
                                           'Key(type,value),id);}\n'
                                           '  return this;\n'
                                           ' }\n'
                                           ' public static void init(){rows.clear();calls.clear();next=0;for(int '
                                           'i=0;i<3;i++)find("synthetic:original-"+i,i);calls.clear();}\n'
                                           '}\n',
 'com/fongmi/android/tv/databinding/DialogConfigBinding.java': 'package com.fongmi.android.tv.databinding;\n'
                                                               'import android.view.View;\n'
                                                               'import androidx.viewbinding.ViewBinding;\n'
                                                               'import '
                                                               'com.fongmi.android.tv.ui.custom.CustomTextListener;\n'
                                                               'public class DialogConfigBinding implements '
                                                               'ViewBinding {\n'
                                                               ' public static class Text extends View {\n'
                                                               '  public String text="";\n'
                                                               '  public int caption, cursor;\n'
                                                               '  public Editor editor;\n'
                                                               '  public interface Editor {boolean handle(Text tx,int '
                                                               'action,Object event);}\n'
                                                               '  public void setOnEditorActionListener(Editor '
                                                               'c){editor=c;}\n'
                                                               '  public void '
                                                               'addTextChangedListener(CustomTextListener ignored){}\n'
                                                               '  public void setText(String v){text=v==null?"":v;}\n'
                                                               '  public void setText(int r){caption=r;}\n'
                                                               '  public String getText(){return text;}\n'
                                                               '  public void setSelection(int p){cursor=p;}\n'
                                                               '  public void append(String s){text+=s;}\n'
                                                               ' }\n'
                                                               ' public final View root=new View(),phone=new '
                                                               'View(),choose=new View(),negative=new View();\n'
                                                               ' public final Text positive=new Text(),text=new '
                                                               'Text(),name=new Text();\n'
                                                               ' public View getRoot(){return root;}\n'
                                                               ' public static DialogConfigBinding inflate(Object '
                                                               'i){return new DialogConfigBinding();}\n'
                                                               '}',
 'com/fongmi/android/tv/event/ServerEvent.java': 'package com.fongmi.android.tv.event;\n'
                                                 'public record ServerEvent(Type type,String name,String text){public '
                                                 'enum Type {SETTING,OTHER}}',
 'com/fongmi/android/tv/impl/ConfigListener.java': 'package com.fongmi.android.tv.impl;import '
                                                   'com.fongmi.android.tv.bean.Config;public interface '
                                                   'ConfigListener{void setConfig(Config config);}',
 'com/fongmi/android/tv/ui/activity/SettingActivity.java': 'package com.fongmi.android.tv.ui.activity;\n'
                                                           'import android.view.View;\n'
                                                           'import androidx.fragment.app.FragmentActivity;\n'
                                                           'import com.fongmi.android.tv.bean.Config;\n'
                                                           'import com.fongmi.android.tv.impl.ConfigListener;\n'
                                                           'import com.fongmi.android.tv.ui.dialog.ConfigDialog;\n'
                                                           'import java.util.*;\n'
                                                           'public class SettingActivity extends FragmentActivity '
                                                           'implements ConfigListener{\n'
                                                           ' public final List<Config> selected=new ArrayList<>();\n'
                                                           ' @Override public void setConfig(Config '
                                                           'config){selected.add(config);}\n'
                                                           ' public ConfigDialog open(int type,boolean edit){\n'
                                                           '  if (type==0) {if(edit)onVodEdit(null);else '
                                                           'onVod(null);}\n'
                                                           '  else if (type==1) {if(edit)onLiveEdit(null);else '
                                                           'onLive(null);}\n'
                                                           '  else {if(edit)onWallEdit(null);else onWall(null);}\n'
                                                           '  return (ConfigDialog)manager.visible;\n'
                                                           ' }\n'
                                                           '\n'
                                                           '%s\n'
                                                           '}',
 'com/fongmi/android/tv/ui/custom/CustomTextListener.java': 'package com.fongmi.android.tv.ui.custom;public abstract '
                                                            'class CustomTextListener{public void '
                                                            'onTextChanged(CharSequence s,int a,int b,int c){}}',
 'com/fongmi/android/tv/ui/dialog/LocalConnectDialog.java': 'package com.fongmi.android.tv.ui.dialog;\n'
                                                            'import androidx.fragment.app.FragmentActivity;\n'
                                                            'public class LocalConnectDialog{\n'
                                                            ' public static int openings;\n'
                                                            ' public static void show(FragmentActivity a,String '
                                                            'type){openings++;}\n'
                                                            '}',
 'com/fongmi/android/tv/utils/FileChooser.java': 'package com.fongmi.android.tv.utils;\n'
                                                 'import android.content.Intent;\n'
                                                 'import android.net.Uri;\n'
                                                 'import androidx.activity.result.ActivityResultLauncher;\n'
                                                 'import java.util.function.Consumer;\n'
                                                 'import java.util.function.BooleanSupplier;\n'
                                                 'public class FileChooser {\n'
                                                 ' ActivityResultLauncher<Intent> launcher;\n'
                                                 ' public static FileChooser from(ActivityResultLauncher<Intent> '
                                                 'l){var f=new FileChooser();f.launcher=l;return f;}\n'
                                                 ' public void show(){if(failLaunch)throw new '
                                                 'IllegalStateException();launcher.launches++;}\n'
                                                 ' public static boolean failLaunch;\n'
                                                 ' public static Runnable pending;\n'
                                                 ' public static int published, staged;\n'
                                                 ' public static boolean isFileSource(Uri u){return '
                                                 'u!=null&&(u.toString().startsWith("file:")||u.toString().startsWith("content:"));}\n'
                                                 ' public static void getFileUri(Uri u,BooleanSupplier '
                                                 'current,Consumer<Uri> callback,Runnable failure){\n'
                                                 '  if(u==null||!current.getAsBoolean())return;\n'
                                                 '  staged++;\n'
                                                 '  '
                                                 'pending=()->{if(current.getAsBoolean()){published++;callback.accept(u);}};\n'
                                                 ' }\n'
                                                 '}\n',
 'com/fongmi/android/tv/utils/Notify.java': 'package com.fongmi.android.tv.utils;\n'
                                            'public class Notify {public static int count,last; public static void '
                                            'show(int id){count++;last=id;}}\n',
 'com/fongmi/android/tv/utils/PermissionUtil.java': 'package com.fongmi.android.tv.utils;\n'
                                                    'import java.util.function.*;\n'
                                                    'public class PermissionUtil {\n'
                                                    ' public static Runnable pending;\n'
                                                    ' public static boolean grant=true,defer;\n'
                                                    ' public static int requests;\n'
                                                    ' public static void requestFile(Object activity,BooleanSupplier '
                                                    'current,Consumer<Boolean> cb){\n'
                                                    '  if(!current.getAsBoolean())return;\n'
                                                    '  requests++;\n'
                                                    '  Runnable '
                                                    'action=()->{if(current.getAsBoolean())cb.accept(grant);};\n'
                                                    '  if(defer)pending=action;else action.run();\n'
                                                    ' }\n'
                                                    ' public static void requestFile(Object a,BooleanSupplier current,Consumer<Boolean> cb,Runnable failed){requestFile(a,current,cb);}\n'
                                                    '}\n',
 'com/fongmi/android/tv/utils/ResUtil.java': 'package com.fongmi.android.tv.utils; public class ResUtil{public static '
                                             'int getScreenWidth(){return 1920;}}',
 'com/fongmi/android/tv/utils/UrlUtil.java': 'package com.fongmi.android.tv.utils;import android.net.Uri;public class '
                                             'UrlUtil{public static String toLocalUrl(Uri u){return u.toString();}}',
 'com/google/android/material/dialog/MaterialAlertDialogBuilder.java': 'package '
                                                                       'com.google.android.material.dialog;import '
                                                                       'android.view.View;public class '
                                                                       'MaterialAlertDialogBuilder {public '
                                                                       'MaterialAlertDialogBuilder(Object context){} '
                                                                       'public MaterialAlertDialogBuilder setView(View '
                                                                       'v){return this;} public android.app.Dialog '
                                                                       'create(){return new android.app.Dialog();}}',
 'org/greenrobot/eventbus/EventBus.java': 'package org.greenrobot.eventbus;\n'
                                          'public class EventBus {\n'
                                          ' static final EventBus bus=new EventBus();\n'
                                          ' public static EventBus getDefault(){return bus;}\n'
                                          ' public void register(Object o){}\n'
                                          ' public void unregister(Object o){}\n'
                                          '}',
 'org/greenrobot/eventbus/Subscribe.java': 'package org.greenrobot.eventbus;public @interface Subscribe{ThreadMode '
                                           'threadMode();}',
 'org/greenrobot/eventbus/ThreadMode.java': 'package org.greenrobot.eventbus;public enum ThreadMode{MAIN}'}
# Ordinary picker reads the active row without inserting or updating one.
_key = "com/fongmi/android/tv/bean/Config.java"
PICKER[_key] = PICKER[_key].replace(
    " public Config url(String url){value=url;return this;}",
    " public int getId(){return id;}\n"
    " public static Config current(int type,String url,Integer activeId){return new Config(activeId==null ? rows.getOrDefault(new Key(type,url),0) : activeId,type,url);}\n"
    " public Config url(String url){value=url;return this;}")
for _type,_kind in enumerate(("Vod","Live","Wall")):
    _key = "com/fongmi/android/tv/api/config/" + _kind + "Config.java"
    _class = _kind + "Config"
    PICKER[_key] = (
        "package com.fongmi.android.tv.api.config;import com.fongmi.android.tv.bean.Config;"
        "public class " + _class + "{public static String selected;public static Integer activeId;"
        "public static String getUrl(){return selected;}public static " + _class + " get(){return new " + _class + "();}"
        "public Config getConfig(){return Config.current(" + str(_type) + ",selected,activeId);}}")

WALL = {'android/graphics/Bitmap.java': 'package android.graphics;import java.awt.image.BufferedImage;import java.io.*;\n'
                                 ' public class Bitmap{public enum CompressFormat{JPEG}public BufferedImage '
                                 'image;public Bitmap(BufferedImage i){image=i;}\n'
                                 ' public boolean compress(CompressFormat f,int q,OutputStream out){try{return '
                                 'javax.imageio.ImageIO.write(image,"png",out);}catch(IOException e){return false;}}\n'
                                 ' public void recycle(){}}\n',
 'android/graphics/BitmapFactory.java': 'package android.graphics;public class BitmapFactory{\n'
                                        ' public static class Options{public boolean inJustDecodeBounds;public String '
                                        'outMimeType;}\n'
                                        ' public static Bitmap decodeFile(String name,Options o){try{byte[] '
                                        'h=java.nio.file.Files.readAllBytes(java.nio.file.Path.of(name)); '
                                        'o.outMimeType=h.length>=3&&h[0]==\'G\'&&h[1]==\'I\'&&h[2]==\'F\'?"image/gif":"image/png";}catch(Exception '
                                        'e){} return null;}\n'
                                        '}',
 'android/media/MediaMetadataRetriever.java': 'package android.media;public class MediaMetadataRetriever implements '
                                              'AutoCloseable{\n'
                                              ' public static final int METADATA_KEY_HAS_VIDEO=17;public void '
                                              'setDataSource(String path){} public String extractMetadata(int '
                                              'k){return "no";}public void close(){}\n'
                                              '}',
 'android/text/TextUtils.java': 'package android.text; public class TextUtils {public static boolean '
                                'isEmpty(CharSequence x){return x==null || x.length()==0;}}',
 'android/view/View.java': 'package android.view;public class View{}',
 'androidx/annotation/NonNull.java': 'package androidx.annotation; public @interface NonNull {}',
 'com/bumptech/glide/Glide.java': 'package com.bumptech.glide;\n'
                                  ' import java.io.*;import android.graphics.Bitmap;import '
                                  'java.awt.image.BufferedImage;\n'
                                  ' public class Glide{\n'
                                  ' public static Runnable onDecoded;\n'
                                  ' public static Glide with(Object a){return new Glide();}public Glide '
                                  'asBitmap(){return this;}public Glide frame(int n){return this;}\n'
                                  ' File file;public Glide load(File f){file=f;return this;}public Glide override(int '
                                  'a,int b){return this;}public Glide skipMemoryCache(boolean b){return this;}\n'
                                  ' public Glide diskCacheStrategy(Object s){return this;}public Glide submit(){return '
                                  'this;}\n'
                                  ' public Bitmap get()throws IOException{\n'
                                  ' var in=javax.imageio.ImageIO.read(file);if(in==null)throw new IOException("bad '
                                  'image");\n'
                                  ' var rgb=new '
                                  'BufferedImage(in.getWidth(),in.getHeight(),BufferedImage.TYPE_INT_RGB);var '
                                  'g=rgb.createGraphics();g.drawImage(in,0,0,null);g.dispose();\n'
                                  ' Runnable hook=onDecoded;onDecoded=null;if(hook!=null)hook.run();return new '
                                  'Bitmap(rgb);}\n'
                                  '}',
 'com/bumptech/glide/load/engine/DiskCacheStrategy.java': 'package com.bumptech.glide.load.engine;public enum '
                                                          'DiskCacheStrategy{NONE}',
 'com/fongmi/android/tv/App.java': 'package com.fongmi.android.tv; public class App {\n'
                                   ' public static final java.util.ArrayDeque<Runnable> ui=new '
                                   'java.util.ArrayDeque<>();\n'
                                   ' public static Object get(){return new Object();} public static void post(Runnable '
                                   'r){ui.add(r);}\n'
                                   ' public static void drain(){while(!ui.isEmpty())ui.remove().run();}\n'
                                   '}',
 'com/fongmi/android/tv/R.java': 'package com.fongmi.android.tv; public class R {public static class string{public '
                                 'static int error_config_get=1,error_file_open=2;}}',
 'com/fongmi/android/tv/api/config/LiveConfig.java': 'package com.fongmi.android.tv.api.config;import '
                                                     'com.fongmi.android.tv.bean.Config;import '
                                                     'com.fongmi.android.tv.impl.Callback;\n'
                                                     ' public class LiveConfig extends BaseConfig {\n'
                                                     ' static final LiveConfig i=new LiveConfig();public static '
                                                     'LiveConfig get(){return i;}\n'
                                                     ' public static void load(Config selected,Callback cb){throw new '
                                                     'AssertionError("wrong type");} public String getWall(){return '
                                                     '"";}\n'
                                                     ' protected String getTag(){return "Live";} protected Config '
                                                     'defaultConfig(){return Config.wall();}\n'
                                                     ' protected void load(Config c){} protected boolean '
                                                     'isLoaded(){return false;}\n'
                                                     ' }',
 'com/fongmi/android/tv/api/config/VodConfig.java': 'package com.fongmi.android.tv.api.config;import '
                                                    'com.fongmi.android.tv.bean.Config;import '
                                                    'com.fongmi.android.tv.impl.Callback;\n'
                                                    ' public class VodConfig extends BaseConfig {\n'
                                                    ' static final VodConfig i=new VodConfig();public static VodConfig '
                                                    'get(){return i;}\n'
                                                    ' public static void load(Config selected,Callback cb){throw new '
                                                    'AssertionError("wrong type");} public String getWall(){return '
                                                    '"";}\n'
                                                    ' protected String getTag(){return "Vod";} protected Config '
                                                    'defaultConfig(){return Config.wall();}\n'
                                                    ' protected void load(Config c){} protected boolean '
                                                    'isLoaded(){return false;}\n'
                                                    ' }',
 'com/fongmi/android/tv/bean/Config.java': 'package com.fongmi.android.tv.bean; public class Config {\n'
                                           ' public final String key; public int writes; public Config(String '
                                           'key){this.key=key;}\n'
                                           ' public String getUrl(){return key;} public int getType(){return 2;} '
                                           'public String getDesc(){return key;} public boolean isEmpty(){return '
                                           'key.isEmpty();}\n'
                                           ' public String getNotice(){return null;} public void update(){writes++;}\n'
                                           ' public static Config wall(){return new Config("");}\n'
                                           '}',
 'com/fongmi/android/tv/bean/Live.java': 'package com.fongmi.android.tv.bean; public class Live {public final String '
                                         'owner;public Live(String owner){this.owner=owner;}}',
 'com/fongmi/android/tv/event/ConfigEvent.java': 'package com.fongmi.android.tv.event; public class ConfigEvent{\n'
                                                 ' public static int walls;public static void common(){}public static '
                                                 'void wall(){walls++;}\n'
                                                 '}',
 'com/fongmi/android/tv/impl/Callback.java': 'package com.fongmi.android.tv.impl;\n'
                                             '\n'
                                             'import androidx.annotation.NonNull;\n'
                                             '\n'
                                             'import java.io.IOException;\n'
                                             '\n'
                                             'import okhttp3.Call;\n'
                                             'import okhttp3.Response;\n'
                                             '\n'
                                             'public class Callback implements okhttp3.Callback {\n'
                                             '\n'
                                             '    public void success() {\n'
                                             '    }\n'
                                             '\n'
                                             '    public void success(String result) {\n'
                                             '    }\n'
                                             '\n'
                                             '    public void error() {\n'
                                             '    }\n'
                                             '\n'
                                             '    public void start() {\n'
                                             '    }\n'
                                             '\n'
                                             '    public void error(String msg) {\n'
                                             '    }\n'
                                             '\n'
                                             '    @Override\n'
                                             '    public void onFailure(@NonNull Call call, @NonNull IOException e) {\n'
                                             '    }\n'
                                             '\n'
                                             '    @Override\n'
                                             '    public void onResponse(@NonNull Call call, @NonNull Response '
                                             'response) throws IOException {\n'
                                             '    }\n'
                                             '}\n',
 'com/fongmi/android/tv/impl/ConfigListener.java': 'package com.fongmi.android.tv.impl; public interface '
                                                   'ConfigListener {void setConfig(com.fongmi.android.tv.bean.Config '
                                                   'c);}',
 'com/fongmi/android/tv/server/Server.java': 'package com.fongmi.android.tv.server; public class Server {private '
                                             'static final Server one=new Server(); public static Server get(){return '
                                             'one;} public void start(){}}',
 'com/fongmi/android/tv/setting/Setting.java': 'package com.fongmi.android.tv.setting; public class Setting {\n'
                                               ' public static volatile int mode,type;\n'
                                               ' public static int getWall(){return mode;} public static void '
                                               'putWall(int w){mode=w;}\n'
                                               ' public static int getWallType(){return type;} public static void '
                                               'putWallType(int t){type=t;}\n'
                                               '}',
 'com/fongmi/android/tv/utils/Notify.java': 'package com.fongmi.android.tv.utils; public class Notify{public static '
                                            'int notices;public static void show(int i){notices++;}public static void '
                                            'show(String s){}public static String getError(int i,Throwable e){return '
                                            '"fixture error";}}',
 'com/fongmi/android/tv/utils/PermissionUtil.java': 'package com.fongmi.android.tv.utils; import '
                                                    'java.util.function.*;public class PermissionUtil{\n'
                                                    ' public static Runnable pending;public static boolean '
                                                    'grant=true;\n'
                                                    ' public static void requestFile(Object host,BooleanSupplier '
                                                    'current,Consumer<Boolean> '
                                                    'cb){pending=()->{if(current.getAsBoolean())cb.accept(grant);};}\n'
                                                    ' public static void requestFile(Object a,BooleanSupplier current,Consumer<Boolean> cb,Runnable failed){requestFile(a,current,cb);}\n'
                                                    '}',
 'com/fongmi/android/tv/utils/ResUtil.java': 'package com.fongmi.android.tv.utils; public class ResUtil{public static '
                                             'int getScreenWidth(){return 100;}public static int '
                                             'getScreenHeight(){return 100;}}',
 'com/fongmi/android/tv/utils/UrlUtil.java': 'package com.fongmi.android.tv.utils; public class UrlUtil {public static '
                                             'String convert(String url){return url;}}',
 'com/github/catvod/bean/Header.java': 'package com.github.catvod.bean; public class Header {}',
 'com/github/catvod/bean/Proxy.java': 'package com.github.catvod.bean; public class Proxy {}',
 'com/github/catvod/net/Download.java': 'package com.github.catvod.net;import java.io.*;public class Download{\n'
                                        ' public static Download create(String u,File f){throw new '
                                        'AssertionError("must not use network");}\n'
                                        ' public Download tag(String s){return this;}public void get(){}\n'
                                        '}',
 'com/github/catvod/net/OkHttp.java': 'package com.github.catvod.net; public class OkHttp {public static void '
                                      'cancel(String tag){}\n'
                                      'public static String string(String url){throw new '
                                      'AssertionError("NETWORK_FORBIDDEN");}\n'
                                      'public static OkHttp responseInterceptor(){return new OkHttp();}\n'
                                      'public static OkHttp selector(){return new OkHttp();}\n'
                                      'public static OkHttp dns(){return new OkHttp();}\n'
                                      'public void addAll(Object headers){}}',
 'com/github/catvod/utils/Json.java': 'package com.github.catvod.utils; public class Json {public static '
                                      'com.google.gson.JsonElement parse(String x){throw new '
                                      'AssertionError("DATA_ACCESS_FORBIDDEN");}}',
 'com/github/catvod/utils/Path.java': 'package com.github.catvod.utils;import java.io.*;import java.nio.file.*;\n'
                                      ' public class Path {public static File root; public static boolean '
                                      'failNextSourceMove;\n'
                                      ' public static File wall(int n){return new File(root,"wall-"+n);}\n'
                                      ' public static File wallCache(){return new File(root,"wall-preview");}\n'
                                      ' public static File local(String u){return new File(java.net.URI.create(u));}\n'
                                      ' public static boolean exists(File f){return f.isFile()&&f.length()>0;}\n'
                                      ' public static void writeAtomically(File out,File in)throws '
                                      'IOException{Files.copy(in.toPath(),out.toPath(),StandardCopyOption.REPLACE_EXISTING);}\n'
                                      ' public static void move(File in,File out)throws IOException{\n'
                                      ' if(out.equals(wall(0))&&failNextSourceMove){failNextSourceMove=false;throw new '
                                      'IOException("fixture disk error");}\n'
                                      ' '
                                      'Files.move(in.toPath(),out.toPath(),StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);}\n'
                                      ' public static void deleteIfExists(File f)throws '
                                      'IOException{Files.deleteIfExists(f.toPath());}\n'
                                      '}',
 'com/github/catvod/utils/Task.java': 'package com.github.catvod.utils;import java.util.concurrent.*;\n'
                                      'public class Task {\n'
                                      '  public static final java.util.ArrayDeque<FutureTask<Void>> threads=new '
                                      'java.util.ArrayDeque<>();\n'
                                      '  public static Future<?> submit(Runnable work){var f=new '
                                      'FutureTask<Void>(work,null);threads.add(f);return f;}\n'
                                      '  public static void run(){if(threads.isEmpty())throw new AssertionError("no '
                                      'work queued");threads.remove().run();}\n'
                                      '  public static void drain(){while(!threads.isEmpty())run();}\n'
                                      '}',
 'com/google/gson/JsonArray.java': 'package com.google.gson; public class JsonArray extends JsonElement implements '
                                   'Iterable<JsonElement>{public java.util.Iterator<JsonElement> iterator(){return '
                                   'java.util.Collections.emptyIterator();}public void add(JsonElement e){} public '
                                   'void addAll(JsonArray a){}}',
 'com/google/gson/JsonElement.java': 'package com.google.gson; public class JsonElement {public boolean '
                                     'isJsonObject(){return false;} public boolean isJsonPrimitive(){return false;}\n'
                                     'public boolean isJsonArray(){return this instanceof JsonArray;} public String '
                                     'getAsString(){return "";} public JsonObject getAsJsonObject(){return '
                                     '(JsonObject)this;}\n'
                                     'public JsonArray getAsJsonArray(){return (JsonArray)this;}}',
 'com/google/gson/JsonObject.java': 'package com.google.gson; public class JsonObject extends JsonElement{public '
                                    'boolean has(String k){return false;}public JsonElement get(String k){throw new '
                                    'AssertionError(k);}}',
 'okhttp3/Call.java': 'package okhttp3; public class Call {}',
 'okhttp3/Callback.java': 'package okhttp3; public interface Callback {void onFailure(Call c,java.io.IOException '
                          'e);void onResponse(Call c,Response r)throws java.io.IOException;}',
 'okhttp3/Response.java': 'package okhttp3; public class Response {}'}


# Detached Room-row semantics for ordinary WALL only; all paths and keys are synthetic.
WALL["com/fongmi/android/tv/bean/Config.java"] = """package com.fongmi.android.tv.bean;
import java.util.*;import com.github.catvod.utils.Prefers;
public class Config {
 public static final Map<Integer,Config> rows=new LinkedHashMap<>();public static int serial,totalWrites;public static long clock;
 public static boolean failWrite,failDelete;
 public String key,name="";public int id,writes;public long time;
 public Config(String key){this.key=key;}
 public static Config create(int type){return new Config("");}
 public Config url(String url){key=url;return this;}public Config name(String text){name=text;return this;}
 public String getUrl(){return key;}public int getType(){return 2;}public int getId(){return id;}public void setId(int value){id=value;}
 public String getName(){return name;}public String getDesc(){return name.isEmpty()?key:name;}public boolean isEmpty(){return key==null||key.isEmpty();}
 public String getNotice(){return null;}
 private Config copy(){Config c=new Config(key);c.id=id;c.name=name;c.time=time;return c;}
 public static List<Config> getAll(int type){return rows.values().stream().map(Config::copy).toList();}
 public static Config wall(){return rows.values().stream().max(Comparator.comparingLong(c->c.time)).map(Config::copy).orElse(new Config(""));}
 public static boolean has(String url){return rows.values().stream().anyMatch(c->Objects.equals(c.key,url));}
 public static int idOf(String url){return rows.values().stream().filter(c->Objects.equals(c.key,url)).findFirst().map(c->c.id).orElse(0);}
 public static void seed(String url,int id){Config c=new Config(url);c.id=id;c.time=++clock;serial=Math.max(serial,id);rows.put(id,c);}
 public static void reset(){rows.clear();clock=0;serial=0;totalWrites=0;failWrite=failDelete=false;Prefers.values.clear();}
 public static void delete(String url,int type){if(failDelete)throw new IllegalStateException("synthetic delete refusal");rows.values().removeIf(c->Objects.equals(c.key,url));}
 public Config insert(){if(isEmpty())return this;if(has(key)){id=-1;return this;}id=++serial;rows.put(id,copy());return this;}
 public static void transaction(Runnable work){Map<Integer,Config> snapshot=new LinkedHashMap<>();rows.forEach((k,v)->snapshot.put(k,v.copy()));
   int oldSerial=serial,oldWrites=totalWrites;long oldClock=clock;
   try{work.run();}catch(RuntimeException error){rows.clear();rows.putAll(snapshot);serial=oldSerial;totalWrites=oldWrites;clock=oldClock;throw error;}
 }
 public void update(){if(isEmpty())return;writes++;Prefers.put("config_2",key);
   if(failWrite)throw new IllegalStateException("synthetic save refusal");
   time=++clock;Config saved=copy();if(saved.id==0)saved.id=++serial;rows.put(saved.id,saved);totalWrites++;
 }
 @Override public boolean equals(Object other){return other instanceof Config c&&id==c.id;}
 @Override public int hashCode(){return id;}
}"""
WALL["com/github/catvod/utils/Prefers.java"] = """package com.github.catvod.utils;
import java.util.*;
public class Prefers {
 public static final Map<String,String> values=new HashMap<>();
 public static class Store{public boolean contains(String k){return values.containsKey(k);}}
 public static Store getPrefers(){return new Store();}
 public static String getString(String k){return values.getOrDefault(k,"");}
 public static void put(String k,Object v){values.put(k,String.valueOf(v));}
 public static void remove(String k){values.remove(k);}
}"""
WALL["com/fongmi/android/tv/utils/ResUtil.java"] = WALL["com/fongmi/android/tv/utils/ResUtil.java"].replace("public static int getScreenWidth()", 'public static String getString(int id){return "fixture error";}public static int getScreenWidth()')

WALL["com/fongmi/android/tv/db/AppDatabase.java"] = """package com.fongmi.android.tv.db;
import com.fongmi.android.tv.bean.Config;
public class AppDatabase {private static final AppDatabase INSTANCE=new AppDatabase();
 public static AppDatabase get(){return INSTANCE;}public void runInTransaction(Runnable task){Config.transaction(task);}
}"""
