#!/usr/bin/env python3
"""Isolated same-source audio API port candidate. No product AAR adoption."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import urllib.request
from io import BytesIO
from zipfile import ZipFile

TV = 'c616c0aa3613e87529791587a9f71b78c278c991'
MODE_PATH = 'app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioChannelMode.java'
MIX_PATH = 'libraries/mpvplayer/src/main/java/androidx/media3/mpvplayer/audio/AudioChannelMix.java'
BASE = 'f835fd9dca0dd562e56430dc0861b468888dbb85301cff314753f1dcdd1fc186'
MIX_BASE = 'a2525e10bcabc8fd103d5d14ecf9eebb5ccd6518'
MODE_BASE = '60a7825ff4e2e57883deb250e276dd2295e8a731'
MIX_PORT = '27eb731935fb290b92c93242d00c7579cb38c4f1'
MODE_PORT = '554a9ae222182a4d3c9fe0b98820610f802757ce'
OLD_MIX = 'package androidx.media3.mpvplayer.audio;'
COMMON = 'package androidx.media3.common.audio;'
OLD_MODE = 'package com.fongmi.android.tv.player.effect.audio;'

def require(ok, why):
    if not ok:
        raise RuntimeError(why)

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def exact(text, old, new):
    require(text.count(old) == 1, 'audio port anchor drift')
    return text.replace(old, new, 1)

def mode_port(text):
    text = exact(text, OLD_MODE, '/* Derived from FongMi/TV@' + TV + ', GPL-3.0.\n'
                 ' * The original repository LICENSE.md is preserved alongside this source port.\n'
                 ' */\n' + COMMON)
    text = exact(text, 'return Math.clamp(mode, AUTO, REVERSE);',
                 'return Math.max(AUTO, Math.min(mode, REVERSE));')
    text = exact(text, """        return switch (clamp(mode)) {
            case STEREO -> channelCount > 2;
            case AUTO, MONO, REVERSE -> true;
            default -> false;
        };""", """        int selected = clamp(mode);
        return selected != STEREO || channelCount > 2;""")
    return exact(text, """        return switch (resolved) {
            case MONO -> channelCount > 1;
            case STEREO, REVERSE -> channelCount > 2;
            default -> false;
        };""", """        if (resolved == MONO) return channelCount > 1;
        return (resolved == STEREO || resolved == REVERSE) && channelCount > 2;""")

# Old namespace continues to call the same implementation; used only in the
# audit here. A future full producer must use this delegate, not a second mix.
DELEGATE = """/*
 * Copyright (C) 2026 The Android Open Source Project
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 * http://www.apache.org/licenses/LICENSE-2.0
 */
package androidx.media3.mpvplayer.audio;

