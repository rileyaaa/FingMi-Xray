#!/usr/bin/env python3
"""Diagnostic only: unchanged TV Java/resources with matching same-source x86 JNI.
Not a deliverable TV APK, no ARM/physical/media acceptance or dependency change.
"""
from pathlib import Path
import hashlib,io,json,os,re,subprocess as sp,sys,zipfile
sdk,pair,bridge,durable,out=map(Path,sys.argv[1:]);out.mkdir(mode=0o700)
java=Path(os.environ['JAVA_HOME'])/'bin';tools=sdk/'build-tools/37.0.0'
def sha(b):return hashlib.sha256(b).hexdigest()
def run(*a):
 p=sp.run(list(map(str,a)),stdout=sp.PIPE,stderr=sp.STDOUT)
 if p.returncode:print(p.stdout.decode(errors='replace'));p.check_returncode()
 return p.stdout
manifest=json.loads((pair/'APK_MANIFEST.json').read_text());assert manifest['source_commit']=='14215a25eda186ed9de44b018a9e2aa6288cff9e'
item=next(x for x in manifest['apks'] if x['abi']=='arm64-v8a');source=pair/item['file'];assert sha(source.read_bytes())==item['sha256']
assert sha(durable.read_bytes())=='ac8582062593bc9a7a6922c2102dd4cfafb92efe5bba29a52a285986d604364c'
with zipfile.ZipFile(durable) as z:
 names=[n for n in z.namelist() if n.endswith('/bridge.aar') or n=='bridge.aar'];assert len(names)==1
 oldaar=z.read(names[0])
with zipfile.ZipFile(io.BytesIO(oldaar)) as z:original_bindings=z.read('classes.jar')
with zipfile.ZipFile(bridge) as z:
 new_bindings=z.read('classes.jar');native=z.read('jni/x86_64/libgojni.so')
def binding_classes(raw):
 with zipfile.ZipFile(io.BytesIO(raw)) as z:return {n:sha(z.read(n)) for n in z.namelist() if n.endswith('.class')}
oldclasses=binding_classes(original_bindings);newclasses=binding_classes(new_bindings)
assert oldclasses and oldclasses==newclasses,'MATCHING_GENERATED_BINDING_CLASSES_REQUIRED'
raw=out/'raw.apk';final=out/'x86-draft-control.apk'
with zipfile.ZipFile(source) as src,zipfile.ZipFile(raw,'w',compression=zipfile.ZIP_DEFLATED) as dst:
 assert src.getinfo('resources.arsc').compress_type==zipfile.ZIP_STORED,'ORIGINAL_RESOURCE_STORAGE'
 assert src.testzip() is None and len(src.namelist())==len(set(src.namelist()))
 exact={}
 for name in src.namelist():
  if name.endswith('/') or name.startswith(('META-INF/','lib/')):continue
  data=src.read(name);dst.writestr(src.getinfo(name),data);exact[name]=sha(data)
 dst.writestr('lib/x86_64/libgojni.so',native,compress_type=zipfile.ZIP_STORED)
key=out/'temporary.jks';run(java/'keytool','-genkeypair','-keystore',key,'-storepass','diagnostic-only','-keypass','diagnostic-only','-alias','control','-keyalg','RSA','-keysize','2048','-validity','2','-dname','CN=Disposable native x86 TV draft control')
run(tools/'zipalign','-P','16','4',raw,final);run(tools/'apksigner','sign','--ks',key,'--ks-pass','pass:diagnostic-only','--ks-key-alias','control',final);run(tools/'apksigner','verify',final);run(tools/'zipalign','-c','-P','16','4',final);key.unlink();raw.unlink()
with zipfile.ZipFile(final) as z:
 assert z.getinfo('resources.arsc').compress_type==zipfile.ZIP_STORED,'DIAGNOSTIC_RESOURCE_STORAGE'
 assert all(sha(z.read(n))==h for n,h in exact.items())
 assert [n for n in z.namelist() if n.startswith('lib/')]==['lib/x86_64/libgojni.so']
 assert sha(z.read('lib/x86_64/libgojni.so'))==sha(native)
record={'state':'NATIVE_X86_DIAGNOSTIC_NOT_ARM_OR_DELIVERY_APK','source_product':manifest['source_commit'],'source_apk_sha256':item['sha256'],'changed':'Remove all ARM native files and old signing metadata; add only same-source x86_64 bridge with exactly identical generated Java binding classes, then temporary diagnostic signer. All non-native app contents unchanged. Not for playback or distribution.','exact_non_native_entry_count':len(exact),'exact_non_native_map_sha256':sha(json.dumps(exact,sort_keys=True).encode()),'exact_dex_sha256':{n:h for n,h in exact.items() if re.fullmatch(r'classes(?:\d+)?\.dex',n)},'exact_manifest_sha256':exact['AndroidManifest.xml'],'binding_class_sha256':oldclasses,'abi':'x86_64','file':final.name,'sha256':sha(final.read_bytes()),'native_sha256':sha(native),'bridge_aar_sha256':sha(bridge.read_bytes())}
(out/'CONTROL.json').write_text(json.dumps(record,indent=2)+'\n');print('TV598_X86_DRAFT_CONTROL_REPACKED_EXACT_NON_NATIVE',len(exact))
