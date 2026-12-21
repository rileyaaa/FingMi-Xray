"""Package only the synthetic exit-only mode, projecting the exact existing owner helper."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
SCOPE="tv-p05-aspect-exit"
MODE=b"PV_MODE_EXIT_SEED"
NEEDED=(MODE,b"P05_EXIT_FOCUS_SEEDED_UNSCORED",b"ExitSeed")
STOCK="f597b674ea0f60ce9d46bee6dc2d943a75b45a2b"
EXTRA=("ScaleDpad.java","ScalePixels.java","ScaleReader.java","ScaleActor.java","ExitSeed.java")
PREV='''            else if(ScaleWhole.MODE.equals(mode)){
                String reply=ScaleWhole.android(ui);
                mark(reply);
                done=reply.startsWith(ScaleWhole.PREFIX);
            }'''
NEW='''            else if(ExitSeed.MODE.equals(mode)){
                String reply=ExitSeed.android(ui);
                mark(reply);
                done=reply.equals(ExitSeed.SUCCEEDED);
            }'''

def guard(ok,code):
    if not ok:raise ValueError(code)

def original(base):
    reference=base/"p05-tv-aspect/project-scale.py"
    guard(reference.is_file() and not reference.is_symlink(),"P05_EXIT_PROJECTION_REFUSED")
    raw=reference.read_bytes()
    from hashlib import sha1
    pin=sha1(f"blob {len(raw)}\0".encode("ascii")+raw).hexdigest()
    guard(len(raw)<=10_000 and pin==STOCK,"P05_EXIT_PROJECTION_REFUSED")
    return runpy.run_path(str(reference))

def project(base,source,private):
    p=original(base)
    p["cook"](source,private)
    f=private/"WholeProof.java"
    s=f.read_text()
    for previous,added in ((PREV,NEW),('"PV_MODE_FULL",','"PV_MODE_EXIT_SEED",'),
                          ('if(ScaleWhole.MODE.equals(mode))mark(ScaleWhole.REJECTED);',
                           'if(ExitSeed.MODE.equals(mode))mark("P05_EXIT_SEED_OWNER_UNWITNESSED");')):
        guard(s.count(previous)==1,"P05_EXIT_HELPER_ANCHOR")
        s=s.replace(previous,added,1)
    guard("ScaleWhole" not in s and "PV_MODE_FULL" not in s,"P05_EXIT_OLD_RATIO_MODE_REFUSED")
    f.write_text(s)
    (private/"ScaleWhole.java").unlink()
    (private/"ExitSeed.java").write_bytes(p["get"](HERE/"ExitSeed.java"))
    guard(all((private/k).exists() for k in EXTRA),"P05_EXIT_HELPER_SCOPE")
    return p

def build(gate,sdk,work,*,base,source,builder,scope):
    work=Path(work); base=Path(base); builder=Path(builder)
    guard(scope==SCOPE and work.is_dir() and not work.is_symlink(),"P05_EXIT_BUILD_SCOPE")
    private=work/"exit-only-helper-source"
    p=project(base,Path(source),private)
    recipe=p["builder_source"](p["get"](builder))
    guard(recipe.count('"ScaleWhole.java"')==1,"P05_EXIT_BUILDER_ANCHOR")
    recipe=recipe.replace('"ScaleWhole.java"','"ExitSeed.java"',1)
    supplied={"__name__":"p05_exit_only_private_builder","__file__":str(builder)}
    exec(compile(recipe,str(builder),"exec"),supplied)
    guard(supplied["MAX_HELPER"]==128*1024,"P05_EXIT_HELPER_SIZE_CAP")
    supplied["SOURCE"]=private
    old=supplied["verify_code"]
    def verify(code,generated):
        old(code,generated)
        guard(all(t in code for t in NEEDED) and b"PV_MODE_FULL" not in code and b"P05_MODE_BATCH_PRIVATE;" not in code,
              "P05_EXIT_DEX_WIRE_SCOPE")
    supplied["verify_code"]=verify
    return supplied["build"](gate,sdk,work)
