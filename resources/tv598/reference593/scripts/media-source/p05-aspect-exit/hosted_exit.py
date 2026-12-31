"""Private adaptation of the existing owned stock Android11 host, single exit-only case."""
from pathlib import Path
import hashlib,runpy,sys,types
D=Path(__file__).resolve().parent
ASPECT="d87acae1bb3cc910c375bea54ba91f516437e46e"
def exact(node,want):
    if not node.is_file() or node.is_symlink() or node.stat().st_size>20000:raise ValueError("P05_EXIT_HOST_PIN")
    data=node.read_bytes()
    if hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()!=want:raise ValueError("P05_EXIT_HOST_PIN")
    return data
def load(base):
    base=Path(base)
    ref=base/"p05-tv-aspect/hosted-aspect.py"
    exact(ref,ASPECT)
    template=runpy.run_path(str(ref))
    old=base/"p05-visual/hosted.py"
    text=template["project"](exact(old,template["PIN"]))
    changes={
        'run=SCALE["run"]':'run=SCALE["normal"]',
        'P05_ASPECT_VERSION':'P05_ASPECT_EXIT_VERSION',
        'P05_ASPECT_STEPS':'P05_ASPECT_EXIT_STEPS',
        'ACTIVE=475.':'ACTIVE=402.',
        'P05_OWNED_ASPECT_COMPLETE':'P05_EXIT_ONLY_COMPLETE',
    }
    for a,b in changes.items():
        if text.count(a)!=1:raise ValueError("P05_EXIT_HOST_ROUTE_UNWITNESSED")
        text=text.replace(a,b,1)
    mode=types.ModuleType("p05_pinned_exit_only_runner")
    mode.__dict__.update(__file__=str(old),SCALE=runpy.run_path(str(D/"stock_tail.py")))
    if mode.__name__ in sys.modules:raise ValueError("P05_EXIT_HOST_ALREADY_ENTERED")
    sys.modules[mode.__name__]=mode
    try:exec(compile(text,str(old),"exec"),mode.__dict__)
    finally:del sys.modules[mode.__name__]
    return mode.__dict__
