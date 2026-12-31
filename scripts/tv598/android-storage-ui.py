#!/usr/bin/env python3
"""Pinned ordinary file import/backup/restore against fresh disposable test app.
Synthetic configuration only; no private storage reads or instrumented product hook.
"""
from pathlib import Path
import hashlib,re,runpy,tempfile,time
PIN='b0ec4e257837793e29ab12cf915c2c3107856158a6fbdf5dc8d4921116a4f65f'

def stage(reference,folder,package):
 assert package=='com.fongmi.android.tv.tv598test'
 catalog=runpy.run_path(str(Path(__file__).with_name('android-catalog-ui.py')))
 catalog['stage'](reference,folder,package)
 raw=(reference/'scripts/media-source/tv-ci-source-storage.py').read_bytes()
 assert hashlib.sha256(raw).hexdigest()==PIN,'STORAGE_HELPER_IDENTITY'
 text=raw.decode();before='PKG="com.fongmi.android.tv"';assert text.count(before)==1;text=text.replace(before,'PKG="'+package+'"')
 before='LABEL_FILES={"FongMi-Xray","FingMi-Xray","影視","影视"}';assert text.count(before)==1
 text=text.replace(before,'LABEL_FILES={"FongMi-Xray 598 Test"}')
 # The source label is a MaterialTextView with no hint. Reading this empty
 # setting twice after verified pm clear avoids treating an editor hint as data.
 before='            old=d.editor_value()\n            req(old==("",),"STORAGE_SOURCE_NOT_PRISTINE")'
 assert text.count(before)==1
 text=text.replace(before,'            old=d.value()\n            req(old==("",) and d.value()==old,"STORAGE_SOURCE_NOT_PRISTINE")')
 (folder/'tv-ci-source-storage.py').write_text(text)

def run(old,reference,package,result,save):
 assert result['abi']=='arm64-v8a'
 row=result['storage_ui_case']={'state':'STARTED','phases':[],'scope':'fresh test app; ordinary local picker, Android manage-files permission grant/revoke, two sites cold readback, backup and successful/malformed restore; no personal backup or Core'};save()
 assert old['shell']('pm','clear',package)=='Success','STORAGE_TEST_APP_RESET'
 old['start']()
 with tempfile.TemporaryDirectory(prefix='tv598-storage-') as folder:
  folder=Path(folder);stage(reference,folder,package)
  source=runpy.run_path(str(folder/'tv-ci-source-storage.py'))
  expected=source['RESTORED'][3:]
  def phase(value):
   index=len(row['phases']);assert index<len(expected) and value==expected[index],'STORAGE_PHASE_ORDER'
   row['phases'].append(value);save();print('TV598_STORAGE_PHASE',value,flush=True)
  def note(value):
   assert re.fullmatch('STORAGE_[A-Z0-9_]{1,80}',value),'STORAGE_NOTE_SCOPE'
   row['latest_observation']=value;save();print('TV598_STORAGE_NOTE',value,flush=True)
  scoped=dict(old,storage_progress_note=note,storage_cleanup_note=note)
  assert source['run_a05'](scoped,folder,phase,abi=result['abi'],confirmed_isolated=True,seconds=540,deadline=time.monotonic()+650) is True
  assert tuple(row['phases'])==expected,'STORAGE_PHASE_INCOMPLETE'
  row['state']='PASS';save();print('TV598_STORAGE_UI PASS_ORDINARY_IMPORT_BACKUP_RESTORE',flush=True)
