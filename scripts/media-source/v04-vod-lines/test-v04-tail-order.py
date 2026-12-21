"""Remaining V04 only: exact control/receipt code, bounded synthetic guest doubles."""
from dataclasses import replace
from pathlib import Path
import contextlib
import hashlib
import io
import runpy
import tempfile

here=Path(__file__).resolve().parent
with contextlib.redirect_stdout(io.StringIO()):base=runpy.run_path(str(here/'test-stock-line-order.py'))
s=base['s'];Fake=base['Fake'];paths=base['paths']

class TailGuest(Fake):
    def __init__(self, bad):
        super().__init__(bad);self.photos_of=[];self.session_samples=0
    def wait(self,f,td,msg):
        end=self.now()+td
        for _ in range(100):
            if self.now()>=end:break
            if f():return True
            self.pause(.18)
        raise s['Stop'](msg)
    def photo(self):
        assert self.real>0,'prior primary image must not be captured again'
        self.photos_of.append(self.real)
        return super().photo()
    def covered(self,name):
        if self.bad=='incomplete-primary' and name=='A':return False
        return super().covered(name)
    def clock(self):
        obs=super().clock()
        if self.wide and self.real==0:
            self.session_samples+=1
            if self.bad=='changed-clock' and self.session_samples>=4:obs=replace(obs,session='different-fixture')
            if self.bad=='misleading-clock' and self.session_samples>=2:obs=replace(obs,media=4950)
        return obs
    def focus_current_flag(self,owner,expected):
        if self.bad=='unwitnessed-flag':return False
        return super().focus_current_flag(owner,expected)

facts=s['TAIL_STEPS']
assert len(facts)==3 and facts==s['STEPS'][1:]
for label,marked,keys,setup,final in (
    ('normal',2,2,True,True),('nonisolated',0,0,False,False),('signature',0,0,False,False),
    ('wrong-engine',0,0,False,False),('frozen',0,0,False,False),('wrong-title',0,0,False,False),
    ('changed-clock',0,0,False,False),('misleading-clock',0,0,False,False),('incomplete-primary',0,0,False,False),
    ('unwitnessed-flag',0,0,True,False),('wrong-focus',0,0,True,False),('wrong-line',0,1,True,False),
    ('incomplete',0,1,True,False),('missing-alternate-selection',0,1,True,False),('no-fault',1,2,True,False),
    ('no-release',2,2,True,False),
):
    g=TailGuest(label);rows=[];notes=[];last=None
    try:last=s['trial'](g,g,paths,rows.append,deadline=900.,tail=True,note=notes.append)
    except s['Stop']:
        if final:raise
    assert notes==(['V04_TAIL_PRIMARY_SETUP_UNSCORED'] if setup else []),(label,notes)
    assert rows==list(facts[:marked]) and len(g.keys)==keys,(label,rows,g.keys)
    assert (last==facts[-1])==final and s['STEPS'][0] not in rows and 0 not in g.photos_of
    if final:assert set(g.photos_of)=={1,2}
print('V04_TAIL_ONLY_ORDER_AND_CLOCK 16/16; no primary photos, baseline must advance, alternate/reserve and cleanup remain required')

ci=runpy.run_path(str(here.parent/'tv-ci-receipt.py'))
assert ci['V04_VOD_LINES_TAIL_VERSION']==70 and ci['V04_VOD_LINES_VERSION']==69
assert ci['V04_VOD_LINES_TAIL_STEPS']=={s['TAIL_CASE']:facts}
a='arm64-v8a'; sha=hashlib.sha256(b'owned synthetic apk fixture').hexdigest()
who={'run':'23451','attempt':'1','job':'android-test','source':'aa'*20}

def refused(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('crossed state or scope accepted')

with tempfile.TemporaryDirectory(prefix='v04-tail-receipt-') as t:
    p=Path(t)
    for tag in ('fresh','partial','old-fact','old-case','last-first','false-job','overlap','wrong-mode'):
        r=ci['Receipt'](p/tag,who)
        if tag in ('overlap','wrong-mode'):
            bad=dict(regression=tag=='overlap',v04_vod_lines_tail=True,v04_vod_lines=tag=='overlap')
            refused(lambda:r.start(**bad));assert not r.folder.exists();continue
        r.start(regression=True,v04_vod_lines_tail=True)
        assert r.load()['v']==70 and set(r.load()['tests'])=={a}
        for phase in ('RUNNER_READY','AVD_READY','ANDROID_READY'):r.advance(phase)
        r.install(a,'STARTED');r.install(a,'VERIFIED',apk_sha256=sha)
        if tag=='old-case':
            refused(lambda:r.case(a,s['CASE'],'STARTED'));continue
        r.case(a,s['TAIL_CASE'],'STARTED')
        if tag=='old-fact':refused(lambda:r.local_phase(a,s['TAIL_CASE'],s['STEPS'][0]));continue
        if tag=='last-first':refused(lambda:r.local_phase(a,s['TAIL_CASE'],facts[-1]));continue
        for fact in (facts if tag!='partial' else facts[:1]):r.local_phase(a,s['TAIL_CASE'],fact)
        if tag!='partial':r.case(a,s['TAIL_CASE'],'VERIFIED')
        r.finish()
        doc=r.export(p/('export-'+tag),'failure' if tag=='false-job' else 'success')
        assert doc['final']==('VERIFIED_TV_ARM64_VOD_LINE_TAIL' if tag=='fresh' else 'INCOMPLETE')
        fn=p/('export-'+tag)/'receipt.json'
        assert fn.is_file() and fn.stat().st_size<=8192
        assert s['STEPS'][0] not in fn.read_text()
print('V04_TAIL_V70_RECEIPT 8/8; no old proof transplant or invalid success')
