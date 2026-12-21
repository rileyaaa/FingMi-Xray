"""Run the exact existing stock staged-package/cleanup QA with only release-case routing switched."""
from pathlib import Path
import hashlib,runpy
D=Path(__file__).resolve().parent
ROOT=D.parent
old=ROOT/"p05-visual/test-hosted.py"
raw=old.read_bytes()
assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()=="1fd6b131dbf6cf295f6f291400ce7917af062350"
s=raw.decode()
replacements={
    'HERE=Path(__file__).resolve().parent\nROOT=HERE.parent\nH=run_path(str(HERE/"hosted.py"))':
        'ROOT=PRIVATE_ROOT\nH=load_audio(ROOT)',
    'p05_owned_visual=True':'p06_track_pick=True',
    'ENGINE_CHECK_MPV':'ENGINE_CHECK_EXO',
    'self.now=1435.01':'self.now=1570.01',
    'assert opts["scope"]==O["SCOPE"] and opts["version"]==64 and opts["staged_same_job"] and opts["verify_once_signed"]':
        'assert opts["scope"]==H["SCALE"]["SCOPE"] and opts["version"]==80 and opts["confirmed_isolated"]',
    'def journey(tv,vod,proof,controls,emit,**opts):':'def journey(tv,proof,controls,emit,**opts):',
    '1552.0 if kind=="budget" else 1650.0':'1650.0 if kind=="budget" else 1900.0',
    'seq=STEPS[:1] if kind=="partial" else STEPS[1:2] if kind=="outoforder" else STEPS':
        'seq=STEPS[:1] if kind=="partial" else STEPS[1:2] if kind=="outoforder" else STEPS',
    'scope=tv-p05-mpv-visual':'scope=tv-p06-track-pick',
    'b"p05-mpv-visual"':'b"p06-track-pick"',
    'tv_p05_owned_visual':'tv_p06_track_pick',
    'P05_V64_PACKAGE_TO_RECEIPT':'P06_AUDIO_PACKAGE_TO_RECEIPT',
    'actual stock package_info and v64 receipt':'actual stock package_info and v80 receipt',
}
for a,b in replacements.items():
    n={"ENGINE_CHECK_MPV":3,"tv_p05_owned_visual":2}.get(a,1)
    assert s.count(a)==n,(a,s.count(a),n)
    s=s.replace(a,b)
ns={"PRIVATE_ROOT":ROOT,"load_audio":runpy.run_path(str(D/"hosted_audio.py"))["load"]}
exec(compile(s,"P05_EXIT_STOCK_PACKAGE_TEST_PROJECTION","exec"),ns)
