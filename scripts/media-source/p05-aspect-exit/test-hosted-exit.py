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
        'ROOT=PRIVATE_ROOT\nH=load_exit(ROOT)',
    'p05_owned_visual=True':'p05_aspect_exit=True',
    'ENGINE_CHECK_MPV':'ENGINE_CHECK_EXO',
    'self.now=1435.01':'self.now=1552.01',
    'assert opts["scope"]==O["SCOPE"] and opts["version"]==64 and opts["staged_same_job"] and opts["verify_once_signed"]':
        'assert opts["scope"]==H["SCALE"]["SCOPE"] and opts["version"]==79 and opts["confirmed_isolated"]',
    'def journey(tv,vod,proof,controls,emit,**opts):':'def journey(tv,proof,controls,emit,**opts):',
    '1552.0 if kind=="budget" else 1650.0':'1630.0 if kind=="budget" else 1900.0',
    'seq=STEPS[:1] if kind=="partial" else STEPS[1:2] if kind=="outoforder" else STEPS':
        'seq=() if kind=="partial" else ("P05_ORIGINAL_PRESENTED",) if kind=="outoforder" else STEPS',
    'scope=tv-p05-mpv-visual':'scope=tv-p05-aspect-exit',
    'b"p05-mpv-visual"':'b"p05-aspect-exit"',
    'tv_p05_owned_visual':'tv_p05_aspect_exit',
    'P05_V64_PACKAGE_TO_RECEIPT':'P05_EXIT_ONLY_PACKAGE_TO_RECEIPT',
    'actual stock package_info and v64 receipt':'actual stock package_info and v79 receipt',
}
for a,b in replacements.items():
    n={"ENGINE_CHECK_MPV":3,"tv_p05_owned_visual":2}.get(a,1)
    assert s.count(a)==n,(a,s.count(a),n)
    s=s.replace(a,b)
ns={"PRIVATE_ROOT":ROOT,"load_exit":runpy.run_path(str(D/"hosted_exit.py"))["load"]}
exec(compile(s,"P05_EXIT_STOCK_PACKAGE_TEST_PROJECTION","exec"),ns)
