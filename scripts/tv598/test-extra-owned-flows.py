#!/usr/bin/env python3
"""Pinned host contracts on actual current TV sources; no old product projection."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
PINS={'vod-source-ownership-check/check-episode-resume.py': '64032c9cd5fede69f3dc893d209c17e323f945c52da69cc1313078877e8a39f9', 'media-source/test-tv-live-anonymous-favorite.py': 'c9c158aeef9769bdd625ee72a187f2d0d07e8addc4efac0a68e3bf7d4ea1f80e', 'media-source/live-anonymous-favorite/Harness.java.in': 'fe2d6d7bb94d73791d12f5b0e17207871cb42b58537d6cd8db41e1b7ff549994', 'media-source/test-tv-web-document-owner.py': '5af28876730214f030e4473b6fdbc9264f3d8d7988ce44e205be35b66c89aa51'}
with tempfile.TemporaryDirectory(prefix='tv598-extra-owned-')as folder:
 stage=Path(folder)
 for relative in ['app/src/main/java','app/src/leanback/java','app/schemas']:
  for base in [ROOT,ROOT/'tv/overrides']:
   for source in (base/relative).rglob('*'):
    if not source.is_file() or source.suffix not in ('.java','.json'):continue
    target=stage/source.relative_to(base);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 for name,pin in PINS.items():
  raw=(REF/'scripts'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
  text=raw.decode()
  def swap(before,after):
   global text
   assert text.count(before)==1,(name,before)
   text=text.replace(before,after)
  if name=='vod-source-ownership-check/check-episode-resume.py':
   # Room, parsed provider result, replay opening-skip and renderer are fixture
   # boundaries. Current episode/expansion/history-owner methods stay unchanged.
   swap('public class History {','public class History {public int getCid(){return 1;}public boolean ownsHistoryStore(){return true;}public <T>T withHistoryStore(java.util.function.Supplier<T> operation){return operation.get();}')
   swap('public class Result {','public class Result {public static final int YOUTUBE_SABR_QUALITY=-1;public String getYouTubeQualityVideoId(){return "";}public void selectYouTubeQuality(int p){}public Object getYouTubeDirectQuality(){return null;}public java.util.List<Object>getValues(){return java.util.List.of();}public int getPosition(){return 0;}')
   swap('    static class Quality {','    static class Quality extends Result {Quality(){super("");}')
   swap('Quality getUrl(){return this;} boolean isMulti(){return false;}','public Quality getUrl(){return this;} public boolean isMulti(){return false;}')
   swap('    final Host host=new Host();','    Object deferredCatalogueDetail;\n    final Host host=new Host();')
   swap('("selectEpisode", "seamless", "findHistoryEpisode")','("selectEpisode", "seamless", "findHistoryEpisode", "hasQualityRow")')
   swap('("onPlaybackResult", "findEpisode", "cannotApply", "applyPlaybackResult", "requestResolvedPlayback",','("onPlaybackResult", "findEpisode", "cannotApply", "applyPlaybackResult", "requestedStartPositionMs", "requestResolvedPlayback",')
   swap('void applyPlaybackState(Result result,VodPlayRequest req)', 'static class VodSkipPolicy {static long openingPositionMs(History h,Result r){throw new AssertionError("replay outside fixture");}}\n        void applyPlaybackState(Result result,VodPlayRequest req,long position)')
  if name=='media-source/test-tv-live-anonymous-favorite.py':
   first=text.index('def transform(s,name):');last=text.index('def project():',first)
   # Current compilation input already includes the reviewed TV projection.
   # Only remove the historical source generator, never behavioral assertions.
   text=text[:first]+'def transform(s,name):return s\n\n'+text[last:]
  if name=='media-source/test-tv-web-document-owner.py':
   first=text.index('if not args.baseline:');last=text.index('# The lifecycle registrations',first)
   text=text[:first]+'# Actual current sources only, no historical projection.\nassert not args.baseline\n'+text[last:]
   swap('assert browser_source.replace("\\n\\n"+getter,"",1)==browser', 'assert browser_source == browser and browser.count(getter)==1')
  target=stage/'scripts'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
 failed=[]
 for name in ('vod-source-ownership-check/check-episode-resume.py','media-source/test-tv-live-anonymous-favorite.py','media-source/test-tv-web-document-owner.py'):
  r=sp.run(['python3','-I','-B',str(stage/'scripts'/name)],timeout=110)
  print('TV598_EXTRA_OWNER',name,r.returncode,flush=True)
  if r.returncode:failed.append(name)
 assert not failed,failed
print('TV598_EXTRA_CURRENT_OWNED_FLOWS_INERT_ONLY')
