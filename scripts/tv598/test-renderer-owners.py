#!/usr/bin/env python3
"""Current renderer lifetime and replacement methods, inert framework/transport only."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
FIXTURES={'standby-recovery-check/check-tv-renderer.py': 'ab94f4b24645cfad4506ca37e965f8c1363915cc3962bf3e1e4760319cfabdd5', 'standby-recovery-check/framework-fixture/android/os/Looper.java': '8893c04d81d201342aac6062a07ad89d46e387ae269b12df39a6e2bac5efea3b', 'standby-recovery-check/framework-fixture/android/os/Handler.java': '2526a8cc901bc060d191d07742d445717c7f38f8bbd0066c2efabbb886010203', 'media-source/test-tv-cast-replacement-retirement.py': 'e61a526907d70ebb82735a20fe435e511f149d1541cd89a860507e063224b0d8'}
SOURCES=['app/src/leanback/java/com/fingmi593/tv/TvRendererLifecycle.java']+['app/src/leanback/java/com/fongmi/android/tv/'+p+'.java' for p in ['ui/base/BaseActivity','ui/activity/HomeActivity','ui/activity/CastActivity','service/DLNARendererService','dlna/DLNAAvTransportImpl','dlna/TvCastLaunch']]
with tempfile.TemporaryDirectory(prefix='tv598-renderer-owner-') as folder:
 stage=Path(folder)
 for relative in SOURCES:
  source=ROOT/'tv/overrides'/relative
  if not source.exists():source=ROOT/relative
  target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 for name,pin in FIXTURES.items():
  raw=(REF/'scripts'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
  text=raw.decode()
  def swap(before,after):
   global text
   assert text.count(before)==1,(name,before)
   text=text.replace(before,after)
  if name=='standby-recovery-check/check-tv-renderer.py':
   # Binding retirement now captures the old connection locally before nulling
   # the field; keep the structural guard tied to that actual current sequence.
   swap('"try { unbindService(mRendererConnection); }" not in cast','"try { unbindService(connection); }" not in cast or "RendererConnection connection = mRendererConnection;" not in cast')
  if name=='media-source/test-tv-cast-replacement-retirement.py':
   swap('"private void startCastActivity(CastAction action)",','"private void startCastActivity(CastAction action)", "private boolean canLaunchCast()",')
   swap('    static class App {','    static class Build {static class VERSION {static int SDK_INT=30;} static class VERSION_CODES {static final int Q=29;}}\n    static class App {static Object activity(){return new Object();}')
   # The real current call remains; base PlaybackActivity renewal is a declared
   # facade here, not one of the transport/selection methods under test.
   swap('        void setIntent(Intent next){currentIntent=next;}','        void setIntent(Intent next){currentIntent=next;}\n        void setPlaybackIntent(Intent next){setIntent(next);}')
  raw=text.encode()
  target=stage/'scripts'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
 failed=[]
 for name in ('standby-recovery-check/check-tv-renderer.py','media-source/test-tv-cast-replacement-retirement.py'):
  run=sp.run(['python3','-I','-B',str(stage/'scripts'/name)],timeout=90)
  if run.returncode:failed.append(name)
 assert not failed,failed
print('TV598_CURRENT_RENDERER_CAST_OWNERS_PASS_INERT_ONLY_NOT_ANDROID')
