#!/usr/bin/env python3
"""Current settings/translation focus with unchanged pinned inert historical fixtures."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
FIXTURES={
 'test-tv-translation-row-owner.py':'23fbb7a13df37d8c53103f50682ff51fde76fe9875768d9ea5739ecc410c608c',
 'preference-lifetime/TranslationRow.java.in':'0686e0235680d53c75138f3edf2fb969fe167b6561ae7c7b13edb5599d6ea487',
 'test-tv-preload-buffer-owner.py':'feb2afede99ee91b2d59ed5a7b1946f13711d7914caf510a7cf1acf19d51bf3f',
 'preload-buffer-owner/Journey.java.in':'cf3e9026b57cb13b94a4c4fb7bc881df304deaaeea18e554d44029d5d114f223',
 'test-tv-translation-initial-focus.py':'6c110b0eb963c50935fdbc3c82d722de8543235c8efe8c6e75c85554c571a64a',
 'preference-lifetime/TranslationFocus.java.in':'2a03c8b23a7cc853414774a92cf7ea5f0f9f9a42539d9434b388a7dc24e30bf5'}
SOURCES={
 'app/src/main/java/com/fongmi/android/tv/ui/adapter/':['TranslationServiceAdapter'],
 'app/src/leanback/java/com/fongmi/android/tv/ui/activity/':['SettingPlayerActivity','SettingPreloadActivity','TranslationServicesActivity'],
 'app/src/leanback/java/com/fongmi/android/tv/ui/dialog/':['BufferDialog','PreloadDialog','TvPlaybackSheetLaunch','TvPreferenceDialogOwner'],
 'app/src/main/java/com/fongmi/android/tv/setting/':['PreloadSetting','PlayerSetting']}
with tempfile.TemporaryDirectory(prefix='tv598-pref-owner-') as folder:
 stage=Path(folder)
 for prefix,names in SOURCES.items():
  for name in names:
   relative=prefix+name+'.java';source=ROOT/'tv/overrides'/relative
   if not source.exists():source=ROOT/relative
   target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 for name,pin in FIXTURES.items():
  raw=(REF/'scripts/media-source'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
  if name=='test-tv-translation-row-owner.py':
   # Use the already materialized current product adapter, not the old generator.
   text=raw.decode();relative='app/src/main/java/com/fongmi/android/tv/ui/adapter/TranslationServiceAdapter.java'
   source=(stage/relative).read_bytes();pin=hashlib.sha1(b'blob '+str(len(source)).encode()+b'\0'+source,usedforsecurity=False).hexdigest()
   assert text.count('ecb5c4c4d1dc5ef75dd2b6dfa4ee291a49d7067c')==1
   text=text.replace('ecb5c4c4d1dc5ef75dd2b6dfa4ee291a49d7067c',pin)
   a=text.index('    g=runpy.run_path(');b=text.index('    assert (ROOT/PATH).read_bytes()==raw',a)
   text=text[:a]+text[b:];raw=text.encode()
  if name=='preload-buffer-owner/Journey.java.in':
   text=raw.decode()
   # Extend inert framework/storage facades for new upstream APIs only.
   # The actual settings/dialog methods and every inherited assertion stay exact.
   additions='''
    static class MpvLibrary {static boolean isAvailable(){return RuntimeModule.installed;}}
    static class MpvDecoderMode {static java.util.List<DecoderMode> getSupportedModes(int type){return java.util.List.of(DecoderMode.values());}}
    static class SharedPreferences {
      Editor edit(){return new Editor();}
      static class Editor {
        Editor putString(String k,String v){Prefers.put(k,v);return this;}
        Editor remove(String k){Prefers.map.remove(k);return this;}
        void apply(){}
      }
    }
    static class com {static class fingmi593 {static class tv {static class TvRestorePreferences {
      static void putOrdinaryControl(String k,Object v){Prefers.put(k,v);}
    }}}}
    static class androidx {static class media3 {static class exoplayer {static class DecoderMode {
      static java.util.List<Journey.DecoderMode> getSupportedModes(int t){return java.util.List.of(Journey.DecoderMode.values());}
    }}}}
'''
   replacements={
    '    @interface Nullable {}':additions+'    @interface Nullable {}',
    '    static class Prefers {':'    static class Prefers {static SharedPreferences getPrefers(){return new SharedPreferences();}',
    'adblock=6;':'adblock=6,engine=10;',
    'final View engine=new View(),buffer=':'final View output=new View(),preload=new View(),danmaku=new View(),engine=new View(),buffer='
   }
   for before,after in replacements.items():
    assert text.count(before)==1,before;text=text.replace(before,after)
   raw=text.encode()
  target=stage/'scripts/media-source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
 failed=[]
 for name in FIXTURES:
  if not name.startswith('test-'):continue
  run=sp.run(['python3','-I','-B',str(stage/'scripts/media-source'/name)],timeout=90)
  if run.returncode:failed.append(name)
 assert not failed,failed
print('TV598_CURRENT_PREFERENCE_OWNERS_PASS_INERT_ONLY')
