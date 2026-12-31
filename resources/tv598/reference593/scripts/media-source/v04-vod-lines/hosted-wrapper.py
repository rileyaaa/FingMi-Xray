"""Two explicitly selected V04 receipts sharing one owned stock installation path."""
from pathlib import Path
import hashlib,runpy,sys,types

HERE=Path(__file__).resolve().parent
STOCK_PIN="20803c3f4238858b3196035563709b4530a80c53"
ACTIVE=610.
BOOTSTRAP=150.
CLEANUP=118.
STATIC_SCOPE="tv-vod-line-fallback"
TAIL_SCOPE="tv-vod-line-tail"

def check(value,reason):
    if not value:raise ValueError(reason)

def pin(path,digest):
    check(path.is_file() and not path.is_symlink() and path.stat().st_size<=65000,"V04_STAGE_SOURCE")
    raw=path.read_bytes()
    check(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==digest,"V04_STAGE_SOURCE_PIN")
    return raw

def project(raw):
    check(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==STOCK_PIN,"V04_STAGE_BASE_PIN")
    s=raw.decode()
    replace={
      'ABI,CASE,STEPS,APP,HELPER=tuple(O[x] for x in ("ABI","CASE","STEPS","APP","HELPER"))':
      'ABI,APP,HELPER=tuple(O[x] for x in ("ABI","APP","HELPER"))\nCASE,STEPS=tuple(V04["ORDER"][("TAIL_" if TAIL else "")+x] for x in ("CASE","STEPS"))',
      'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_MPV","RENDER_SETTING"))':
      'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_CHECK_EXO"))',
      "ACTIVE=285.":"ACTIVE=610.",
      'run=O["run"],isolated=O["only_loopback"]':'run=V04["run"],isolated=O["only_loopback"]',
      '        vod=runpy.run_path(str(media_source/"tv-ci-vod.py"))\n':'',
      'rec["v"]==ci["P05_OWNED_VISUAL_VERSION"] and ci["P05_OWNED_VISUAL_STEPS"]=={CASE:STEPS}':
      'rec["v"]==ci["V04_VOD_LINES_TAIL_VERSION" if TAIL else "V04_VOD_LINES_VERSION"] and ci["V04_VOD_LINES_TAIL_STEPS" if TAIL else "V04_VOD_LINES_STEPS"]=={CASE:STEPS}',
      'finished=(run({**tv,"adb":route},vod,proof,controls,mark,scope=O["SCOPE"],apk_sha=pin,helper_sha=data.helper_sha,\n'
      '                      media_source=media_source,base_mp4=data.alt,deadline=cut,version=rec["v"],\n'
      '                      staged_same_job=True,verify_once_signed=True) is True and legacy_end and tuple(seen)==STEPS[:-1])':
      'finished=(run({**tv,"adb":route},proof,controls,mark,scope=V04["TAIL_SCOPE" if TAIL else "SCOPE"],declared_abi=ABI,\n'
      '                      apk_sha=pin,helper_sha=data.helper_sha,base=media_source,media=data.alt[0],\n'
      '                      seed_mkv=data.alt[1],deadline=cut,version=rec["v"]) is True\n'
      '                  and legacy_end and tuple(seen)==STEPS[:-1])',
      'if re.fullmatch(r"P05_[A-Z0-9_]{1,72}",raw):return raw':
      'if re.fullmatch(r"(?:P05|V04)_[A-Z0-9_]{1,72}",raw):return raw',
      '"VERIFIED","P05_OWNED_COMPOSED_COMPLETE"':'"VERIFIED","V04_OWNED_VOD_JOURNEY_COMPLETE"',
    }
    for old,new in replace.items():
        check(s.count(old)==1,"V04_STAGE_BASE_ANCHOR")
        s=s.replace(old,new)
    return s

def fixtures(base):
    # Fixed authored payload. Nothing is generated/downloaded on Hosted.
    base=Path(base)
    cat=runpy.run_path(str(HERE/"line-catalog.py"))
    return cat["sealed_media"](),cat["stock_seed"](base)

def load(base,*,tail=False):
    check(type(tail) is bool,"V04_STAGE_SCOPE")
    base=Path(base)
    old=base/"p05-visual/hosted.py"
    s=project(pin(old,STOCK_PIN))
    module=types.ModuleType("v04_private_stock_wrapper")
    v=runpy.run_path(str(HERE/"stock-adapter.py"))
    check(v["SCOPE"]==STATIC_SCOPE and v["TAIL_SCOPE"]==TAIL_SCOPE,"V04_STAGE_SCOPE")
    module.__dict__.update(__file__=str(old),V04=v,TAIL=tail)
    check(module.__name__ not in sys.modules,"V04_STAGE_DOUBLE_WRAP")
    sys.modules[module.__name__]=module
    try:exec(compile(s,str(old),"exec"),module.__dict__)
    finally:del sys.modules[module.__name__]
    module.__dict__["base_clip"]=fixtures
    return module.__dict__
