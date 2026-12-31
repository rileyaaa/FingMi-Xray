"""Local candidate projection of the existing stock signed-package host safeguards."""
from pathlib import Path
import hashlib, runpy, sys, types

HERE=Path(__file__).resolve().parent
PIN="20803c3f4238858b3196035563709b4530a80c53"
SCOPE="tv-p05-aspect-present"
MAX_RUNNER=1120
ACTIVE=475.
BOOTSTRAP=150.
TOTAL_RESERVE=118.
MIN_START=ACTIVE+BOOTSTRAP+TOTAL_RESERVE

def project(raw):
    if hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()!=PIN:
        raise ValueError("P05_ASPECT_HOSTED_PIN")
    s=raw.decode()
    substitutes={
        'ABI,CASE,STEPS,APP,HELPER=tuple(O[x] for x in ("ABI","CASE","STEPS","APP","HELPER"))':
        'ABI,CASE,STEPS,APP,HELPER=tuple(SCALE[x] for x in ("ABI","CASE","STEPS","APP","HELPER"))',
        'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_MPV","RENDER_SETTING"))':
        'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_EXO"))',
        "ACTIVE=285.":"ACTIVE=475.",
        'run=O["run"],isolated=O["only_loopback"]':'run=SCALE["run"],isolated=O["only_loopback"]',
        'rec["v"]==ci["P05_OWNED_VISUAL_VERSION"] and ci["P05_OWNED_VISUAL_STEPS"]=={CASE:STEPS}':
        'rec["v"]==ci["P05_ASPECT_VERSION"] and ci["P05_ASPECT_STEPS"]=={CASE:STEPS}',
        'finished=(run({**tv,"adb":route},vod,proof,controls,mark,scope=O["SCOPE"],apk_sha=pin,helper_sha=data.helper_sha,\n'
        '                      media_source=media_source,base_mp4=data.alt,deadline=cut,version=rec["v"],\n'
        '                      staged_same_job=True,verify_once_signed=True) is True and legacy_end and tuple(seen)==STEPS[:-1])':
        'finished=(run({**tv,"adb":route},proof,controls,mark,scope=SCALE["SCOPE"],apk_sha=pin,helper_sha=data.helper_sha,\n'
        '                      base=media_source,base_mp4=data.alt,deadline=cut,version=rec["v"],\n'
        '                      confirmed_isolated=True) is True and legacy_end and tuple(seen)==STEPS[:-1])',
        '"VERIFIED","P05_OWNED_COMPOSED_COMPLETE"':'"VERIFIED","P05_OWNED_ASPECT_COMPLETE"',
    }
    for a,b in substitutes.items():
        if s.count(a)!=1:raise ValueError("P05_ASPECT_HOSTED_ANCHOR")
        s=s.replace(a,b)
    return s

def load(base):
    base=Path(base)
    old=base/"p05-visual/hosted.py"
    if old.is_symlink() or not old.is_file() or old.stat().st_size>40000:
        raise ValueError("P05_ASPECT_HOSTED_SCOPE")
    mode=types.ModuleType("p05_aspect_private_stock_scope")
    mode.__dict__.update(__file__=str(old),SCALE=runpy.run_path(str(HERE/"scale-stock.py")))
    if mode.__name__ in sys.modules:raise ValueError("P05_ASPECT_MULTIPLE_SCOPE")
    sys.modules[mode.__name__]=mode
    try:exec(compile(project(old.read_bytes()),str(old),"exec"),mode.__dict__)
    finally:del sys.modules[mode.__name__]
    return mode.__dict__
