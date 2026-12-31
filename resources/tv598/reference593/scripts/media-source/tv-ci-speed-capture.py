"""Read-only temporal evidence from a fixed synthetic TV fixture, not MediaSession."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

PIN=(182910,"53cb420b722426303bf5b0a625c94509b9bd253b4ce2e3ef0d402d7815556c1b")
TARGET="org.fingmi593.wholeproof/.WholeProof"
PREFIX="INSTRUMENTATION_STATUS: probe=SPEED_CLOCK_PRIVATE;"
FINISH=("INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1")


def fixture(folder):
    path=Path(folder)/"tv593-ordinary-speed-clock.mp4"
    if not path.is_file() or path.is_symlink():raise ValueError("SPEED_DECODE_FIXTURE_ID")
    with path.open("rb") as handle:
        body=handle.read(PIN[0]+1)
    if body[4:8]!=b"ftyp" or (len(body),sha256(body).hexdigest())!=PIN:
        raise ValueError("SPEED_DECODE_FIXTURE_ID")
    return body


def receive(reply):
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or not isinstance(raw,str) or not 0<len(raw)<=768:
        return ()
    lines=raw.splitlines()
    if len(lines)!=4 or tuple(lines[1:])!=FINISH or not lines[0].startswith(PREFIX):
        return ()
    samples=lines[0][len(PREFIX):].split("/")
    if not 5<=len(samples)<=7:return ()
    marks=[]
    for sample in samples:
        if not re.fullmatch(r"[1-9][0-9]{0,11},[1-9][0-9]{0,11},(?:0|[1-9][0-9]{0,2})",sample):
            return ()
        a,b,tick=map(int,sample.split(","))
        if not 0<=b-a<=120 or not 0<=tick<240 or (marks and marks[-1].end>=a):return ()
        marks.append(Frame(a,b,tick*250))
    return tuple(marks)


def capture(shell):
    reply=shell("am","instrument","-w","-r","-e","mode","SPEED_CLOCK",TARGET,timeout=9,check=False)
    return receive(reply)




@dataclass(frozen=True)
class Frame:
    begin: int       # Android elapsedRealtime, before capture
    end: int         # same clock, after capture
    authored: int    # authored clip timestamp rounded down to 250 ms


def observed(frames, *, after, before):
    if (not isinstance(frames, tuple) or not 5<=len(frames)<=12 or
            type(after) is not int or type(before) is not int or not 0<after<before):
        return "SPEED_DECODE_UNWITNESSED"
    for n,f in enumerate(frames):
        if (not isinstance(f,Frame) or any(type(v) is not int for v in (f.begin,f.end,f.authored))
                or not after<f.begin<=f.end<before or f.end-f.begin>120
                or not 0<=f.authored<62_000 or f.authored%250):
            return "SPEED_DECODE_UNWITNESSED"
        if n and not 240<=f.begin-frames[n-1].end<=f.end-frames[n-1].begin<=1300:
            return "SPEED_DECODE_UNWITNESSED"
    first,last=frames[0],frames[-1]
    if not 1750<=last.begin-first.end<=last.end-first.begin<=5100:
        return "SPEED_DECODE_UNWITNESSED"
    if any(b.authored<a.authored for a,b in zip(frames,frames[1:])):
        return "SPEED_DECODE_NONMONOTONIC"
    if last.authored-first.authored<250:
        return "SPEED_DECODE_HELD"
    # Enforce the slope locally and over long intervals. Quantized
    # frames and the measured capture bracket explicitly bound uncertainty.
    def plausible(rate):
        for i,a in enumerate(frames):
            for b in frames[i+1:]:
                delta=b.authored-a.authored
                lo,hi=rate*(b.begin-a.end),rate*(b.end-a.begin)
                tolerance=250+50*rate # 1 encoded tick and 1 conservative display lag
                if not lo-tolerance<=delta<=hi+tolerance:return False
        return True
    result=[rate for rate in (1,2) if plausible(rate)]
    if len(result)!=1:return "SPEED_DECODE_CLOCK_INCONSISTENT"
    return f"SPEED_DECODE_{result[0]}X"
