"""Bounded single-mode observation core, using only a caller-owned playback actor.
No shell invocations, screen files, locator guesses, keys, or workflow decisions.
"""
from pathlib import Path
from runpy import run_path
from math import isfinite

M=run_path(str(Path(__file__).with_name("one-mode-join.py")))
Poll,Picture,Owner=(M[k] for k in ("Poll","Picture","Owner"))

def need(ok,why):
    if not ok: raise ValueError(why)

def run(io,owner,mode,box,pixels,*,after,wall_cut,now,sleep):
    # Host deadline and guest publication clock are independent.
    need(type(wall_cut) is float and isfinite(wall_cut) and 14<=wall_cut-now()<=60
         and type(after) is int and after>0 and type(owner) is Owner
         and mode in M["MODES"] and type(box) is tuple and len(box)==4
         and all(type(x) is int for x in box) and
         0<=box[0]<box[2]<=1920 and 0<=box[1]<box[3]<=1920,
         "P05_ASPECT_SHUTTER_SCOPE")
    gap=M["W"]["IMAGE_GAP_MS"]
    endpoint=M["W"]["PAIR_EDGE_MS"]
    period=M["J"]["PER_PHASE"]
    edge=M["J"]["EDGE_MARGIN"]
    sequence=[];rejected=0;images=[]
    def room():
        return wall_cut-now()
    def at(t):
        need(type(t) is int and t>=after and room()>0,"P05_ASPECT_SHUTTER_TIME")
        return t
    for _ in range(96):
        if room()<=.6:break
        x=io.poll()
        need(type(x) is Poll and x.owner==owner and x.playing is True and x.speed==1 and
             at(x.observed)>=x.published>0 and 0<=x.observed-x.published<=endpoint and
             type(x.media) is int and 0<=x.media<M["J"]["MEDIA_END"] and
             (not sequence or x.observed>=sequence[-1].observed),"P05_ASPECT_SHUTTER_CLOCK")
        if not sequence or x.observed>sequence[-1].observed:
            if sequence:
                need(M["W"]["_movement"](sequence[-1],x,same_publication=True),
                     "P05_ASPECT_SHUTTER_CONTINUITY")
            sequence.append(x)
        elif x!=sequence[-1]:
            raise ValueError("P05_ASPECT_SHUTTER_CLOCK")
        if len(images)==2:
            boundary=at(io.guest())
            if M["join"](owner, mode, tuple(images), tuple(sequence),after=after,cut=boundary)==                   "P05_ASPECT_MODE_AND_CLOCK_WITNESSED":
                need(io.still(owner,box) is True and room()>0,"P05_ASPECT_SHUTTER_OWNER")
                return "P05_ASPECT_MODE_AND_CLOCK_WITNESSED"
            if x.observed>images[-1].end+endpoint:break
        elif room()>1.4 and x.observed-x.published<=M["W"]["PAIR_FRESH_MS"]:
            guest=at(io.guest())
            cursor=x.media+guest-x.published
            if (edge+100<=cursor%period<=period-edge-1050 and
                (not images or (gap<=guest-images[0].end<=14100 and cursor//period%2!=images[0].phase))):
                need(io.still(owner,box) is True,"P05_ASPECT_SHUTTER_OWNER")
                start=at(io.guest())
                projected=x.media+start-x.published
                # Do not take a shutter on the first observation if the
                # coarse guest tick equals it: that is not a causal bracket.
                lo=images[-1].end if images else after
                shutter=Picture(owner,start,start+900,mode,projected//period%2)
                left=any(lo<=p.observed<start and 0<start-p.published<=endpoint
                         and p.observed-p.published<=M["W"]["PAIR_FRESH_MS"]
                         and M["W"]["_phase_from"](shutter,p) for p in sequence)
                if (start>=guest and start-x.published<=endpoint and left and
                    edge<=projected%period<=period-edge-900 and
                    (not images or gap<=start-images[0].end<=14500) and room()>1.2):
                    raw=io.capture(min(wall_cut-.15,now()+1.05))
                    end=at(io.guest())
                    need(0<end-start<=900,"P05_ASPECT_SHUTTER_DURATION")
                    need(io.still(owner,box) is True and room()>0,"P05_ASPECT_SHUTTER_OWNER")
                    result=pixels(raw,box)
                    del raw
                    if (type(result) is tuple and len(result)==2 and result[0]==mode and
                        type(result[1]) is int and result[1]==projected//period%2 and
                        (not images or result[1]!=images[0].phase)):
                        images.append(Picture(owner,start,end,mode,result[1]))
                    else:
                        rejected+=1
                        if rejected>=2:break
        if room()>.43:sleep(min(.37,room()-.04))
    raise ValueError("P05_ASPECT_SHUTTER_UNWITNESSED")
