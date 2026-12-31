#!/usr/bin/env python3
"""Package the diagnostic bridge into small, permissionless disposable APKs."""
from pathlib import Path
import hashlib,json,os,subprocess as sp,sys,zipfile

aar,sdk,out=map(Path,sys.argv[1:]);out.mkdir(mode=0o700)
java=Path(os.environ['JAVA_HOME'])/'bin';tools=sdk/'build-tools/37.0.0';api=sdk/'platforms/android-37.0/android.jar'
def run(*args):return sp.run(list(map(str,args)),check=True,stdout=sp.PIPE,stderr=sp.STDOUT).stdout
with zipfile.ZipFile(aar) as z:
    assert {p for p in z.namelist() if p.startswith('jni/') and p.endswith('.so')}=={f'jni/{abi}/libgojni.so' for abi in ('arm64-v8a','armeabi-v7a','x86_64')}
    bridge=out/'bridge.jar';bridge.write_bytes(z.read('classes.jar'))
    natives={abi:z.read(f'jni/{abi}/libgojni.so') for abi in ('x86_64','arm64-v8a','armeabi-v7a')}
manifest=out/'AndroidManifest.xml'
manifest.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.fingmi.tv598bridgecontrol" android:versionCode="1" android:versionName="control"><uses-sdk android:minSdkVersion="24" android:targetSdkVersion="37"/><application android:testOnly="true" android:debuggable="true" android:allowBackup="false" android:usesCleartextTraffic="false" android:label="TV598 bridge diagnostic"><activity android:name=".BridgeControl" android:exported="true"/></application></manifest>''')
classes=out/'classes';classes.mkdir();dex=out/'dex';dex.mkdir()
run(java/'javac','--release','17','-encoding','UTF-8','-cp',str(api)+':'+str(bridge),'-d',classes,Path(__file__).with_name('BridgeControl.java'))
fixture=out/'fixture.jar';run(java/'jar','--create','--file',fixture,'-C',classes,'.')
run(tools/'d8','--release','--min-api','24','--lib',api,'--output',dex,bridge,fixture)
key=out/'temporary.jks'
run(java/'keytool','-genkeypair','-keystore',key,'-storepass','diagnostic-only','-keypass','diagnostic-only','-alias','control','-keyalg','RSA','-keysize','2048','-validity','2','-dname','CN=Disposable TV598 control')
records=[]
for abi,blob in natives.items():
    raw=out/(abi+'-raw.apk');aligned=out/(abi+'.apk')
    run(tools/'aapt2','link','-I',api,'-o',raw,'--manifest',manifest)
    with zipfile.ZipFile(raw,'a',compression=zipfile.ZIP_STORED) as z:
        for p in dex.glob('*.dex'):z.write(p,p.name)
        z.writestr(f'lib/{abi}/libgojni.so',blob)
    run(tools/'zipalign','-P','16','4',raw,aligned)
    run(tools/'apksigner','sign','--ks',key,'--ks-pass','pass:diagnostic-only','--ks-key-alias','control',aligned)
    run(tools/'apksigner','verify',aligned)
    tree=run(tools/'aapt2','dump','xmltree',aligned,'--file','AndroidManifest.xml').decode()
    assert 'uses-permission' not in tree and 'instrumentation' not in tree
    records.append({'abi':abi,'file':aligned.name,'sha256':hashlib.sha256(aligned.read_bytes()).hexdigest(),'native_sha256':hashlib.sha256(blob).hexdigest()})
    raw.unlink()
key.unlink()
(out/'CONTROL.json').write_text(json.dumps({'state':'DIAGNOSTIC_NOT_TV_APK','bridge_sha256':hashlib.sha256(aar.read_bytes()).hexdigest(),'apks':records},indent=2)+'\n')
print('TV598_BRIDGE_CONTROL_APKS_BUILT_NOT_RUNTIME')
