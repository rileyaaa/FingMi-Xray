"""Explicit positives/false proof for the pinned Android 11 logical display grammar."""
from runpy import run_path
from pathlib import Path
G=run_path(str(Path(__file__).resolve().with_name("display-readback.py")))
def line(*,app=(1280,720),real=(1280,720),rotation=0,mode="ON",layer=0,density=320):
    return ('DisplayInfo{"Built-in Screen", displayId 0, FLAG_SECURE, real %d x %d,'
            ' largest app 1280 x 720, smallest app 720 x 1280, refreshRate 60.0,'
            ' rotation %d, state %s, type INTERNAL, uniqueId "local:0", app %d x %d,'
            ' density %d (160.0 x 160.0) dpi, layerStack %d, colorMode 0, removeMode 0}'%
            (*real,rotation,mode,*app,density,layer))
def dump(base=None,over="null",extra="",count=1,display="0"):
    return ("DISPLAY MANAGER (dumpsys display)\n"
            "Display Devices: size=1\n  preface-looking fake row "+line()+"\n"
            f"Logical Displays: size={count}\n  Display {display}:\n"
            f"    mDisplayId=0\n    mLayerStack=0\n    mBaseDisplayInfo={base or line()}\n"
            f"    mOverrideDisplayInfo={over}\n"+extra+"\nCallbacks: size=2\n")
d=G["read"](dump())
assert d==G["Display"]((1280,720),320,0)
assert G["read"](dump(over=line()))==d
assert G["read"](dump(base=line(app=(720,1280),real=(720,1280)),over=line(rotation=1)))==G["Display"]((1280,720),320,1)
assert G["stock_dimensions"](d,2)==(226,301)
assert G["stock_dimensions"](d,3)==(288,384)
assert G["stock_dimensions"](G["Display"]((1280,720),160,0),2)==(226,301)
assert G["stock_dimensions"](G["Display"]((1365,768),161,0),3)==(307,409)
for a in (dump(base=line(app=(1280,700))),dump(over=line(app=(960,520),real=(960,540))),
          dump(base=line(layer=1)),dump(base=line(mode="OFF")),dump(base=line(rotation=1),extra="    mDisplayId=1"),
          dump(base=line(density=600)),
          dump(display="2"),dump(count=2),dump(extra="    mBaseDisplayInfo="+line()),
          dump(extra="  Display 2:\n    mDisplayId=2"),dump(extra="Logical Displays: size=1"),
          dump().replace("    mOverrideDisplayInfo=null","    mOverrideDisplayInfo=?"),
          dump().replace("    mBaseDisplayInfo=","    unrelated="),
          dump(base=line().replace(", real 1280 x 720,",", real 1280 x 720, real 1280 x 720,"))):
    assert G["read"](a) is None,a
print("A06_API30_DEFAULT_DISPLAY 16/16 plus independent stock density and arithmetic checks")
