#!/usr/bin/env python3
"""Current TV methods with pinned inert fixtures; no old product code or Android."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile

ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
FIXTURES={
 'test-tv-pending-return.py':'71700bc4c1691f77414875e281dd35e958ee9433b3179880069d08845e2e4ace',
 'test-tv-home-recommendation-refresh.py':'b96088177b033277d7b3f23654709d0a54109df31823a46dfa4ca5627c388fb8',
 'home-recommendation-refresh/Harness.java.in':'ff2a5592bd81aac65811bc8b014daee0281a1b1fb86c72b28aceed91873b8fb2',
 'test-tv-external-return-owner.py':'b3743464f1496dfd60fb0fbaa3d31731614f0475ecbd19001daff30002e24f7a',
 'external-return-owner/Harness.java.in':'8f3c4c25769dcd148aa6c7e3777c8a01f0a98a4aa650cc76d040ae5f9f303e7f',
 'test-tv-forwarded-ingress-owner.py':'a244308cab80d4e66a7ae77de5df64ccf2e58c9d6c883f17f8c46852cd314b48',
 'forwarded-ingress-owner/Harness.java.in':'9cf70c0e289f84410345113928161ee856cd08049151028231f20a0c6261f6c4',
 'home-semantic-focus/ui_doubles.py':'dfb75f0f03028aa737e882b881c5149a75f8c586548391462150ffdb6ec5d8ff'}
SOURCES={
 'app/src/leanback/java/com/fongmi/android/tv/ui/activity/':[
 'VideoActivity','HomeActivity','TvExternalResultOwner','TvForwardedPlaybackOwner','TvHomeFocus','TvRecommendationUpdate'],
 'app/src/main/java/com/fongmi/android/tv/playback/':['PlaybackIntent','ExternalPlayback'],
 'app/src/main/java/com/fongmi/android/tv/bean/':['Vod','Result','Style']}
with tempfile.TemporaryDirectory(prefix='tv598-screen-') as folder:
    stage=Path(folder)
    for prefix,names in SOURCES.items():
        for name in names:
            relative=prefix+name+'.java';source=ROOT/'tv/overrides'/relative
            if not source.exists():source=ROOT/relative
            target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    for name,pin in FIXTURES.items():
        raw=(REF/'scripts/media-source'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
        target=stage/'scripts/media-source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    failed=[]
    for name in FIXTURES:
        if not name.startswith('test-'):continue
        result=sp.run(['python3','-I','-B',str(stage/'scripts/media-source'/name)],timeout=90)
        if result.returncode:failed.append(name)
    assert not failed,failed
print('TV598_CURRENT_SCREEN_OWNER_METHODS_PASS_INERT_FRAMEWORK_ONLY')
