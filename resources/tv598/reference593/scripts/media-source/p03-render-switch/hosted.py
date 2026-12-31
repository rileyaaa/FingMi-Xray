"""Adopt the exact existing stock visual staging and cleanup for one engine-display case."""
import hashlib
from pathlib import Path
import runpy
import sys
import types

HERE=Path(__file__).resolve().parent

def fixed(path,expected):
    if not path.is_file() or path.is_symlink() or path.stat().st_size>40000:
        raise ValueError("P03_RENDER_HOSTED_INPUT")
    b=path.read_bytes()
    if hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()!=expected:
        raise ValueError("P03_RENDER_HOSTED_PIN")
    return b

def projected(base):
    base=Path(base)
    template=base/"p05-tv-aspect/hosted-aspect.py"
    p05=base/"p05-visual/hosted.py"
    fixed(template,"d87acae1bb3cc910c375bea54ba91f516437e46e")
    raw=fixed(p05,"20803c3f4238858b3196035563709b4530a80c53")
    s=runpy.run_path(str(template))["project"](raw)
    for old,new in (
        ("P05_ASPECT_VERSION","P03_RENDER_SWITCH_VERSION"),
        ("P05_ASPECT_STEPS","P03_RENDER_SWITCH_STEPS"),
        ("ACTIVE=475.","ACTIVE=435."),
        ('TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_EXO"))',
         'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SWITCH_MPV","ENGINE_SWITCH_EXO",'
         '"ENGINE_CHECK_MPV","ENGINE_CHECK_EXO","P03_TIMED_GRID_EARLY","P03_TIMED_GRID_LATE"))'),
        ('return media["parse_control_output"](mode,response)',
         'return SCALE["WIRE"]["packet"](mode,response) if mode in SCALE["WIRE"]["MODES"].values() '
         'else media["parse_control_output"](mode,response)'),
        ("P05_OWNED_ASPECT_COMPLETE","P03_RENDER_SWITCH_COMPLETE"),
        ('r"P05_[A-Z0-9_]{1,72}"','r"(?:P05|P03|TV_ENGINE)_[A-Z0-9_]{1,72}"'),
    ):
        if s.count(old)!=1:raise ValueError("P03_RENDER_HOSTED_PROJECTION")
        s=s.replace(old,new)
    return p05,s

def load(base):
    p05,s=projected(base)
    m=types.ModuleType("tv593_p03_render_private_hosted")
    m.__dict__.update(__file__=str(p05),SCALE=runpy.run_path(str(HERE/"actor.py")))
    if m.__name__ in sys.modules:raise ValueError("P03_RENDER_HOSTED_DUPLICATE")
    sys.modules[m.__name__]=m
    try:exec(compile(s,str(p05),"exec"),m.__dict__)
    finally:del sys.modules[m.__name__]
    return m.__dict__
