import runpy, pathlib
p=runpy.run_path(str(pathlib.Path(__file__).with_name("scale-travel.py")))
A,P,T,S=p["Anchor"],p["Picture"],p["Press"],p["Sample"]
owner=A(81,10018,"wms:id",3000,"media:session","Atlas Scale Proof","EXO")
def make(start,media,before,after,phase=0):
    ack=(start-92 if before else 0)
    clocks=tuple(S(owner,media+i*3080,start+i*3080,start+i*3080+55,1.0,True) for i in range(3))
    frames=(P(owner,start+150,start+193,after,phase),P(owner,start+3270,start+3330,after,1-phase))
    press=None if not before else T(owner,ack,before,after,True,1)
    return (after,press,frames,clocks)
# Captures at media 6600 and 9720, safely opposite sides of a real source phase
# transition. Media positions monotonically advance between the four modes.
stages=[make(10000,6600,"","Original"),make(26000,22600,"Original","Fill"),
        make(42000,38600,"Fill","Zoom"),make(58000,54600,"Zoom","Original")]
def verify(x): return p["complete"](owner,x,deadline=68000)
assert verify(stages)
def change(i,x):
    r=stages.copy()
    r[i]=x
    return r
def pic(i,j,**kw):
    tag,press,frames,clocks=stages[i]
    f=list(frames);f[j]=f[j]._replace(**kw)
    return change(i,(tag,press,f,clocks))
def clock(i,j,**kw):
    tag,press,frames,clocks=stages[i]
    f=list(clocks);f[j]=f[j]._replace(**kw)
    return change(i,(tag,press,frames,f))
def tap(i,**kw):
    tag,press,frames,clocks=stages[i]
    return change(i,(tag,press._replace(**kw),frames,clocks))
x=[
    stages[:3],stages[::-1],change(1,stages[0]),
    tap(2,count=2),tap(2,count=0),tap(1,stable=False),tap(1,before="Zoom"),
    tap(3,after="Fill"),tap(1,ack=26220),tap(1,ack=15100),
    pic(1,1,phase=0),pic(1,1,mode="Original"),
    pic(1,1,owner=A(82,10018,"wms:id",3000,"media:session","Atlas Scale Proof","EXO")),
    pic(1,1,begin=33000),pic(1,1,end=35000),
    clock(2,1,playing=False),clock(2,1,speed=2.0),
    clock(2,1,media=38600),clock(2,1,published=42000),
    clock(2,0,observed=43000),clock(2,1,media=42400),
    tuple((t,k,v,tuple(x._replace(media=x.media-6600) for x in s)) for t,k,v,s in stages)
]
for i,v in enumerate(x):assert not verify(v),i
assert not p["complete"](owner,stages,deadline=63300)
print(f"P05_SCALE_TRAVEL_CROSSCHECK 1/1; {len(x)+1}/{len(x)+1} stale product clock, wrong phase, owner and duplicate key controls")
print("P05_LOCAL_MODEL_ONLY: no stock Android playback or receipt")
