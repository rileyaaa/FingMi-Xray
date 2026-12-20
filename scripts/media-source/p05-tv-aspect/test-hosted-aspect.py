"""Rehearse original owned app+helper install and scoped cleanup using fake ADB only."""
import hashlib, runpy, sys
from pathlib import Path
here=Path(__file__).resolve().parent
ref=Path(sys.argv[1]).resolve(strict=True)
receipt=Path(sys.argv[2]).resolve(strict=True)
body=(ref/"p05-visual/test-hosted.py").read_bytes()
pinned=hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()
assert pinned=="1fd6b131dbf6cf295f6f291400ce7917af062350"
s=body.decode()
head,tail=s.split('names=("normal","budget","foreign","wrong-net","wrongabi","sameuid","badbanner","changedapk","wrongtarget",',1)
tail=tail.split("with TemporaryDirectory() as temp:",1)[0]
s=head+'names=("normal","budget","foreign","wrong-net","wrongabi","sameuid","badbanner","changedapk","wrongtarget",'+tail
rep={
'HERE=Path(__file__).resolve().parent\nROOT=HERE.parent\nH=run_path(str(HERE/"hosted.py"))':
'ROOT=NEW_ROOT\nH=load_aspect(ROOT)',
'C=run_path(str(ROOT/"tv-ci-receipt.py"))':'C=run_path(str(NEW_RECEIPT))',
'p05_owned_visual=True':'p05_aspect=True',
'ENGINE_CHECK_MPV':'ENGINE_CHECK_EXO',
'self.now=1435.01':'self.now=1625.01',
'assert opts["scope"]==O["SCOPE"] and opts["version"]==64 and opts["staged_same_job"] and opts["verify_once_signed"]':
'assert opts["scope"]==H["SCALE"]["SCOPE"] and opts["version"]==68 and opts["confirmed_isolated"]',
'def journey(tv,vod,proof,controls,emit,**opts):':'def journey(tv,proof,controls,emit,**opts):',
'1552.0 if kind=="budget" else 1650.0':'1742.0 if kind=="budget" else 1900.0',
'P05_V64_PACKAGE_TO_RECEIPT':'P05_ASPECT_PACKAGE_TO_RECEIPT',
'actual stock package_info and v64 receipt':'actual stock package_info and aspect receipt',
}
for a,b in rep.items():
    assert s.count(a)==(3 if a=="ENGINE_CHECK_MPV" else 1),(a,s.count(a))
    s=s.replace(a,b)
scope=dict(load_aspect=runpy.run_path(str(here/"hosted-aspect.py"))["load"],NEW_ROOT=ref,NEW_RECEIPT=receipt)
exec(compile(s,"p05-aspect-project-host-controls","exec"),scope)
