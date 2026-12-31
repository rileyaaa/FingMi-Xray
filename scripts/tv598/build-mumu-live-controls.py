#!/usr/bin/env python3
"""Build separate no-permission accessibility/key test instrumentation.
Targets its own package, never the TV app. Uses only public Android SDK APIs.
"""
from pathlib import Path
import hashlib,json,os,subprocess as sp,sys,zipfile
sdk,out=map(Path,sys.argv[1:]);out.mkdir(mode=0o700)
R=Path(__file__).resolve().parents[2];java=Path(os.environ['JAVA_HOME'])/'bin';tools=sdk/'build-tools/37.0.0';api=sdk/'platforms/android-37.0/android.jar'
def run(*a):
 args=list(map(str,a))
 if os.name=='nt':
  name=Path(args[0]).name
  if name=='d8':args=[str(java/'java.exe'),'-cp',str(tools/'lib/d8.jar'),'com.android.tools.r8.D8',*args[1:]]
  elif name=='apksigner':args=[str(java/'java.exe'),'-jar',str(tools/'lib/apksigner.jar'),*args[1:]]
  else:args[0]+='.exe'
 p=sp.run(args,stdout=sp.PIPE,stderr=sp.STDOUT)
 if p.returncode:print(p.stdout.decode(errors='replace'));p.check_returncode()
 return p.stdout
classes=out/'classes';classes.mkdir();dex=out/'dex';dex.mkdir()
run(java/'javac','--release','17','-proc:none','-encoding','UTF-8','-cp',api,'-d',classes,R/'scripts/tv598/MumuLiveControls.java')
jar=out/'fixture.jar';run(java/'jar','--create','--file',jar,'-C',classes,'.');run(tools/'d8','--release','--min-api','24','--lib',api,'--output',dex,jar)
m=out/'AndroidManifest.xml';m.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.fingmi.tv598mumulivecontrols" android:versionCode="1" android:versionName="test"><uses-sdk android:minSdkVersion="24" android:targetSdkVersion="30"/><application android:testOnly="true" android:debuggable="true" android:allowBackup="false" android:label="TV598 ordinary key automation"/><instrumentation android:name=".MumuLiveControls" android:targetPackage="org.fingmi.tv598mumulivecontrols"/></manifest>''')
raw=out/'raw.apk';final=out/'automation.apk';run(tools/'aapt2','link','-I',api,'-o',raw,'--manifest',m)
with zipfile.ZipFile(raw,'a',compression=zipfile.ZIP_STORED) as z:
 for p in dex.glob('*.dex'):z.write(p,p.name)
key=out/'temporary.jks';run(java/'keytool','-genkeypair','-keystore',key,'-storepass','diagnostic-only','-keypass','diagnostic-only','-alias','control','-keyalg','RSA','-keysize','2048','-validity','2','-dname','CN=Disposable TV598 UI key test')
run(tools/'zipalign','4',raw,final);run(tools/'apksigner','sign','--ks',key,'--ks-pass','pass:diagnostic-only','--ks-key-alias','control',final);run(tools/'apksigner','verify',final)
assert 'uses-permission' not in run(tools/'aapt2','dump','xmltree',final,'--file','AndroidManifest.xml').decode();key.unlink();raw.unlink()
(out/'INPUT.json').write_text(json.dumps({'package':'org.fingmi.tv598mumulivecontrols','sha256':hashlib.sha256(final.read_bytes()).hexdigest(),'scope':'ordinary visible live button and paired remote/touch events; own target package; no product fields or methods'},indent=2)+'\n')
print('TV598_UI_KEY_AUTOMATION_BUILT_NOT_PRODUCT')
