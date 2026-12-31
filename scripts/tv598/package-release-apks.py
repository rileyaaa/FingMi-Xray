#!/usr/bin/env python3
"""Stage verified non-debuggable TV release splits, or sign only with repository Secrets.
No credential is written to repository, artifact, stdout or subprocess argument.
"""
import argparse,base64,hashlib,json,os,re,shutil,struct,subprocess,tempfile,zipfile
from pathlib import Path
PACKAGE='com.fongmi.android.tv';VERSION='v5.9.8-xray.1';CODE=598001
ABIS={'arm64-v8a':183,'armeabi-v7a':40}
# Public certificate of current repository Secrets, verified by CI and explicitly accepted
# by owner for all future releases; not the older 560/563 certificates.
EXPECTED='ee334ac47b9c7cb99dddf5bab39afb051918769472f52a274b4f1883c262dd4a'
def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def run(*args,env=None):
 p=subprocess.run(list(map(str,args)),env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 if p.returncode:raise SystemExit(Path(args[0]).name+' failed; exit '+str(p.returncode)+' (command output withheld)')
 return p.stdout.decode(errors='replace')
def certs(value):
 blocks=re.findall(r'-----BEGIN CERTIFICATE-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END CERTIFICATE-----',value)
 assert blocks,'CERTIFICATE_UNAVAILABLE';return {hashlib.sha256(base64.b64decode(re.sub(r'\s+','',b),validate=True)).hexdigest()for b in blocks}
def apk_contract(apk,tools):
 meta=run(tools/'aapt2','dump','badging',apk)
 assert "package: name='"+PACKAGE+"'" in meta and "versionCode='"+str(CODE)+"'" in meta and "versionName='"+VERSION+"'" in meta,'PRODUCTION_IDENTITY'
 assert 'application-debuggable' not in meta,'DEBUGGABLE_BUILD'
 manifest=run(tools/'aapt2','dump','xmltree',apk,'--file','AndroidManifest.xml')
 assert not re.search(r'BOOT_COMPLETED|QUICKBOOT_POWERON|\.service\.UpdateService|BIND_VPN_SERVICE',manifest),'SCOPE_BOUNDARY'
 assert not re.search(r':(?:debuggable|testOnly)\(0x[0-9a-f]+\)=true\b',manifest),'PRODUCTION_MANIFEST_FLAG'
 services=[x for x in re.split(r'(?m)^\s*E: ',manifest)if x.startswith('service ')and 'com.fingmi593.tv.TvXrayService' in x];assert len(services)==1 and re.search(r':exported\(0x[0-9a-f]+\)=false\b',services[0]),'PRIVATE_SERVICE'
 with zipfile.ZipFile(apk)as z:
  names=z.namelist();assert len(names)==len(set(names))and z.testzip()is None
  libs=[n for n in names if n.startswith('lib/')and n.endswith('.so')];abis={n.split('/')[1]for n in libs};assert len(abis)==1
  abi=abis.pop();assert abi in ABIS and len(libs)==15 and 'classes.dex'in names
  hashes={}
  for n in libs:
   b=z.read(n);assert b[:4]==b'\x7fELF'and b[5]==1 and struct.unpack('<H',b[18:20])[0]==ABIS[abi];hashes[n]=hashlib.sha256(b).hexdigest()
 return abi,hashes

def stage(project,tools,out):
 provenance=json.loads((project/'TV598_MATERIALIZATION.json').read_text());assert provenance['state']=='UNSIGNED_TV_RELEASE_BUILD_NOT_SIGNED_OR_ACCEPTED';source=provenance['source_commit'];assert re.fullmatch('[a-f0-9]{40}',source)
 files=list((project/'app/build/outputs/apk/leanback/release').glob('*.apk'));assert len(files)==2,'DUAL_ABI_ONLY';out.mkdir(exist_ok=False);rows=[]
 for apk in files:
  abi,libs=apk_contract(apk,tools)
  with zipfile.ZipFile(project/'app/open/bridge.aar')as z:
   names=[n for n in z.namelist()if n.startswith('jni/'+abi+'/')and n.endswith('.so')];assert len(names)==1 and libs['lib/'+names[0][4:]]==hashlib.sha256(z.read(names[0])).hexdigest(),'CURRENT_NATIVE_BRIDGE'
  aligned=out/(abi+'-unsigned.apk');run(tools/'zipalign','-P','16','-f','4',apk,aligned);run(tools/'zipalign','-c','-P','16','4',aligned)
  rows.append({'abi':abi,'file':aligned.name,'size':aligned.stat().st_size,'sha256':sha(aligned),'native_libraries':len(libs),'native_sha256':libs})
 assert {x['abi']for x in rows}==set(ABIS)
 (out/'UNSIGNED_MANIFEST.json').write_text(json.dumps({'state':'DUAL_ABI_UNSIGNED_NONDEBUGGABLE_RELEASE','source_commit':source,'package':PACKAGE,'versionName':VERSION,'versionCode':CODE,'apks':rows},indent=2)+'\n')
 print('UNSIGNED_RELEASE_PAIR_VERIFIED',source)

def sign(src,tools,out):
 m=json.loads((src/'UNSIGNED_MANIFEST.json').read_text());assert m['state']=='DUAL_ABI_UNSIGNED_NONDEBUGGABLE_RELEASE'and m['source_commit']==os.environ['GITHUB_SHA']and m['package']==PACKAGE and m['versionName']==VERSION and m['versionCode']==CODE
 assert {x['abi']for x in m['apks']}==set(ABIS)and len(m['apks'])==2
 # Values only live in this signing step and its private temp file; no Gradle or network access.
 data=os.environ.pop('ANDROID_KEYSTORE_BASE64','');password=os.environ.pop('ANDROID_KEYSTORE_PASSWORD','')
 if not data or not password:raise SystemExit('REPOSITORY_SIGNING_SECRETS_MISSING')
 try:key_data=base64.b64decode(re.sub(r'\s+','',data),validate=True)
 except ValueError:raise SystemExit('REPOSITORY_KEYSTORE_BASE64_INVALID')from None
 assert 0<len(key_data)<=1024*1024,'KEYSTORE_SIZE_INVALID';del data
 env=dict(os.environ,TV598_STORE_PASS=password);del password
 with tempfile.TemporaryDirectory(prefix='tv598-sign-',dir=os.environ['RUNNER_TEMP'])as tmp:
  root=Path(tmp);key=root/'release.jks';key.write_bytes(key_data);key.chmod(0o600);del key_data
  # Derive the exact alias only if the keystore contains exactly one private-key entry.
  meta=run('keytool','-J-Duser.language=en','-J-Duser.country=US','-list','-v','-keystore',key,'-storepass:env','TV598_STORE_PASS',env=env)
  aliases=re.findall(r'(?ms)^Alias name: ([^\r\n]+)\r?\n(?:(?!^Alias name:).)*?^Entry type: PrivateKeyEntry\s*$',meta);assert len(aliases)==1,'AMBIGUOUS_OR_MISSING_PRIVATE_KEY_ALIAS';alias=aliases[0];assert re.fullmatch(r'[A-Za-z0-9_. -]{1,128}',alias),'KEY_ALIAS_UNSUPPORTED'
  assert certs(run('keytool','-exportcert','-rfc','-keystore',key,'-alias',alias,'-storepass:env','TV598_STORE_PASS',env=env))=={EXPECTED},'SECRET_SIGNER_NOT_APPROVED_CURRENT_RELEASE_CERTIFICATE'
  out.mkdir(exist_ok=False);records=[]
  for row in m['apks']:
   abi=row['abi'];assert row['file']==abi+'-unsigned.apk';p=src/row['file'];assert p.stat().st_size==row['size']and sha(p)==row['sha256'];assert apk_contract(p,tools)==(abi,row['native_sha256'])
   signed=out/('FongMi-Xray-TV-'+VERSION+'-'+abi+'.apk')
   run(tools/'apksigner','sign','--ks',key,'--ks-key-alias',alias,'--ks-pass','env:TV598_STORE_PASS','--key-pass','env:TV598_STORE_PASS','--v4-signing-enabled','false','--out',signed,p,env=env)
   assert certs(run(tools/'apksigner','verify','--verbose','--print-certs-pem',signed))=={EXPECTED};run(tools/'zipalign','-c','-P','16','4',signed);assert apk_contract(signed,tools)==(abi,row['native_sha256'])
   records.append({'abi':abi,'file':signed.name,'size':signed.stat().st_size,'sha256':sha(signed),'native_libraries':15,'native_sha256':row['native_sha256'],'signer_sha256':EXPECTED})
  env.pop('TV598_STORE_PASS',None)
 receipt={'state':'SECRETS_SIGNED_PRODUCTION_PAIR_NOT_YET_ANDROID_SMOKE_OR_PUBLISHED','source_commit':m['source_commit'],'package':PACKAGE,'versionName':VERSION,'versionCode':CODE,'apks':records};(out/'APK_MANIFEST.json').write_text(json.dumps(receipt,indent=2)+'\n');print('FORMAL_SIGNER_AND_DUAL_ABI_VERIFIED',EXPECTED,m['source_commit'])

def main():
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['stage','sign']);p.add_argument('input',type=Path);p.add_argument('sdk',type=Path);p.add_argument('output',type=Path);a=p.parse_args();tools=a.sdk/'build-tools/37.0.0';assert all((tools/x).is_file()for x in ['apksigner','aapt2','zipalign']);(stage if a.mode=='stage'else sign)(a.input,tools,a.output)
if __name__=='__main__':main()
