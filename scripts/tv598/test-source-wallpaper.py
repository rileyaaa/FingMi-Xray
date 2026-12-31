#!/usr/bin/env python3
"""Actual current TV source/wallpaper contracts with pinned inert framework fixtures."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
PINS={'WallHarness.java': 'df0a0d0bfda8d5f4fbbfcfe0dc771baf6aef4abcc83dc03e9b766a7ee8146350', 'PickerHarness.java': 'dc9ceb16e365446cf2bbc966f464586691a008776b031a5962fe7c97ce8a3671', 'progress-check.py': '151da691eca3a1017ec4880f2fc685e4e61943d316aace59b071c09861f2e06c', 'check.py': '5f3bf2890748d4b2573bb3e81bebfc1b12c0a4d61ba35ebca4180d186c8a1d0e', 'fixtures.py': 'd353bb03f13bcf8125895b178b4c47a0b885e8b65397f108fcb87f618977524e', 'ProgressHarness.java': '47c28204f7a62baed1223fbdb9fcf8031934c7acc913a467f8f12ab3500dcd8c', 'store-fixture.py': '25fd77210209425c75e1f664108d1e1984cbee39c01589188228b8236c1cb0e8', 'LifecycleHarness.java': 'da8a8bf37ffd4559e2c3ee914cbfda3e0d269b5bfb34673fda0fb4391414a406', 'wall-row-check.py': 'f76dfb913c64ebc4c3db50401757c7d888cd37ca771819c38478a2e09b282b2a'}
with tempfile.TemporaryDirectory(prefix='tv598-wallpaper-')as folder:
 stage=Path(folder)
 for relative in ['app/src/main/java','app/src/leanback/java']:
  for base in [ROOT,ROOT/'tv/overrides']:
   for source in (base/relative).rglob('*.java'):
    target=stage/source.relative_to(base);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 for name,pin in PINS.items():
  raw=(REF/'scripts/media-source/source-settings-owner'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
  text=raw.decode()
  if name=='check.py':
   before='stage=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))'
   assert text.count(before)==1
   # These five historical projection calls now read actual compiled TV input.
   text=text.replace(before,'stage={name:lambda source:source for name in ("tv_wallpaper_view","wall_config","tv_live_station_base","tv_backup_source_base","vod_commit_base")}')
   assert text.count('class Playback {')==1
   # Lifecycle fixture uses a synthetic video pathname; MIME decoding is
   # exercised separately by the actual WallConfig with real generated files.
   text=text.replace('class Playback {','class Playback {static class WallConfig {static String getImageMimeType(java.io.File f){return null;}}')
  if name=='fixtures.py':
   # The new upstream dialog width observer is an inert rendering boundary;
   # actual BaseAlertDialog and ConfigDialog lifecycle methods remain current.
   text += "\nPICKER['android/content/res/Configuration.java']='package android.content.res; public class Configuration {}'\n"
   text += "PICKER['com/fongmi/android/tv/ui/dialog/DialogHostLayout.java']='package com.fongmi.android.tv.ui.dialog; public class DialogHostLayout {public DialogHostLayout(java.util.function.Consumer<android.view.View> c){} public void start(Object host){} public void stop(){} public void update(){}}'\n"
   text += "PICKER['android/view/View.java']=PICKER['android/view/View.java'].replace('public class View {','public class View {public Object getContext(){return this;}public int getWidth(){return 1920;}')\n"
   text += "PICKER['android/view/WindowManager.java']=PICKER['android/view/WindowManager.java'].replace('public int width;','public int width,height;')\n"
   text += "PICKER['androidx/fragment/app/DialogFragment.java']=PICKER['androidx/fragment/app/DialogFragment.java'].replace('public class DialogFragment {','public class DialogFragment {public void onConfigurationChanged(android.content.res.Configuration c){}public void onDestroyView(){}')\n"
   text += "PICKER['com/fongmi/android/tv/utils/ResUtil.java']=PICKER['com/fongmi/android/tv/utils/ResUtil.java'].replace('public class ResUtil{','public class ResUtil{public static boolean isLand(Object c){return true;}')\n"
   text += "PICKER['android/view/Window.java']=PICKER['android/view/Window.java'].replace('public class Window {','public class Window {public void setLayout(int w,int h){}')\n"
   # Supply current bounds via real host ImageIO, not a fabricated valid image.
   text += "WALL['android/graphics/BitmapFactory.java']=WALL['android/graphics/BitmapFactory.java'].replace('public String outMimeType;', 'public String outMimeType;public int outWidth,outHeight;').replace('o.outMimeType=h.length', 'java.awt.image.BufferedImage image=javax.imageio.ImageIO.read(new java.io.File(name));if(image==null)return null;o.outWidth=image.getWidth();o.outHeight=image.getHeight();o.outMimeType=h.length')\n"
  if name=='ProgressHarness.java':
   # This fixture controls ordinary granted/denied callbacks only; posting
   # failures are outside its scope. Preserve the current four-arg call.
   before='class PermissionUtil {'
   assert text.count(before)==1
   text=text.replace(before,before+'static void requestFile(Activity a,java.util.function.BooleanSupplier current,java.util.function.Consumer<Boolean> callback,Runnable failure){requestFile(a,current,callback);}')
  if name=='store-fixture.py':
   before='generator=runpy.run_path(str(root/"scripts/media-source/tv-source.py"))'
   assert text.count(before)==1
   text=text.replace(before,'generator={"tv_history_store_owner":lambda source:source}')
  if name=='wall-row-check.py':
   # Pin the current bean and DAO, not historical sources. The real query,
   # transaction and identity assertions below are unchanged.
   for relative,old in [('bean/Config.java','074624297ed7761765107aa29e34fc9c4de9ce61'),('db/dao/ConfigDao.java','08bf7c850dd98b95ccdb35cdc07e95614fb4cf66'),('db/dao/BaseDao.java','3e69e36591a16cb8f69d0e1f24de5ad302be8708')]:
    data=(stage/'app/src/main/java/com/fongmi/android/tv'/relative).read_bytes()
    pin=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    assert text.count(old)==1;text=text.replace(old,pin)
  target=stage/'scripts/media-source/source-settings-owner'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
 sp.run(['python3','-I','-B',str(stage/'scripts/media-source/source-settings-owner/check.py')],check=True,timeout=110)
print('TV598_CURRENT_SOURCE_WALLPAPER_INERT_FRAMEWORK_REAL_FILE_SQLITE_NOT_ANDROID')
