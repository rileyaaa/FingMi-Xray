#!/usr/bin/env python3
"""Pinned storage UI driver inert controls only; no Android/data changes."""
from pathlib import Path
import hashlib,os,runpy,subprocess,tempfile
from types import SimpleNamespace
R=Path(__file__).resolve().parents[2];ref=Path(os.environ.get('TV598_REFERENCE',R/'test-reference'))
source=runpy.run_path(str(Path(__file__).with_name('android-storage-ui.py')))
entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')));package=entry['PACKAGE']
with tempfile.TemporaryDirectory(prefix='tv598-storage-driver-') as temp:
 folder=Path(temp);source['stage'](ref,folder,package)
 old=(ref/'scripts/media-source/test-tv-ci-source-storage.py').read_bytes()
 assert hashlib.sha256(old).hexdigest()=='a926507e7400500a2ea79e953efd65999367b3da85e9a259e7a15dc7aae339a1'
 text=old.decode();assert text.count('"FingMi-Xray"')==1
 (folder/'test-tv-ci-source-storage.py').write_text(text.replace('"FingMi-Xray"','"FongMi-Xray 598 Test"'))
 subprocess.run(['python3','-I','-B',str(folder/'test-tv-ci-source-storage.py')],check=True)
 apk=folder/'test.apk';apk.write_bytes(b'inert installed-identity fixture')
 digest=hashlib.sha256(apk.read_bytes()).hexdigest()
 for grant in (True,False):
  writes=[]
  def shell(*args):
   if args[:3]==('pm','list','packages'):return ''
   if args[:2]==('pm','path'):return 'package:/data/app/example/base.apk'
   if args[0]=='sha256sum':return digest+'  /data/app/example/base.apk'
   if args[0]=='dumpsys':return 'primaryCpuAbi=arm64-v8a versionName=5.9.8-tv-test versionCode=598'
   if args[0]=='getprop':return '30'
   if args[0]=='appops':writes.append(args);return ''
   raise AssertionError(args)
  def require(ok,label):
   if not ok:raise AssertionError(label)
  entry['installed']({'shell':shell,'adb':lambda *a,**k:SimpleNamespace(returncode=0,stdout='Success\n'),'require':require},apk,{'sha256':digest,'abi':'arm64-v8a'},grant_storage=grant)
  assert writes==([('appops','set',package,'MANAGE_EXTERNAL_STORAGE','allow')] if grant else [])
print('TV598_STORAGE_DRIVER PINNED_INERT_GUARDS_AND_NO_PREGRANT_SCOPE_NOT_ANDROID')
