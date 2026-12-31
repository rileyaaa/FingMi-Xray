#!/usr/bin/env python3
"""Build an isolated C/JNI capability probe; never patch Go or product inputs."""
from pathlib import Path
import hashlib,json,os,subprocess as sp,sys,zipfile
sdk,out=map(Path,sys.argv[1:]);out.mkdir(mode=0o700);root=Path(__file__).parent
java=Path(os.environ['JAVA_HOME'])/'bin';tools=sdk/'build-tools/37.0.0';api=sdk/'platforms/android-37.0/android.jar';ndk=sdk/'ndk/30.0.16248370/toolchains/llvm/prebuilt/linux-x86_64/bin'
def run(*args):
 p=sp.run(list(map(str,args)),stdout=sp.PIPE,stderr=sp.STDOUT)
 if p.returncode:print(p.stdout.decode(errors='replace'));p.check_returncode()
 return p.stdout
m=out/'AndroidManifest.xml';m.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.fingmi.tv598registercontrol" android:versionCode="1" android:versionName="control"><uses-sdk android:minSdkVersion="24" android:targetSdkVersion="30"/><application android:testOnly="true" android:debuggable="true" android:allowBackup="false" android:usesCleartextTraffic="false" android:label="TV598 register control"><activity android:name=".RegisterControl" android:exported="true"/></application></manifest>''')
classes=out/'classes';classes.mkdir();dex=out/'dex';dex.mkdir();run(java/'javac','--release','17','-encoding','UTF-8','-cp',api,'-d',classes,root/'RegisterControl.java')
jar=out/'own.jar';run(java/'jar','--create','--file',jar,'-C',classes,'.');run(tools/'d8','--release','--min-api','24','--lib',api,'--output',dex,jar)
key=out/'temporary.jks';run(java/'keytool','-genkeypair','-keystore',key,'-storepass','diagnostic-only','-keypass','diagnostic-only','-alias','control','-keyalg','RSA','-keysize','2048','-validity','2','-dname','CN=Disposable TV598 CPU capability control')
rows=[]
for abi,cc in [('x86_64','x86_64-linux-android24-clang'),('arm64-v8a','aarch64-linux-android24-clang')]:
 lib=out/(abi+'.so');run(ndk/cc,'-shared','-fPIC','-O1','-Wall','-Wextra','-Werror','-Wl,-z,max-page-size=16384','-o',lib,root/'register-control.c')
 raw=out/(abi+'-raw.apk');final=out/(abi+'.apk');run(tools/'aapt2','link','-I',api,'-o',raw,'--manifest',m)
 with zipfile.ZipFile(raw,'a',compression=zipfile.ZIP_STORED) as z:
  for p in dex.glob('*.dex'):z.write(p,p.name)
  z.write(lib,'lib/'+abi+'/libregistercontrol.so')
 run(tools/'zipalign','-P','16','4',raw,final);run(tools/'apksigner','sign','--ks',key,'--ks-pass','pass:diagnostic-only','--ks-key-alias','control',final);run(tools/'apksigner','verify',final)
 assert 'uses-permission' not in run(tools/'aapt2','dump','xmltree',final,'--file','AndroidManifest.xml').decode()
 rows.append({'abi':abi,'file':final.name,'sha256':hashlib.sha256(final.read_bytes()).hexdigest(),'native_sha256':hashlib.sha256(lib.read_bytes()).hexdigest()});raw.unlink()
key.unlink();(out/'CONTROL.json').write_text(json.dumps({'state':'C_ONLY_CAPABILITY_DIAGNOSTIC_NOT_PRODUCT_OR_GO','apks':rows,'sources':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [root/'RegisterControl.java',root/'register-control.c',Path(__file__)]}},indent=2)+'\n')
print('TV598_C_REGISTER_CONTROL_BUILT')
