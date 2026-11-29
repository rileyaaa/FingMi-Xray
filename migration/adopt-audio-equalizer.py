#!/usr/bin/env python3
"""Same-author hardware equalizer source port, real AAR and JVM input checks.
Actual Android DynamicsProcessing/session playback remains a device gate.
"""
import hashlib
import os
from pathlib import Path
import runpy
import sys
import urllib.request
from zipfile import ZipFile

OLD_REF='c616c0aa3613e87529791587a9f71b78c278c991'
OLD_PATH='app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioEqualizerController.java'
OLD_BLOB='59a07daaaf060f09269b001c5d8c4ed74c289270'
OLD_BYTES=7464
LICENSE='f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
HOST='app/src/main/java/com/fongmi/android/tv/player/effect/audio/ExoAudioEffectController.java'
HOST_BLOB='dcd2f62126a9c9a22a5c8e4766edc42154735e77'
PORT='migration/audio-effects/AudioEqualizerController.java'
PORT_BLOB='5c793e897af856a1d8c9dd7497bc159bb283bef5'
TEST='migration/audio-effects/EqualizerBandContract.java'
TEST_BLOB='36002b517b7c8c7fd23d96a72f8af8b4250eb631'
TARGET='libraries/exoplayer/src/main/java/androidx/media3/exoplayer/audio/AudioEqualizerController.java'
EXO='libraries/exoplayer/src/main/java/androidx/media3/exoplayer/ExoPlayer.java'
PLAYER='libraries/common/src/main/java/androidx/media3/common/Player.java'
PARAMETERS='libraries/common/src/main/java/androidx/media3/common/audio/AudioEffectParameters.java'
PCM='2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292'
ISO_EXO='a0ecc650c36b91598b1a2f534b4c90ec47a361218ecd88d9ed6fd72e3b77366a'
SDK='bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177'
GUAVA='2c3e41d1b380f2044d257947a3aa82dabf3ae4b978622745254aa18b6cf89ab0'
CLASSES={'androidx/media3/exoplayer/audio/AudioEqualizerController.class',
         'androidx/media3/exoplayer/audio/AudioEqualizerController$DynamicsController.class'}

def require(ok,why):
    if not ok:
        raise RuntimeError('equalizer source port: '+why)

def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def fixed(root,path,oid):
    file=root/path
    require(file.is_file() and file.resolve()==file,'missing/linked '+path)
    raw=file.read_bytes()
    require(blob(raw)==oid,'blob drift '+path)
    return raw

def preflight(src):
    fixed(src,'LICENSE.md',LICENSE)
    fixed(src,HOST,HOST_BLOB)
    fixed(src,PORT,PORT_BLOB)
    fixed(src,TEST,TEST_BLOB)
    fixed(src,'migration/adopt-audio-source-port.py','c822938157278258e33a7e84fde16676d9083d5b')
    print('PASS_EQUALIZER_FIXED_HOST_AND_SOURCE_PREFLIGHT',OLD_BLOB,PORT_BLOB,flush=True)

def command(env):
    cmd=['bash','gradlew','--no-daemon','--no-configuration-cache','--console=plain',
         '--max-workers=2','-Dorg.gradle.java.home='+env['JAVA_HOME'],
         '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE')=='1':
        cmd.append('--offline')
    return cmd

def verify_contract(src,work,aars,env,deadline,producer):
    folder=work/'actual-equalizer-contract'
    folder.mkdir()
    jars=[]
    for name,aar in sorted(aars.items()):
        jar=folder/(name+'.jar')
        with ZipFile(aar) as z:
            require(z.namelist().count('classes.jar')==1,'actual AAR class jar identity '+name)
            jar.write_bytes(z.read('classes.jar'))
        jars.append(jar)
    sdk=Path(env['ANDROID_HOME'])/'platforms/android-37.0/android.jar'
    require(sdk.is_file() and sha(sdk)==SDK,'fixed SDK37 drift')
    cache=Path(env.get('GRADLE_USER_HOME',str(Path.home()/'.gradle')))
    guava=list((cache/'caches/modules-2/files-2.1/com.google.guava/guava/33.3.1-android')
               .glob('*/guava-33.3.1-android.jar'))
    require(len(guava)==1 and sha(guava[0])==GUAVA,'actual Guava drift')
    cp=os.pathsep.join(map(str,[*jars,sdk,guava[0]]))
    test=folder/'EqualizerBandContract.java'
    test.write_bytes(fixed(src,TEST,TEST_BLOB))
    out=folder/'classes'
    out.mkdir()
    step=producer['run_step']
    step('equalizer-actual-aar-javac',['javac','--release','21','-cp',cp,'-d',out,test],
         folder,env,work/'logs',deadline,60)
    step('equalizer-actual-aar-jvm',['java','-cp',str(out)+os.pathsep+cp,
         'androidx.media3.exoplayer.audio.EqualizerBandContract'],
         folder,env,work/'logs',deadline,60)
    lines=(work/'logs/equalizer-actual-aar-jvm.log').read_text().splitlines()
    require(lines.count('PASS_ACTUAL_EQUALIZER_BAND_CONTRACT 1023 REAL_AAR_NO_ANDROID_AUDIO_SESSION')==1,
            'equalizer numerical contract result drift')
    # Confirm real compiled backend references and exact host public surface,
    # without claiming the hardware session has been exercised.
    clazz='androidx.media3.exoplayer.audio.AudioEqualizerController'
    api=producer['output'](['javap','-classpath',cp,'-public','-s',clazz],folder,env)
    for signature in ('(Landroid/content/Context;)V',
          '(Landroidx/media3/exoplayer/ExoPlayer;Landroidx/media3/common/audio/AudioEffectParameters;)Z','()V'):
        require(signature in api,'missing fixed host API descriptor '+signature)
    native=producer['output'](['javap','-classpath',cp,'-c','-p',clazz+'$DynamicsController'],folder,env)
    for call in ('android/media/audiofx/DynamicsProcessing."<init>"',
                 'android/media/audiofx/DynamicsProcessing.setEnabled',
                 'android/media/audiofx/DynamicsProcessing.setPostEqBandAllChannelsTo',
                 'android/media/audiofx/DynamicsProcessing.setLimiterAllChannelsTo',
                 'android/media/audiofx/DynamicsProcessing.release'):
        require(call in native,'missing real Android backend invocation '+call)
    print('PASS_EQUALIZER_ACTUAL_HOST_API_AND_HARDWARE_BACKEND_BYTECODE_NO_DEVICE',flush=True)

