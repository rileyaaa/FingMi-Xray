from pathlib import Path
import runpy
import unittest
D=Path(__file__).resolve().parent
FX=runpy.run_path(str(D.parent/'test-tv-ci-background.py'))
BG=FX['BG']
STOP=FX['Stop']
FRAMES=BG['OFF_RETURN_FRAMES']
OP=(("pidof",BG["PKG"]),("dumpsys","activity","activities"),("dumpsys","window"),
    ("dumpsys","media_session"),("dumpsys","activity","services",BG["SERVICE"]),
    ("pidof",BG["PKG"]),("dumpsys","activity","activities"),("dumpsys","window"))

class Journey(FX['Fake']):
    def __init__(self,kind='micro'):
        super().__init__('slow_quick' if kind=='late-launch' else 'normal')
        self.condition=kind; self.quick_reads=0;self.bundle_reads=0;self.quick_frames=0
    def value(self,args):
        if args==OP[3] and self.backgrounds==2 and self.scene=='video':
            n=self.quick_reads
            self.quick_reads+=1
            born=round(self.segment*1000)+50
            caps={
                'micro':[(3,0,0),(3,80,110),(3,880,900)],
                'rewind':[(3,0,0),(3,-5,110),(3,1500,1550)],
                'pause':[(3,0,0),(2,0,110),(3,900,950)],
                'jump':[(3,0,0),(3,5500,110),(3,6000,900)],
                'frozen':[(3,0,0),(3,0,0),(3,0,0)],
                'gap':[(3,0,0),(3,700,6100),(3,6200,6400)],
                'foreign':[(3,0,0),(3,80,110),(3,880,900)],
                'drop':[(3,0,0),(3,80,110),(3,880,900)],
            }[self.condition]
            state,offset,stamp=caps[min(n,len(caps)-1)]
            return FX['media'](state,self.pos+offset,born+stamp,tag="Foreign" if n==1 and self.condition=="foreign" else self.tag)
        return super().shell(*args)
    def shell(self,*args,**kw):
        if args==("sh","-c",BG['OFF_RETURN_SCRIPT']):
            self.bundle_reads+=1
            quick=self.backgrounds==2
            if quick:self.quick_frames+=1
            chunks=[]
            for i,(label,_) in enumerate(FRAMES):
                s=self.value(OP[i])
                if quick and self.condition=='drop' and i==5:continue
                chunks.append(BG['OFF_RETURN_PREFIX']+label+'\n'+s.strip('\n'))
            return '\n'+'\n'.join(chunks)+'\n'+BG['OFF_RETURN_END']
        return self.value(args)
    def run_normal(self,bundled=True):
        t=BG['Lifecycle'](self.tv,FX['PROOF'],self.owner,clock=self.clock,bundled_off_return=bundled)
        p=t.enroll();t.disabled(p,self.report.append);t.stop(self.controls,self.report.append)
    def actions(self):
        return ([x for x in self.ops if x=='HOME'],[x for x in self.ops if x=='LAUNCHER_ENTRY'],[x for x in self.ops if x=='BACK'])

class Test(unittest.TestCase):
    def test_actual_rapid_second_return(self):
        j=Journey()
        j.run_normal()
        self.assertEqual((j.quick_reads,j.quick_frames),(4,3))
        self.assertEqual(j.report.count('OFF_QUICK_RETURN_ORIGINAL'),1)
        self.assertTrue(j.report[-1]=='NORMAL_BACK_SESSION_SERVICE_RELEASED')
        self.assertEqual(j.report.count('OFF_RESUMED_ORIGINAL_TIME'),1)
        self.assertEqual(tuple(map(len,j.actions())),(2,2,1))
    def test_quick_launch_limit_unchanged(self):
        j=Journey('late-launch')
        with self.assertRaisesRegex(STOP,'BG_QUICK_WINDOW_EXCEEDED'):j.run_normal()
        self.assertEqual(tuple(map(len,j.actions())),(2,1,0))
        self.assertTrue('OFF_QUICK_RETURN_ORIGINAL' not in j.report)
    def test_new_path_preserves_negative_guards(self):
        for kind,reason in {'rewind':'POSITION_REWOUND','pause':'PLAY_STATE_CHANGED','jump':'POSITION_JUMPED',
                            'frozen':'BUDGET_EXPIRED|NOT_ADVANCING','gap':'PUBLICATION_GAP',
                            'foreign':'RECORD_CHANGED','drop':'BUNDLE_UNWITNESSED'}.items():
            with self.subTest(kind=kind):
                j=Journey(kind)
                with self.assertRaisesRegex(STOP,reason):j.run_normal()
                self.assertNotIn('OFF_QUICK_RETURN_ORIGINAL',j.report)
                self.assertEqual(tuple(map(len,j.actions())),(2,2,0))
    def test_nonopted_does_not_start_bundle(self):
        j=Journey()
        with self.assertRaisesRegex(STOP,'BG_PROGRESS_UNCONFIRMED'):j.run_normal(bundled=False)
        self.assertEqual(j.bundle_reads,0)
        self.assertNotIn('OFF_QUICK_RETURN_ORIGINAL',j.report)
if __name__=='__main__':unittest.main(verbosity=2)
