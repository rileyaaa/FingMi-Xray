"""Finite, private numeric proof from the synthetic, owned player region only."""
import re


WIRE=re.compile(r"P10_CLOCK_PRIVATE;(?:[0-9]{1,12},[0-9]{1,12},[0-9]{1,3})(?:/[0-9]{1,12},[0-9]{1,12},[0-9]{1,3}){4,6}\Z")


def private_ticks(value):
    if type(value) is not str or len(value)>360 or not WIRE.fullmatch(value):return None
    result=tuple(tuple(map(int,point.split(","))) for point in value.split(";",1)[1].split("/"))
    prior=None
    for lo,hi,frame in result:
        if not 0<=hi-lo<=120 or not 0<=frame<340:return None
        if prior is not None and not 110<=lo-prior[0]<=800:return None
        prior=(lo,hi,frame)
    return result


def packet(result):
    raw=getattr(result,"stdout",None)
    if getattr(result,"returncode",None)!=0 or type(raw) is not str or not 0<len(raw)<=512:
        return None
    lines=raw.splitlines()
    prefix="INSTRUMENTATION_STATUS: probe="
    if len(lines)!=4 or not lines[0].startswith(prefix) or lines[1:]!=[
            "INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED",
            "INSTRUMENTATION_CODE: -1"]:
        return None
    return private_ticks(lines[0][len(prefix):])


def edge(samples,*,first_updated,first_pos,back_tick,calibrated_before,calibrated_after):
    # The first publication is an actual PLAYING sample already witnessed in
    # the original return band, with exact owned MediaSession and window.
    # Do not infer camera progression by extrapolating this publication.
    exact=(first_updated,first_pos,back_tick,calibrated_before,calibrated_after)
    if not all(type(x) is int for x in exact) or not 0<=back_tick<=first_updated+20<=calibrated_before+20 or not 0<=first_pos<85000:
        return False
    if type(samples) is not tuple or not 5<=len(samples)<=7:return False
    if any(type(row) is not tuple or len(row)!=3 or any(type(x) is not int for x in row) for row in samples):return False
    begin,finish=samples[0],samples[-1]
    if not (back_tick-20<=first_updated<=begin[0]+20 and calibrated_before-20<=begin[0]
            and finish[1]<=calibrated_after+20 and 900<=finish[0]-begin[0]<=3300
            and calibrated_after-first_updated<=7300):
        return False
    seen=set();prev=None
    for lo,hi,tick in samples:
        if not 0<=hi-lo<=120 or not 0<=tick<340:return False
        if prev is not None and not (110<=lo-prev[0]<=800 and 0<=(tick-prev[2])*250<=lo-prev[0]+450):
            return False
        # The display-origin clock must agree with the owned return sample.
        want=first_pos+((lo+hi)//2-first_updated)
        if abs(tick*250-want)>950:return False
        prev=(lo,hi,tick)
        seen.add(tick)
    actual=250*(finish[2]-begin[2])
    return len(seen)>=4 and actual>=750 and abs(actual-(finish[0]-begin[0]))<=380
