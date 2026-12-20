"""Normal Media3 1.11.1 3s legacy publication model; no device or network."""
import math
from pathlib import Path
import runpy

ROOT=Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/'test-pulse-drive.py'))
Base,D,H,CFG,focus=(T[n] for n in ('Device','D','H','CFG','focus'))

class Periodic(Base):
    def __init__(self,phase,delay,stale=False):
        super().__init__();self.phase=phase;self.delay=delay;self.stale=stale;self.notes=[]

    def state(self,timeout):
        if timeout<self.delay:return 'P06_SNAPSHOT_SHELL_UNWITNESSED'
        self.t+=self.delay; self.roots+=1
        play='PLAYING(3)';pid=62
        stack=H['dump'](focus(H['APP'],'GAIN'))
        if self.arm is None:
            pub=7.+self.phase
            if not self.stale: pub+=3*math.floor(max(0.,self.t-pub)/3.)
            at=4500+round(1000*(pub-10.))
        elif self.freed is None:
            play='PAUSED(2)';pub=self.arm+.05;at=4500+round(1000*(self.arm-10.))
            stack=H['dump'](focus(H['APP'],'GAIN','LOSS_TRANSIENT'),focus(H['HELPER'],'GAIN_TRANSIENT'))
        else:
            pub=self.freed+3*math.floor(max(0.,self.t-self.freed)/3.)
            at=4500+round(1000*(self.arm-10.+pub-self.freed))
        return 'abc123',pid,stack,H['raw'](play,at,round(1000*pub),pid=pid)

    def go(self):
        return D['run'](CFG,deadline=99.,clock=self.clock,wait=self.wait,snapshot=self.state,
            pulse=self.pulse,exit_normally=self.exit,audio=self.closed,emit=self.scores.append,diagnose=self.notes.append)

positive=0
for phase in (0.,.4,1.45,2.95):
    for delay in (.09,.36,.70):
        p=Periodic(phase,delay)
        assert p.go(),(phase,delay,p.notes)
        assert p.scores==[D['PHASE']] and (p.started,p.cleanup,p.exits)==(1,1,1),(phase,delay)
        positive+=1
p=Periodic(1.3,.4,stale=True)
try:p.go()
except ValueError as e:assert str(e)=='P06_FIRST_STOCK_PLAYING_UNWITNESSED'
else:raise AssertionError('stale MediaSession credited')
assert p.started==0 and not p.scores and 'P06_BASELINE_PUBLICATION_STALE' in p.notes
print(f'P06_PINNED_MEDIA3_3S_LEGACY_CADENCE {positive}/{positive}; stale publication requested no focus and emitted no score; host model, not Android')
