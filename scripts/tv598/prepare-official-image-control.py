#!/usr/bin/env python3
"""Select complete newer official SDK images; no extracted/replaced translator blobs.
Uses only already accepted SDK license state. Never answers a new agreement prompt.
"""
from pathlib import Path
import hashlib,json,os,re,runpy,subprocess as sp,sys,urllib.request,xml.etree.ElementTree as ET
root,sdk,reference=map(Path,sys.argv[1:4]);api=int(sys.argv[4]);assert api in (31,32,35,36)
plan_path='.ac/tv598-android12-image-control.json' if api in (31,32) else '.ac/tv598-newer-image-control.json'
plan=json.loads(Path(__file__).resolve().parents[2].joinpath(plan_path).read_text());pin=plan['images'][str(api)];image=pin['path'];assert image==f'system-images;android-{api};google_apis;x86_64'
assert os.environ.get('GITHUB_REPOSITORY')=='rileyaaa/FingMi-Xray' and os.environ.get('GITHUB_REF')=='refs/heads/tv-598-clean'
assert not root.exists();root.mkdir(mode=0o700);entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')));old=entry['load_reference'](reference);old['sdk_tools'](root,sdk)
url='https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-3.xml'
with urllib.request.urlopen(url,timeout=40) as response:raw=response.read(8*1024*1024+1)
assert len(raw)<=8*1024*1024
xml=ET.fromstring(raw)
def tag(e):return e.tag.rsplit('}',1)[-1]
def child(e,k):return next((x for x in e if tag(x)==k),None)
def value(e,k):return child(e,k).text
packages=[p for p in xml if tag(p)=='remotePackage' and p.attrib.get('path')==image];assert len(packages)==1;p=packages[0]
license_id=child(p,'uses-license').attrib['ref'];terms=[n.text for n in xml if tag(n)=='license' and n.attrib.get('id')==license_id];assert len(terms)==1 and license_id=='android-sdk-license' and hashlib.sha256(terms[0].encode()).hexdigest()==pin['license_text_sha256'],'IMAGE_LICENSE_CHANGED'
complete=child(child(child(p,'archives'),'archive'),'complete')
assert value(child(p,'revision'),'major')==str(pin['revision']) and child(p,'channelRef').attrib['ref']=='channel-0'
assert value(complete,'url')==pin['url'] and value(complete,'checksum')==pin['sha1'] and int(value(complete,'size'))==pin['size'],'OFFICIAL_IMAGE_IDENTITY_CHANGED'
licenses=sdk/'licenses';assert licenses.is_dir()
def license_state():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in licenses.iterdir() if p.is_file()}
before=license_state();assert 'android-sdk-license' in before
folder=sdk/f'system-images/android-{api}/google_apis/x86_64'
preinstalled=(folder/'source.properties').read_text() if (folder/'source.properties').is_file() else ''
prior_revision=re.search(r'(?m)^Pkg\.Revision\s*=\s*(\d+)',preinstalled)
intake={'api':api,'expected_revision':pin['revision'],'preinstalled_revision':int(prior_revision[1]) if prior_revision else None,'scope':'Disposable CI SDK only; update whole official package if its existing revision differs, never relax the pinned revision or accept a new license.'}
(root/'image-intake.json').write_text(json.dumps(intake,indent=2)+'\n')
for name,path in [('emulator',sdk/'emulator/emulator'),(image,folder/'system.img')]:
 if not path.is_file() or (name==image and intake['preinstalled_revision']!=pin.get('source_properties_revision',pin['revision'])):
  result=sp.run([str(sdk/'cmdline-tools/latest/bin/sdkmanager'),'--sdk_root='+str(sdk),'--install',name],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=900)
  assert license_state()==before,'SDK_LICENSE_STATE_CHANGED'
  assert result.returncode==0 and not re.search(r'accept\?|\[y/N\]|license.*not accepted',result.stdout,re.I),'SDK_INSTALL_NEEDS_AUTHORIZATION_OR_REPAIR'
props=(folder/'source.properties').read_text();revision=re.search(r'(?m)^Pkg\.Revision\s*=\s*(\d+)',props)
intake['installed_revision']=int(revision[1]) if revision else None
(root/'image-intake.json').write_text(json.dumps(intake,indent=2)+'\n')
# These official API31/32 archives themselves retain older Pkg.Revision
# values in source.properties. SDK package.xml carries the repository revision.
# Enforce both independently; do not reinterpret the guest property as archive ID.
package_xml=(folder/'package.xml').read_bytes()
local_packages=[n for n in ET.fromstring(package_xml).iter() if tag(n)=='localPackage' and n.attrib.get('path')==image]
assert len(local_packages)==1,'OFFICIAL_INSTALLED_PACKAGE_IDENTITY'
installed_package_revision=int(value(child(local_packages[0],'revision'),'major'))
intake.update(installed_package_revision=installed_package_revision,source_properties_sha256=hashlib.sha256(props.encode()).hexdigest(),package_xml_sha256=hashlib.sha256(package_xml).hexdigest())
(root/'image-intake.json').write_text(json.dumps(intake,indent=2)+'\n')
assert installed_package_revision==pin['revision'],'OFFICIAL_INSTALLED_PACKAGE_REVISION_DOES_NOT_MATCH_PIN'
assert revision and int(revision[1])==pin.get('source_properties_revision',pin['revision']),'OFFICIAL_SOURCE_PROPERTIES_REVISION_DOES_NOT_MATCH_PIN'
assert re.search(r'(?m)^AndroidVersion.ApiLevel\s*=\s*'+str(api)+r'\s*$',props)
sp.run([str(sdk/'cmdline-tools/latest/bin/avdmanager'),'create','avd','--name',entry['AVD'],'--package',image,'--path',str(root/'avd'/f"{entry['AVD']}.avd")],input='no\n',text=True,check=True,timeout=90)
config=root/'avd'/f"{entry['AVD']}.avd"/'config.ini';body=config.read_text()
for key,value in {'hw.keyboard':'yes','hw.lcd.width':'1280','hw.lcd.height':'720','hw.lcd.density':'213','showDeviceFrame':'no'}.items():body=re.sub(r'(?m)^'+re.escape(key)+r'\s*=.*\n?','',body)+f'\n{key}={value}\n'
config.write_text(body)
record={'api':api,'image':image,'revision':pin['revision'],'official_package':pin,'metadata_url':url,'metadata_sha256':hashlib.sha256(raw).hexdigest(),'host_netns':os.readlink('/proc/self/ns/net'),'sdk_license':'preexisting unchanged; no new acceptance','reference':entry['REFERENCE'],'driver_sha256':entry['DRIVER_SHA'],'scope':'Complete official comparison image only, never redistributed or transplanted into older image'}
(root/'environment.json').write_text(json.dumps(record,indent=2)+'\n');print('TV598_OFFICIAL_NEWER_IMAGE_PREPARED',api,pin['revision'])