def adopt(src,root,work,aars,env,deadline,media,producer):
    preflight(src)
    require(sha(aars['lib-common'])==PCM and sha(aars['lib-exoplayer'])==ISO_EXO,
            'same-run proven PCM/line-stable ISO AAR prerequisite')
    fixed(root,EXO,'94488a5915a7df1d06a46e18028e1448f038d6d0')
    fixed(root,PLAYER,'68cef5bf4661a43a1b3a710294d674c56c98b61a')
    fixed(root,PARAMETERS,'0df7b9fd6ce5709400aa4942ea1d069bbd3f145c')
    require(fixed(root,'LICENSE-TV-GPL-3.0.md',LICENSE)==fixed(src,'LICENSE.md',LICENSE),
            'historical GPL source license absent')
    url='https://raw.githubusercontent.com/FongMi/TV/'+OLD_REF+'/'+OLD_PATH
    with urllib.request.build_opener(media['NoRedirect']()).open(
            urllib.request.Request(url,headers={'User-Agent':'FingMi-pinned-source-build'}),timeout=30) as response:
        require(response.geturl()==url,'historical source endpoint drift')
        data=response.read(OLD_BYTES+1)
    require(len(data)==OLD_BYTES and blob(data)==OLD_BLOB,'historical equalizer source drift')
    reference=work/'equalizer-historical'
    reference.mkdir()
    (reference/'AudioEqualizerController.java').write_bytes(data)
    (reference/'LICENSE.md').write_bytes(fixed(src,'LICENSE.md',LICENSE))
    ops=runpy.run_path(str(src/'migration/adopt-audio-source-port.py'))
    before=ops['archive'](aars['lib-exoplayer'])
    require(CLASSES.isdisjoint(before[1][0]),'equalizer already exists')
    others={name:sha(path) for name,path in aars.items() if name!='lib-exoplayer'}
    with (root/TARGET).open('xb') as out:
        out.write(fixed(src,PORT,PORT_BLOB))
    producer['run_step']('equalizer-real-exoplayer-assemble',
        command(env)+[':lib-exoplayer:assembleRelease'],root,env,work/'logs',deadline,600)
    files=[p for p in (root/'libraries/exoplayer').rglob('lib-exoplayer-release.aar') if 'outputs' in p.parts]
    require(files==[aars['lib-exoplayer']],'rebuilt exoplayer AAR identity')
    after=ops['archive'](aars['lib-exoplayer'])
    ops['delta'](before[1],after[1],CLASSES,set())
    require(all(sha(aars[n])==v for n,v in others.items()),'unrelated AAR changed')
    shas={name:sha(path) for name,path in aars.items()}
    for name in sorted(CLASSES):
        print('EQUALIZER_ACTUAL_CLASS_ADDED',name,after[1][0][name],flush=True)
    print('PASS_EQUALIZER_REAL_AAR_STRICT_DELTA',aars['lib-exoplayer'].stat().st_size,
          shas['lib-exoplayer'],len(CLASSES),len(others),'EXISTING_ISO_CLASSES_AND_PAYLOAD_EXACT',flush=True)
    verify_contract(src,work,aars,env,deadline,producer)
    require(shas=={name:sha(path) for name,path in aars.items()},'AAR changed in equalizer contract')
    print('PASS_EQUALIZER_SOURCE_ADOPTION_NO_ANDROID_AUDIO_SESSION_OR_DEVICE',flush=True)
    return {'shas':shas,'added':CLASSES.copy()}

