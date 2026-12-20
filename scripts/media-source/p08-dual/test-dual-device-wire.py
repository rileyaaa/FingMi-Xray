from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
import hashlib
import runpy

root=Path("../tv-ci-vod-codec.py")
raw=root.read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="8e11f4196367c722e160023de85690cdd3ffdf71"
codec=runpy.run_path(str(root))
D=runpy.run_path("dual-device-wire.py")
P,S,read,join=D["Pair"],D["Sample"],D["parse"],D["correlate"]
valid="INSTRUMENTATION_STATUS: probe=DUAL_SYNTHETIC_PAIR;BOTH;31000,31100,32200,32300\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
def run(text=valid,rc=0,mode="SELECT"):
 return read(NS(stdout=text,returncode=rc),mode)
p=run();assert p==P("BOTH",31000,31100,32200,32300)
assert run(mode="OFF") is None and run(mode="DEFAULT") is None
low=valid.replace("BOTH","LOWER_ONLY")
assert run(low,mode="OFF").kind=="LOWER_ONLY" and run(low,mode="DEFAULT").kind=="LOWER_ONLY" and run(low) is None
for edit in (
 ("WITNESSED","NO_MATCH"),("STATUS_CODE: 1","STATUS_CODE: 99"),
 ("-1\n","0\n"),("31000,31100","31000,32100"),("32200,32300","31150,32300"),
 ("32200,32300","48000,48100"),("31000,31100","31000,30000"),
 ("probe=","window_id="),("BOTH","UPPER_ONLY"),("\n","\nEXTRA\n"),("31000","031000")
):
 assert run(valid.replace(*edit)) is None,edit
assert run(valid,rc=1) is None and run(valid+"z"*300) is None and run(valid+"文") is None
print("P08_DUAL_PRIVATE_PAIR_PROTOCOL 17 malformed or wrong-mode inputs refused")
pid,uid=461,10297
def item(update, offset=10000, **repl):
 keys=dict(owner=(pid,uid,0),record_tag="owned_episode",active=True,status="PLAYING",
           title="TITLE_MATCH",speed=1.,position=update-offset,updated=update)
 return NS(**(keys|repl))
base=item(29000)
samples=(S(30850,30890,30.9,item(30700)),S(31250,31300,31.30,item(31200)),
         S(32100,32140,32.14,item(32000)),S(32400,32440,32.44,item(32300)))
def bind(rows=samples,*,pair=p,mode="SELECT",env=None):
 kw=dict(codec=codec,base=base,pid=pid,uid=uid,cutoff_ms=39000)
 return join(mode,pair,rows,**(kw|(env or {})))
assert bind()
assert bind(pair=replace(p,kind="LOWER_ONLY"),mode="OFF")
assert bind(pair=replace(p,kind="LOWER_ONLY"),mode="DEFAULT")
def mutate(which,**values):
 return samples[:which]+(replace(samples[which],**values),)+samples[which+1:]
bad=(
    mutate(0,media=item(30700,status="PAUSED")),mutate(1,media=item(31200,title="TITLE_OTHER")),
    mutate(2,media=item(32000,record_tag="wrong")),mutate(3,media=item(32300,owner=(pid,uid+1,0))),
    mutate(2,media=item(32000,owner=(pid,uid,10))),mutate(3,media=item(32300,active=False)),
    mutate(3,media=item(32300,speed=2.)),mutate(0,host=float("nan")),mutate(2,host=30.4),
    mutate(3,media=item(30200)),mutate(2,upper=32900),mutate(0,lower=28900,upper=29100),
    tuple(replace(a,media=item(30900,position=20900)) for a in samples),
    mutate(3,media=item(32300,position=26000)),tuple(replace(a,media=item(a.media.updated,offset=15000)) for a in samples),
)
for i,s in enumerate(bad):
 assert not bind(s),i
assert not bind(env={"cutoff_ms":32410}) and not bind(env={"pid":pid+1})
assert not bind(pair=replace(p,second_start=31199))
assert not bind(pair=replace(p,kind="UPPER_ONLY")) and not bind(mode="OFF")
print("P08_DUAL_OWNED_GUEST_CLOCK 3 normal / 20 refusals, same public stock parser; host fixtures only")
