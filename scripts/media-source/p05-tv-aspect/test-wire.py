from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
import runpy
K=runpy.run_path(str(Path(__file__).with_name("scale-wire-host.py")))
owner=K["OWNER"](81,10018,"wms:id",3000,"media:session","Atlas Scale Proof","EXO")
seq=[];fields=[]
for i in range(4):
    start=10000+i*16000;media=6600+i*16000
    seq.extend(K["Poll"](owner,media+k*3080,start+k*3080,start+k*3080+55,1.0,True) for k in range(3))
    fields.append(",".join(map(str,(0 if i==0 else start-92,0,start+150,start+193,1,start+3270,start+3330))))
raw="\n".join((K["PREFIX"]+";".join(fields),K["STATUS"],K["RESULT"],K["ACCEPT"]))+"\n"
read=lambda text,code=0:K["parse"](SimpleNamespace(returncode=code,stdout=text))
test=read(raw)
assert test is not None
assert K["join"](test,owner,seq,68000)==("P05_SCALE_PHOTOS_AND_CLOCKS_WITNESSED",K["PHASES"])
bad=[
  (raw,1),(raw+"another status\n",0),(raw.replace("P05_MODE_BATCH_PRIVATE","P05_MODE_OTHER_PRIVATE"),0),
  (raw.replace(K["RESULT"],"INSTRUMENTATION_RESULT: signal=NO_MATCH"),0),
  (raw.replace(K["ACCEPT"],"INSTRUMENTATION_CODE: 0"),0),
  (raw.replace(fields[1],fields[0]),0),
  (raw.replace(fields[0],fields[0].replace("0,0,","1,0,",1)),0),
  (raw.replace("1,13270","0,13270"),0),
  (raw.replace("13270","80270"),0), (raw.replace("10000","00000"),0),
  (raw.replace(fields[0]+";", ""),0),
  (raw.replace("103", "Ö103"),0)
]
# Exact false cases must actually mutate the chosen wire.
bad=[z for z in bad if z[0]!=raw or z[1]!=0]
for wire,code in bad:assert read(wire,code) is None,(wire,code)
bad_owner=replace(owner,session="other")
bad_series=[seq[1:],seq+seq,seq[:4]+[seq[4]._replace(owner=bad_owner)]+seq[5:],
            [x._replace(media=x.media+7500) for x in seq],
            [x._replace(playing=False) if i==4 else x for i,x in enumerate(seq)],
            [x._replace(published=x.published-6300) for x in seq]]
for z in bad_series: assert K["join"](test,owner,z,68000)[0]==K["UNWITNESSED"]
assert K["join"](test,owner,seq,63000)[0]==K["UNWITNESSED"]
print(f"P05_SCALE_SINGLE_WIRE_HOST 1/1 and {len(bad)+len(bad_series)+1}/{len(bad)+len(bad_series)+1} authentic-clock/unit/codec-scope negative controls")
print("P05_SCALE_ANDROID_AND_FINAL_BACK_NOT_RUN")

# Exact Media3 1.11.1 steady-state position-publish interval is 3000 ms.
# New displays are independently measured, but one publication before/after
# the resize key may be exactly the same. 12 distinct x 3000 needs a span of
# at least 33000ms; this complete 27250ms valid trace cannot pass that rule.
def steady(api, jump=0):
    boot=100000
    offset=6310
    ranges=[(0,700,3700,6250,760,3760),(6000,6700,9700,12250,6760,10160),
            (15000,15700,18700,21250,15760,18760),(21000,21700,24700,27250,21760,26120)]
    anchor=api["OWNER"](81,10018,"wms",1,"media","scope","EXO")
    seq=[]; packed=[]; previous=0
    for i,(pub,a,b,c,u,v) in enumerate(ranges):
        k=jump if i==1 else 0
        seq.extend(api["Poll"](anchor,offset+pub+3000*j+k,boot+pub+3000*j,boot+t,1.,True)
                   for j,t in enumerate((a,b,c)))
        row=(0 if i==0 else boot+(previous+a)//2, ((offset+u)//8000)%2, boot+u,boot+u+60,
             ((offset+v)//8000)%2,boot+v,boot+v+60)
        packed.append(",".join(str(z) for z in row));previous=c
    raw="\n".join((api["PREFIX"]+";".join(packed),api["STATUS"],api["RESULT"],api["ACCEPT"]))+"\n"
    test=api["parse"](SimpleNamespace(returncode=0,stdout=raw))
    assert test is not None
    return test,anchor,seq,boot+30394
assert K["join"](*steady(K))==("P05_SCALE_PHOTOS_AND_CLOCKS_WITNESSED",K["PHASES"])
for jump in (1,-1,8000):
    assert K["join"](*steady(K,jump))[0]==K["UNWITNESSED"]
t,w,clocks,end=steady(K)
for replaced in (
    [x._replace(playing=False) if i==3 else x for i,x in enumerate(clocks)],
    [x._replace(speed=0.0) if i==3 else x for i,x in enumerate(clocks)],
    [x._replace(owner=replace(w,wms="other")) if i==3 else x for i,x in enumerate(clocks)],
    [x._replace(published=x.published-3000) if i==3 else x for i,x in enumerate(clocks)],
):
    assert K["join"](t,w,replaced,end)[0]==K["UNWITNESSED"]
assert K["join"](t,w,clocks,end-3200)[0]==K["UNWITNESSED"]
if len(__import__("sys").argv)>1:
    baseline=runpy.run_path(str(Path(__import__("sys").argv[1])))
    assert baseline["join"](*steady(baseline))[0]==baseline["UNWITNESSED"]
    print("P05_REAL_3S_CLOCK_OLD_RULE_CONTRAST_REPRODUCED")
print("P05_REAL_3S_CLOCK_CONTROL 1 complete / 8 impossible, mutated, stale, frozen and late proofs rejected")


observed=[]
result=K["join"](*steady(K),advice=observed.append)
assert result==("P05_SCALE_PHOTOS_AND_CLOCKS_WITNESSED",K["PHASES"]) and observed==[]
result=K["join"](*steady(K,1),advice=observed.append)
assert result==(K["UNWITNESSED"],()) and observed==["P05_SCALE_CLOCK_2_CONTINUITY_UNWITNESSED"]
observed=[]
result=K["join"](t,w,clocks[:-1],end,advice=observed.append)
assert result==(K["UNWITNESSED"],()) and observed==["P05_SCALE_CLOCK_0_INVALID_SAMPLE_SET"]
observed=[]
short=clocks[:-1]+[clocks[-1]._replace(observed=clocks[-1].observed+7500)]
result=K["join"](t,w,short,end,advice=observed.append)
assert result==(K["UNWITNESSED"],()) and observed==["P05_SCALE_CLOCK_4_BRACKET_UNWITNESSED"]
print("P05_CLOCK_REASONS 4/4 only fixed reason; no raw observations")
