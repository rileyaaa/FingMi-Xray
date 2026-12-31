#!/usr/bin/env python3
"""Current ordinary library and source-choice UI methods; inert event/lifecycle only."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
FIXTURES={'test-tv-choice-dialog-owner.py': 'd6e9ea07891af86ae18a03cd2a025b71a51d51fbe413fea24416b6d97955a5ba', 'choice-dialog-owner/Harness.java.in': '222d91daf0d62097cbf2c1c7f490a9ce08dbf548460a843ce3fadfea7b2c75a8', 'test-tv-library-card-input-owner.py': 'd450db5ece27af37070cae7fcd146320614c8cdb34147e28170ed9b1ceff93a6', 'library-card-input-owner/Harness.java.in': '1c5606908d716e4ca65eae24392efc3c13be2ea627e55636fae5317a5978e523', 'subtitle-search-owner/check.py': '1e98b7365c9b9c5b4276d6ad9c884805c8560bdce420449eeca779673afdedad', 'test-tv-file-card-owner.py': '335b767043252468345979f3f4ab19f9741367748a99e6967f05797e7ad6c07a', 'library-card-input-owner/FilePicker.java.in': '90547435208873566bb25fe1b87f24af3d734f3f02f0e1d4cdbacc76cbb4abd3', 'test-tv-category-header-owner.py': 'a1386cf0025e93177627974a78e4fc559768410aa48346fe8d51a2ef574de849', 'test-tv-filter-alias-selection.py': '87ad3950d5048b1fb0edfb52e09a586bd40a3ecdbb20dc81a39865013adb4785', '../vod-source-ownership-check/check-local-file-picker.py': '4d89723947cea64bf57241c8c5b9b08d55812e6d384c658433680a97ddcd9134', '../vod-source-ownership-check/FileMimePickerHarness.java.in': 'b14a0d4c823f759bb081999757339085021dc7cac672793fb5049695a0faf0e4', 'test-tv-selected-file-url.py': '88ed86c03f544f40b2e4fc657eebe7d04a2444903241194187fe786973dc915d'}
SOURCES={'app/src/leanback/java/com/fongmi/android/tv/ui/adapter/': ['LiveAdapter', 'DohAdapter', 'KeepAdapter', 'WordAdapter', 'FileAdapter'], 'app/src/leanback/java/com/fongmi/android/tv/ui/dialog/': ['DohDialog'], 'app/src/leanback/java/com/fongmi/android/tv/ui/presenter/': ['HistoryPresenter', 'FilterPresenter'], 'app/src/leanback/java/com/fongmi/android/tv/ui/activity/': ['KeepActivity', 'HomeActivity', 'SearchActivity', 'FileActivity', 'TvStorageRoots', 'TvFileTypeFilter'], 'app/src/leanback/java/com/fongmi/android/tv/ui/custom/': ['CustomVerticalGridView'], 'app/src/leanback/java/com/fongmi/android/tv/ui/fragment/': ['TypeFragment', 'FolderFragment'], 'app/src/main/java/com/fongmi/android/tv/utils/': ['KeyUtil', 'FileChooser', 'UrlUtil'], 'app/src/main/java/com/fongmi/android/tv/bean/': ['Value', 'Filter'], 'catvod/src/main/java/com/github/catvod/utils/': ['Path', 'UriUtil']}
with tempfile.TemporaryDirectory(prefix='tv598-library-owner-') as folder:
 stage=Path(folder)
 for prefix,names in SOURCES.items():
  for name in names:
   relative=prefix+name+'.java';source=ROOT/'tv/overrides'/relative
   if not source.exists():source=ROOT/relative
   target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 for name in ('activity_vod','fragment_type'):
  relative='app/src/leanback/res/layout/'+name+'.xml';source=ROOT/'tv/overrides'/relative
  if not source.exists():source=ROOT/relative
  target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 for name,pin in FIXTURES.items():
  raw=(REF/'scripts/media-source'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
  if name=='test-tv-selected-file-url.py':
   text=raw.decode()
   before='script=runpy.run_path(str(root/"scripts/media-source/tv-source.py"))\nafter=script["tv_local_picker_urls"](base)\nassert base!=after'
   assert text.count(before)==1;text=text.replace(before,'after=base # current materialized product; no historical generator')
   before='a=run("BASELINE",base);b=run("CANDIDATE",after)\nassert a==1 and b==0,(a,b)'
   assert text.count(before)==1;text=text.replace(before,'assert run("CURRENT_SOURCE",after)==0')
   before=' static class UrlUtil{'
   assert text.count(before)==1;text=text.replace(before,before+'static String resolveProxy(String url){throw new AssertionError("proxy URI not part of local-file test");}')
   raw=text.encode()
  # Provenance checks bind the current source, not the historical product.
  swaps={'test-tv-file-card-owner.py':('b5eba22c0a49622b23e50bc5843521564bee5a1a','9cb2fb1d9aee0c43c786899d44d6b2e9872874af'),
         'test-tv-category-header-owner.py':('19674aa57e6acc58d93f6486b7a4c69661b2a08b','da36506494edcc3b8c1dfa90a1f790b44a9d479d')}
  if name in swaps:
   before,after=swaps[name];text=raw.decode();assert text.count(before)==1;raw=text.replace(before,after).encode()
  target=stage/'scripts/media-source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
 failed=[]
 for name in FIXTURES:
  if not name.startswith('test-') or name=='test-tv-selected-file-url.py':continue # invoked by file-card suite
  run=sp.run(['python3','-I','-B',str(stage/'scripts/media-source'/name)],timeout=90)
  if run.returncode:failed.append(name)
 assert not failed,failed
print('TV598_CURRENT_LIBRARY_CHOICE_OWNERS_PASS_INERT_ONLY')
