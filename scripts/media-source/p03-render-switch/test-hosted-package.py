"""Replay the pinned stock package/receipt tests on a synthetic API30 transport."""
from pathlib import Path
import hashlib
import runpy

ROOT=Path(__file__).resolve().parents[1]
old=ROOT/"p05-visual/test-hosted.py"
raw=old.read_bytes()
assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()=="1fd6b131dbf6cf295f6f291400ce7917af062350"
s=raw.decode()
separator="# Actual AOSP uses (reverse)"
assert s.count(separator)==1
s=s.split(separator)[0]
for a,b,n in (
    ('HERE=Path(__file__).resolve().parent\nROOT=HERE.parent\nH=run_path(str(HERE/"hosted.py"))',
     'ROOT=PRIVATE_ROOT\nH=load_private(ROOT)',1),
    ('p05_owned_visual=True','p03_render_switch=True',1),
    ('self.now=1435.01','self.now=1585.01',1),
    ('assert opts["scope"]==O["SCOPE"] and opts["version"]==64 and opts["staged_same_job"] and opts["verify_once_signed"]',
     'assert opts["scope"]==H["SCALE"]["SCOPE"] and opts["version"]==82 and opts["confirmed_isolated"]',1),
    ('def journey(tv,vod,proof,controls,emit,**opts):','def journey(tv,proof,controls,emit,**opts):',1),
    ('1552.0 if kind=="budget" else 1650.0','1702.0 if kind=="budget" else 1900.0',1),
    ('tv-p05-mpv-visual','tv-p03-render-switch',1),
    ('tv_p05_owned_visual','tv_p03_render_switch',2),
    ('P05_V64_PACKAGE_TO_RECEIPT','P03_V82_PACKAGE_TO_RECEIPT',1),
    ('and v64 receipt','and v82 receipt',1),
    ('P05_EXACT_SCOPE_AND_STAGED_INPUT','P03_EXACT_SCOPE_AND_STAGED_INPUT',1),
):
    assert s.count(a)==n,(a,s.count(a),n)
    s=s.replace(a,b)
exec(compile(s,"P03_RENDER_SWITCH_PACKAGE_TO_RECEIPT","exec"),
     {"PRIVATE_ROOT":ROOT,"load_private":runpy.run_path(str(ROOT/"p03-render-switch/hosted.py"))["load"]})
