#!/usr/bin/env python3
"""Copy exact DEX and native payloads into separate permissionless diagnostic shells.
No decompilation, mixed bindings, product downgrade, original app install or network.
"""
from pathlib import Path
import hashlib,json,os,re,subprocess as sp,sys,zipfile
sdk,legacy,pair,out=map(Path,sys.argv[1:]);out.mkdir(mode=0o700);root=Path(__file__).parent
java=Path(os.environ['JAVA_HOME'])/'bin';tools=sdk/'build-tools/37.0.0';api=sdk/'platforms/android-37.0/android.jar'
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
plan=json.loads((root.parents[1]/'.ac/tv598-native-input-control.json').read_text());current=json.loads((pair/'APK_MANIFEST.json').read_text());assert current['source_commit']==plan['source_commit']
manifest=out/'AndroidManifest.xml';manifest.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.fingmi.tv598nativeinputcontrol" android:versionCode="1" android:versionName="control"><uses-sdk android:minSdkVersion="24" android:targetSdkVersion="30"/><application android:testOnly="true" android:debuggable="true" android:allowBackup="false" android:usesCleartextTraffic="false" android:label="TV598 exact input comparison"><activity android:name=".NativeInputControl" android:exported="true"/></application></manifest>''')
classes=out/'classes';classes.mkdir();dex=out/'dex';dex.mkdir();run(java/'javac','--release','17','-encoding','UTF-8','-cp',api,'-d',classes,root/'NativeInputControl.java')
jar=out/'own.jar';run(java/'jar','--create','--file',jar,'-C',classes,'.');run(tools/'d8','--release','--min-api','24','--lib',api,'--output',dex,jar);assert [p.name for p in dex.glob('*.dex')]==['classes.dex']
key=out/'temporary.jks';run(java/'keytool','-genkeypair','-keystore',key,'-storepass','diagnostic-only','-keypass','diagnostic-only','-alias','control','-keyalg','RSA','-keysize','2048','-validity','2','-dname','CN=Disposable TV598 exact historical JNI comparison')
rows=[]
for group,items,folder in [('legacy563-pinned',plan['legacy'],legacy),('current-'+current['source_commit'][:7],current['apks'],pair)]:
 for item in items:
  abi=item['abi'];source=folder/item['file'];assert hashlib.file_digest(source.open('rb'),'sha256').hexdigest()==item['sha256']
  with zipfile.ZipFile(source) as z:
   assert len(z.namelist())==len(set(z.namelist())) and z.testzip() is None
   names=sorted([n for n in z.namelist() if re.fullmatch(r'classes(?:[2-9]|[1-9][0-9]+)?\.dex',n)],key=lambda n:1 if n=='classes.dex' else int(n[7:-4]));assert names==['classes.dex']+['classes'+str(i)+'.dex' for i in range(2,len(names)+1)]
   ds={n:z.read(n) for n in names};native=z.read('lib/'+abi+'/libgojni.so');nh=hashlib.sha256(native).hexdigest()
   expected=item.get('native_sha256') or plan['current_native'][abi];assert nh==expected
   assert any(b'Lgo/Seq;' in b for b in ds.values()) and any((b'LlibXray/LibXray;' if group.startswith('legacy') else b'Lcom/fingmi593/bridge/Bridge;') in b for b in ds.values())
  raw=out/(group+'-'+abi+'-raw.apk');final=out/(group+'-'+abi+'.apk');run(tools/'aapt2','link','-I',api,'-o',raw,'--manifest',manifest)
  with zipfile.ZipFile(raw,'a',compression=zipfile.ZIP_STORED) as z:
   for name,body in ds.items():z.writestr(name,body)
   z.write(dex/'classes.dex','classes'+str(len(ds)+1)+'.dex');z.writestr('lib/'+abi+'/libgojni.so',native)
  run(tools/'zipalign','-P','16','4',raw,final);run(tools/'apksigner','sign','--ks',key,'--ks-pass','pass:diagnostic-only','--ks-key-alias','control',final);run(tools/'apksigner','verify',final)
  assert 'uses-permission' not in run(tools/'aapt2','dump','xmltree',final,'--file','AndroidManifest.xml').decode()
  with zipfile.ZipFile(final) as z:
   assert all(z.read(n)==b for n,b in ds.items()) and z.read('lib/'+abi+'/libgojni.so')==native
  rows.append({'group':group,'abi':abi,'legacy':group.startswith('legacy'),'file':final.name,'sha256':hashlib.file_digest(final.open('rb'),'sha256').hexdigest(),'source_commit':current['source_commit'] if not group.startswith('legacy') else 'historical563-pinned-published-input','source_apk_sha256':item['sha256'],'native_sha256':nh,'exact_original_dex_sha256':{n:hashlib.sha256(b).hexdigest() for n,b in ds.items()}});raw.unlink()
key.unlink();(out/'CONTROL.json').write_text(json.dumps({'state':'EXACT_DEX_JNI_DIAGNOSTIC_NOT_TV_INSTALLER','scope':'same permissionless launcher and image; original DEX/native exact, but not the original full app manifest or actual MuMu installed APK','apks':rows},indent=2)+'\n');print('TV598_EXACT_OLD_NEW_INPUTS_BUILT')
