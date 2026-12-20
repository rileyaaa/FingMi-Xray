from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import runpy
import unittest
p=Path(__file__).resolve().parent
D=runpy.run_path(str(p/'pulse_drive.py'))
H=runpy.run_path(str(p/'test-focus-evidence.py'))
F=D['F']; Stock=D['Stock']; A=H['A']; P=H['H']
CFG=Stock('arm64-v8a',30,'b'*64,'c'*64,True,True,True,A,P)

def focus(pkg,gain,loss='none'):
    return H['line'](pkg,A if pkg==H['APP'] else P,gain,loss=loss,client='Own@abc' if pkg==H['APP'] else 'Pulse@def')

class Device:
    def __init__(self,variant='normal'):
        self.t=10.;self.variant=variant;self.started=0;self.roots=0;self.exits=0;self.cleanup=0;self.scores=[];self.arm=None;self.freed=None
    def clock(self):return self.t
    def wait(self,fn,code,limit):
        cut=self.t+limit
        while self.t<cut:
            answer=fn()
            if answer is not None:return answer
            self.t+=.13
        raise ValueError(code)
    def state(self,timeout):
        if self.variant=='unowned_before' and self.arm is None:return None
        self.t+=.09;self.roots+=1
        tag='SyntheticOwner'; pid=62
        stamp=round(self.t*1000); pos=2500+round(1000*(self.t-10.))
        state='PLAYING(3)';stack=H['dump'](focus(H['APP'],'GAIN'))
        if self.arm is not None and self.freed is None:
            if self.variant!='transient_not_in_stack':
                stack=H['dump'](focus(H['APP'],'GAIN','LOSS_TRANSIENT'),focus(H['HELPER'],'GAIN_TRANSIENT'))
            if self.variant!='no_pause':state='PAUSED(2)'
            if self.variant=='new_owner': tag='ChangedOwner'
            stamp=round(1000*(self.arm+.065))
            pos=2500+round(1000*(self.arm-10.))
        if self.freed is not None:
            if self.variant=='no_resume':state='PAUSED(2)'
            pos=2500+round(1000*(self.arm-10.+self.t-self.freed))
            if self.variant=='seek_on_regain':pos+=7100
        return ('abc123',pid,stack,H['raw'](state,pos,stamp,pid=pid,tag=tag))
    @contextmanager
    def pulse(self,timeout):
        self.started+=1;self.arm=self.t
        class Ticket:
            def done(inner,timeout):
                self.freed=self.arm+8.5
                assert self.freed-self.t<=timeout and self.freed>self.t
                self.t=self.freed
                return self.variant!='no_abandon_ack'
        try:yield Ticket()
        finally:self.cleanup+=1
    def exit(self,expect,timeout):
        assert expect==('abc123',62)
        self.exits+=1;self.t+=1
        return self.variant!='no_normal_release'
    def closed(self,timeout):
        return H['dump'](focus(H['APP'],'GAIN')) if self.variant=='lingering_focus' else H['dump']()
    def run(self,scope=CFG,deadline=90.):
        return D['run'](scope,deadline=deadline,clock=self.clock,wait=self.wait,snapshot=self.state,
                        pulse=self.pulse,exit_normally=self.exit,audio=self.closed,emit=self.scores.append)

class Cases(unittest.TestCase):
    def test_normal_stock_playback_focus_pause_and_normal_back(self):
        d=Device()
        self.assertTrue(d.run());self.assertEqual((d.started,d.cleanup,d.exits,d.scores),(1,1,1,[D['PHASE']]))
    def test_scope_and_true_media_and_early_wall_clock_gate_lead_to_no_action(self):
        for change in ({'sdk':28},{'owned_loopback':False},{'exact_media_fetched':False},
                       {'stock_sha256':'z'*64},{'helper_sha256':'b'*64},{'disposable':False}):
            with self.subTest(change=change):
                d=Device()
                with self.assertRaisesRegex(ValueError,'^P06_SCOPE_REFUSED$'):d.run(replace(CFG,**change))
                self.assertEqual((d.started,d.exits,d.roots),(0,0,0))
        d=Device();self.assertFalse(d.run(deadline=50.));self.assertEqual((d.started,d.exits,d.roots),(0,0,0))
    def test_no_stock_certainty_or_pulse_no_extra_key_no_partial_pass(self):
        d=Device('unowned_before')
        with self.assertRaisesRegex(ValueError,'^P06_FIRST_STOCK_PLAYING_UNWITNESSED$'):d.run()
        self.assertEqual((d.started,d.exits,d.cleanup,d.scores),(0,0,0,[]))
        for variant,why in (('transient_not_in_stack','PUBLIC_TRANSIENT_PAUSE_UNWITNESSED'),
                            ('new_owner','PUBLIC_TRANSIENT_PAUSE_UNWITNESSED'),
                            ('no_pause','PUBLIC_TRANSIENT_PAUSE_UNWITNESSED'),
                            ('no_abandon_ack','HELPER_ABANDON_UNWITNESSED'),
                            ('no_resume','SAME_TITLE_REGAIN_UNWITNESSED'),
                            ('seek_on_regain','REGAIN_POSITION_UNPROVEN')):
            with self.subTest(variant=variant):
                d=Device(variant)
                with self.assertRaisesRegex(ValueError,'^P06_'+why+'$'):d.run()
                self.assertEqual((d.started,d.cleanup,d.exits,d.scores),(1,1,0,[]))
    def test_normal_focus_still_not_a_pass_without_final_cleanup(self):
        for variant in ('no_normal_release','lingering_focus'):
            with self.subTest(variant=variant):
                d=Device(variant)
                with self.assertRaisesRegex(ValueError,'^P06_FOCUS_OR_SESSION_RELEASE_UNPROVEN$'):d.run()
                self.assertEqual((d.started,d.cleanup,d.exits,d.scores),(1,1,1,[]))

if __name__=='__main__':unittest.main(verbosity=2)