/** Legacy package API; one shared implementation in common.audio. */
public final class AudioChannelMix {
  public static float mixStereoLeft(float[] samples) { return androidx.media3.common.audio.AudioChannelMix.mixStereoLeft(samples); }
  public static float mixStereoRight(float[] samples) { return androidx.media3.common.audio.AudioChannelMix.mixStereoRight(samples); }
  public static float mixMono(float[] samples) { return androidx.media3.common.audio.AudioChannelMix.mixMono(samples); }
  public static float[][] createStereoMix(int count, boolean reverse) { return androidx.media3.common.audio.AudioChannelMix.createStereoMix(count, reverse); }
  public static float[][] createMonoMix(int count) { return androidx.media3.common.audio.AudioChannelMix.createMonoMix(count); }
  public static float[][] createFrontCenterGainMix(int count, float gain) { return androidx.media3.common.audio.AudioChannelMix.createFrontCenterGainMix(count, gain); }
  public static float[][] createFrontBalanceMix(int count, float balance) { return androidx.media3.common.audio.AudioChannelMix.createFrontBalanceMix(count, balance); }
  public static float[][] compose(float[][] first, float[][] second) { return androidx.media3.common.audio.AudioChannelMix.compose(first, second); }
}
"""

AUDIT = """
import java.lang.reflect.*;
import java.util.*;
public final class AudioPortAudit {
  static int count;
  static void check(boolean ok, String label) {
    if (!ok) throw new AssertionError(label);
    count++;
  }
  static Object invoke(Class<?> c, String name, Class<?>[] types, Object[] args) throws Exception {
    try { return c.getMethod(name, types).invoke(null, args); }
    catch (InvocationTargetException e) { return e.getCause().getClass(); }
  }
  static void eq(Class<?> base, Class<?> candidate, String name, Class<?>[] types, Object... args) throws Exception {
    Object a=invoke(base,name,types,args), b=invoke(candidate,name,types,args);
    check(Objects.deepEquals(a,b), name+" "+Arrays.deepToString(args));
  }
  static void mix(Class<?> base, Class<?> target) throws Exception {
    Class<?>[] samples={float[].class}, n={int.class}, rev={int.class,boolean.class},
      gain={int.class,float.class}, mat={float[][].class,float[][].class};
    for(int k=0;k<=9;k++) {
      float[] s=new float[k];
      for(int j=0;j<k;j++) s[j]=(j%2==0?1:-1)*(j+1)*0.125f;
      for(String name:new String[]{"mixStereoLeft","mixStereoRight","mixMono"}) {
        eq(base,target,name,samples,s);
        for(int j=0;j<k;j++) { float[] impulse=new float[k]; impulse[j]=1; eq(base,target,name,samples,impulse); }
      }
      eq(base,target,"createMonoMix",n,k);
      for(boolean b:new boolean[]{true,false}) eq(base,target,"createStereoMix",rev,k,b);
      for(float g:new float[]{-1,0,0.5f,1,2,Float.NaN,Float.POSITIVE_INFINITY}) {
        eq(base,target,"createFrontCenterGainMix",gain,k,g);
        eq(base,target,"createFrontBalanceMix",gain,k,g);
      }
      if(k>=2&&k<=8) {
        Object a=invoke(base,"createStereoMix",rev,new Object[]{k,true});
        Object b=invoke(base,"createFrontBalanceMix",gain,new Object[]{k,0.5f});
        eq(base,target,"compose",mat,a,b);
        eq(base,target,"compose",mat,b,a);
      }
    }
    eq(base,target,"mixMono",samples,(Object)null);
    eq(base,target,"compose",mat,new float[][]{{1,2}},new float[][]{{1}});
    eq(base,target,"compose",mat,new float[][]{{1}},new float[][]{{1,0},{0,1}});
    eq(base,target,"compose",mat,null,new float[][]{{1}});
  }
  public static void main(String[] args) throws Exception {
    Class<?> old=Class.forName("fingmi.audit.original.AudioChannelMix");
    Class<?> now=Class.forName("androidx.media3.common.audio.AudioChannelMix");
    Class<?> legacy=Class.forName("androidx.media3.mpvplayer.audio.AudioChannelMix");
    mix(old,now); mix(old,legacy);
    Class<?> m=Class.forName("com.fongmi.android.tv.player.effect.audio.AudioChannelMode");
    Class<?> p=Class.forName("androidx.media3.common.audio.AudioChannelMode");
    for(String field:new String[]{"AUTO","STEREO","MONO","REVERSE"})
      check(m.getField(field).getInt(null)==p.getField(field).getInt(null),field);
    for(int mode:new int[]{Integer.MIN_VALUE,-1,0,1,2,3,4,Integer.MAX_VALUE}) {
      for(String method:new String[]{"clamp","isAuto","canBalance"})
        eq(m,p,method,new Class<?>[]{int.class},mode);
      for(int n=-1;n<=10;n++) {
        eq(m,p,"isAvailable",new Class<?>[]{int.class},n);
        for(String method:new String[]{"isAvailable","resolve","canClip"})
          eq(m,p,method,new Class<?>[]{int.class,int.class},mode,n);
      }
    }
    System.out.println("PASS_AUDIO_PORT_ORACLE_AND_LEGACY_DELEGATE "+count);
  }
}
"""

def unpack(aar):
    with ZipFile(aar) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'invalid audio AAR')
        require(not any(n.lower().endswith(('.so','.aar','.apk','.a','.dll')) for n in names)
                and [n for n in names if n.endswith('.jar')] == ['classes.jar'], 'unexpected audio payload')
        data = z.read('classes.jar')
        payload = {n:z.read(n) for n in names if n != 'classes.jar'}
    with ZipFile(BytesIO(data)) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'invalid class archive')
        classes = {n:z.read(n) for n in names if n.endswith('.class')}
    return data, payload, classes

def main():
    require(len(sys.argv)==3, 'usage: verify-audio-source-port.py <candidate> <scratch-parent>')
    src, scratch = [Path(p).resolve() for p in sys.argv[1:]]
    media = runpy.run_path(str(src/'migration/build-media-java.py'))
    raw = (src/'migration/media-java-source.json').read_bytes()
    require(blob(raw)=='60ab9031f281f04d805323e8f396603d3b02e3bb', 'baseline plan drift')
    plan = json.loads(raw)
    rows = plan['files']
    require(plan['repository']=='FongMi/media' and plan['commit']==media['REF'] and
            plan['tree']=='b7a4d78a2168bd5065034d37a242b7e51785ea4e' and
            len(rows)==302 and len({r['path'] for r in rows})==302 and
            all(media['source_allowed'](r['path']) for r in rows), 'baseline plan closure')
    license_data=(src/'LICENSE.md').read_bytes()
    require(blob(license_data)=='f288702d2fa16d3cdf0035b15a9fcbc552cd88e7', 'TV GPL license drift')
    with tempfile.TemporaryDirectory(prefix='fingmi-audio-port-',dir=scratch) as tmp:
        work=Path(tmp)
        root=work/'media'; root.mkdir()
        deadline=time.monotonic()+300
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for i in range(0,len(rows),4):
                require(time.monotonic()<deadline,'source acquisition deadline')
                list(pool.map(lambda row:media['retrieve'](root,row),rows[i:i+4]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                =={r['path'] for r in rows},'materialization drift')
        require(blob((root/'LICENSE').read_bytes())==plan['license_blob'],'Media3 license drift')
        reference=work/'reference'
        media['retrieve'](reference,{'path':MIX_PATH,'blob':MIX_BASE,'bytes':6906})
        mix=(reference/MIX_PATH).read_text(encoding='utf-8')
        url='https://raw.githubusercontent.com/FongMi/TV/'+TV+'/'+MODE_PATH
        with urllib.request.build_opener(media['NoRedirect']()).open(
            urllib.request.Request(url,headers={'User-Agent':'FingMi-pinned-source-build'}),timeout=30) as response:
            require(response.geturl()==url,'TV source endpoint drift')
            mode_data=response.read(1462)
        require(len(mode_data)==1461 and blob(mode_data)==MODE_BASE,'TV mode source drift')
        mode=mode_data.decode('utf-8')
        mix_new=exact(mix,OLD_MIX,COMMON)
        mode_new=mode_port(mode)
        require(blob(mix_new.encode())==MIX_PORT and blob(mode_new.encode())==MODE_PORT,
                'audio port result drift')
        require(blob(DELEGATE.encode())=='05530134aa45fa6312b2ef1770429275c2ecc46b','delegate drift')
        (work/'LICENSE-TV-GPL-3.0.md').write_bytes(license_data)
        media['configure'](root,plan,src/'migration/DanmakuTimelineSnapshotTest.java')
        env=dict(os.environ)
        command=['bash','gradlew','--no-daemon','--no-configuration-cache','--console=plain',
                 '--max-workers=2','-Dorg.gradle.java.home='+env['JAVA_HOME'],
                 '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
        if env.get('FINGMI_GRADLE_OFFLINE')=='1':
            command.append('--offline')
        def build():
            subprocess.run(command+[':lib-common:assembleRelease'],cwd=root,env=env,check=True,timeout=600)
            aars=list((root/'libraries/common').rglob('lib-common-release.aar'))
            require(len(aars)==1 and 'outputs' in aars[0].parts,'missing/ambiguous common AAR')
            return aars[0]
        baseline=build()
        require(media['sha256'](baseline)==BASE,'historical common AAR baseline drift')
        _, old_payload, old_classes=unpack(baseline)
        target=root/'libraries/common/src/main/java/androidx/media3/common/audio'
        for name,data in [('AudioChannelMix.java',mix_new),('AudioChannelMode.java',mode_new)]:
            with (target/name).open('x',encoding='utf-8') as out:
                out.write(data)
        candidate=build()
        jar, payload, classes=unpack(candidate)
        added={'androidx/media3/common/audio/AudioChannelMix.class','androidx/media3/common/audio/AudioChannelMode.class'}
        require(set(classes)==set(old_classes)|added and not (set(old_classes)&added) and
                all(classes[n]==data for n,data in old_classes.items()) and payload==old_payload,
                'unrelated common AAR content changed')
        jarpath=work/'candidate.jar'; jarpath.write_bytes(jar)
        # Use the actual pinned Guava dependency resolved by the common build,
        # not a Preconditions mock or a new downloaded library.
        cache=Path(env.get('GRADLE_USER_HOME',str(Path.home()/'.gradle')))
        guava=list((cache/'caches/modules-2/files-2.1/com.google.guava/guava/33.3.1-android').glob('*/guava-33.3.1-android.jar'))
        require(len(guava)==1,'missing/ambiguous actual Guava artifact')
        print('AUDIO_PORT_GUAVA',media['sha256'](guava[0]),flush=True)
        source_files=[]
        for folder,name,data in [
            ('oracle','AudioChannelMix.java',exact(mix,OLD_MIX,'package fingmi.audit.original;')),
            ('mode','AudioChannelMode.java',mode),
            ('delegate','AudioChannelMix.java',DELEGATE),
            ('audit','AudioPortAudit.java',AUDIT)]:
            path=work/folder/name; path.parent.mkdir(); path.write_text(data,encoding='utf-8')
            source_files.append(str(path))
        out=work/'classes'; out.mkdir()
        cp=os.pathsep.join(map(str,(jarpath,guava[0])))
        subprocess.run(['javac','--release','21','-cp',cp,'-d',str(out),*source_files],check=True,timeout=60)
        subprocess.run(['java','-cp',str(out)+os.pathsep+cp,'AudioPortAudit'],check=True,timeout=60)
        print('PASS_AUDIO_SAME_SOURCE_PORT_AAR',candidate.stat().st_size,media['sha256'](candidate),
              'EXACT_TWO_NEW_CLASSES_NO_OTHER_CLASS_CHANGE_NO_PRODUCT_ADOPTION',flush=True)
        print('AUDIO_PORT_SOURCES',MIX_BASE,MIX_PORT,MODE_BASE,MODE_PORT,flush=True)

if __name__=='__main__':
    main()
