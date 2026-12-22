from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("one-mode-join.py")))
Owner,Picture,Poll=(m[x] for x in ("Owner","Picture","Poll"))
owner=Owner(593,10100,"window-5",3,"record-5","scale atlas","EXO")
f=Picture(owner,3000,3300,"Fill",0)
g=Picture(owner,11000,11300,"Fill",1)
polls=tuple(Poll(owner,p-1000,p,o,1.0,True) for p,o in (
    (2100,2200),(3500,3600),(10300,10400),(11500,11600)))
ok="P05_ASPECT_MODE_AND_CLOCK_WITNESSED"
bad="P05_ASPECT_CLOCK_UNWITNESSED"
image="P05_ASPECT_SHUTTER_UNWITNESSED"
two="P05_ASPECT_TWO_PHASES_UNWITNESSED"
pairs=(f,g)
cases=(
    ("two causal brackets",ok,{}),
    ("new cold window accepted independently",ok,{}),
    ("same parity",image,dict(images=(f,g._replace(phase=0)))),
    ("both inverted",two,dict(images=(f._replace(phase=1),g._replace(phase=0)))),
    ("short inter-shutter gap",image,dict(images=(f,g._replace(begin=8299,end=8499)))),
    ("wide shutter",image,dict(images=(f._replace(end=3901),g))),
    ("pre-gate shutter",image,dict(after=3001)),
    ("late post sample",bad,dict(cut=11599)),
    ("late capture",image,dict(cut=11100)),
    ("phase boundary with physical scale unchanged",two,dict(images=(f,g._replace(begin=8769,end=9290)))),
    ("wrong visible mode",image,dict(images=(f,g._replace(mode="Zoom")))),
    ("wrong ownership of capture",image,dict(images=(f,g._replace(owner=Owner(594,10100,"window-6",3,"record-5","scale atlas","EXO"))))),
    ("one poll paused",bad,dict(polls=(*polls[:2],polls[2]._replace(playing=False),polls[3]))),
    ("repeat publication wins nothing",two,dict(polls=(polls[0],polls[0]._replace(observed=3600),*polls[2:]))),
    ("seek with plausible playing",bad,dict(polls=(*polls[:2],polls[2]._replace(media=9700),polls[3]))),
    ("time runs beyond paired budget",two,dict(images=(f,g._replace(begin=16120,end=16400,phase=1)),
         polls=(*polls[:2],Poll(owner,15100,16100,16110,1,True),Poll(owner,15700,16700,16710,1,True)),cut=17000)),
    ("wrong window clock",bad,dict(polls=(*polls[:2],polls[2]._replace(owner=Owner(593,10100,"window-6",3,"record-5","scale atlas","EXO")),polls[3]))),
    ("clock from before the mode key",two,dict(after=2300)),
)
def test_kw(extra):
    kw=dict(owner=owner,mode="Fill",images=pairs,polls=polls,after=2000,cut=12000);kw.update(extra)
    return m["join"](**kw)
for name,expected,kw in cases:
    if name.startswith("new cold"):
        fresh=Owner(594,10100,"window-6",3,"record-6","scale atlas","EXO")
        kw=dict(owner=fresh,images=tuple(x._replace(owner=fresh) for x in pairs),polls=tuple(x._replace(owner=fresh) for x in polls))
    assert (got:=test_kw(kw))==expected,(name,got,expected)
print("P05_ASPECT_ONE_MODE_ORIGINAL_TIME_MATH ",len(cases),"/",len(cases),sep="")
