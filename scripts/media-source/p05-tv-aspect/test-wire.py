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
