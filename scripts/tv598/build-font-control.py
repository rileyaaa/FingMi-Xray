#!/usr/bin/env python3
"""No-permission ARM64 fixture, exact f3 APK native bytes, real default font source."""
from pathlib import Path
import hashlib,json,os,subprocess as sp,sys,zipfile,urllib.request
pair,sdk,media,out=map(Path,sys.argv[1:]);out.mkdir(mode=0o700)
R=Path(__file__).resolve().parents[2];java=Path(os.environ['JAVA_HOME'])/'bin';tools=sdk/'build-tools/37.0.0';api=sdk/'platforms/android-37.0/android.jar'
def run(*args):
 result=sp.run(list(map(str,args)),stdout=sp.PIPE,stderr=sp.STDOUT)
 if result.returncode:print(result.stdout.decode(errors='replace'),flush=True);result.check_returncode()
 return result.stdout
manifest=json.loads((pair/'APK_MANIFEST.json').read_text());record=next(x for x in manifest['apks'] if x['abi']=='arm64-v8a');apk=pair/record['file'];assert hashlib.sha256(apk.read_bytes()).hexdigest()==record['sha256']
lib=out/'lib';lib.mkdir();natives={}
with zipfile.ZipFile(apk) as z:
 for leaf in ('libc++_shared.so','libffmpeg.so','libass.so','libplacebo.so','libmpv.so'):
  body=z.read('lib/arm64-v8a/'+leaf);(lib/leaf).write_bytes(body);natives[leaf]=hashlib.sha256(body).hexdigest()
header=urllib.request.urlopen('https://raw.githubusercontent.com/mpv-player/mpv/v0.41.0/include/mpv/client.h',timeout=30).read();assert len(header)==85973 and hashlib.sha256(header).hexdigest()=='3c073236a09cb456c6e80587d5523c8771c32fb22ca014e0f99cc3d43905b75c'
(out/'include/mpv').mkdir(parents=True);(out/'include/mpv/client.h').write_bytes(header)
stream=urllib.request.urlopen('https://raw.githubusercontent.com/mpv-player/mpv/v0.41.0/include/mpv/stream_cb.h',timeout=30).read();assert len(stream)==9589 and hashlib.sha256(stream).hexdigest()=='188e58b6d14383e15a5dffdc4ecebbdfbf2e412b9c099ff21b571f747a8ce32d'
(out/'include/mpv/stream_cb.h').write_bytes(stream)
compilers=sorted(sdk.glob('ndk/*/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang++'))
assert compilers;compiler=compilers[-1]
run(compiler,'-std=c++17','-shared','-fPIC','-O2','-I'+str(out/'include'),R/'scripts/tv598/mpv-font-control.cpp','-L'+str(lib),'-lmpv','-lffmpeg','-lass','-lplacebo','-Wl,--no-undefined','-o',lib/'libfontcontrol.so')
source=R/'tv/overrides/app/src/main/java';classes=out/'classes';classes.mkdir();dex=out/'dex';dex.mkdir()
run(java/'javac','--release','17','-proc:none','-encoding','UTF-8','-cp',api,'-d',classes,R/'scripts/tv598/MpvFontControl.java',source/'androidx/media3/mpvplayer/MpvSubtitleOptions.java',source/'androidx/media3/exoplayer/libass/LibassFontFile.java',source/'androidx/media3/common/text/SubtitleFontFile.java')
jar=out/'fixture.jar';run(java/'jar','--create','--file',jar,'-C',classes,'.');run(tools/'d8','--release','--min-api','24','--lib',api,'--output',dex,jar)
m=out/'AndroidManifest.xml';m.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.fingmi.tv598fontcontrol" android:versionCode="1" android:versionName="diagnostic"><uses-sdk android:minSdkVersion="24" android:targetSdkVersion="30"/><application android:testOnly="true" android:debuggable="true" android:allowBackup="false" android:extractNativeLibs="true" android:theme="@android:style/Theme.Material.NoActionBar.Fullscreen" android:label="TV598 font diagnostic"><activity android:name=".MpvFontControl" android:screenOrientation="landscape" android:exported="true"/></application></manifest>''')
raw=out/'raw.apk';final=out/'control.apk';run(tools/'aapt2','link','-I',api,'-o',raw,'--manifest',m)
with zipfile.ZipFile(raw,'a',compression=zipfile.ZIP_STORED) as z:
 for p in dex.glob('*.dex'):z.write(p,p.name)
 for p in lib.glob('*.so'):z.write(p,'lib/arm64-v8a/'+p.name)
 z.write(media,'assets/synthetic.mkv')
key=out/'temporary.jks';run(java/'keytool','-genkeypair','-keystore',key,'-storepass','diagnostic-only','-keypass','diagnostic-only','-alias','control','-keyalg','RSA','-keysize','2048','-validity','2','-dname','CN=Disposable TV598 font control')
run(tools/'zipalign','-P','16','4',raw,final);run(tools/'apksigner','sign','--ks',key,'--ks-pass','pass:diagnostic-only','--ks-key-alias','control',final);run(tools/'apksigner','verify',final)
assert 'uses-permission' not in run(tools/'aapt2','dump','xmltree',final,'--file','AndroidManifest.xml').decode();key.unlink();raw.unlink()
(out/'CONTROL.json').write_text(json.dumps({'state':'DIAGNOSTIC_NOT_TV_APK','abi':'arm64-v8a','source_apk_sha256':record['sha256'],'source_commit':manifest['source_commit'],'control_sha256':hashlib.sha256(final.read_bytes()).hexdigest(),'unchanged_native_sha256':natives,'compiler':str(compiler.relative_to(sdk))},indent=2)+'\n')
print('TV598_FONT_CONTROL_BUILT_NOT_RUNTIME')
