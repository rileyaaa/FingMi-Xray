import pathlib,runpy,unittest
from types import SimpleNamespace as N
HERE=pathlib.Path(__file__).resolve().parent
O=runpy.run_path(str(HERE/"auto-evidence.py"))
P=runpy.run_path(str(HERE.parent/"tv-ci-media-proof.py"))
V=runpy.run_path(str(HERE.parent/"tv-ci-vod.py"))
E=O["EPISODES"]

def row(t,position,ep=0,*,owner=42,record="Atlas",stamp=None,speed=1.,window="abc"):
    raw=(f"    {record} com.fongmi.android.tv/{record} (userId=0)\n"
         f"      ownerPid={owner}, ownerUid=10020, userId=0\n"
         "      package=com.fongmi.android.tv\n      active=true\n"
         f"      metadata: size=2, description=Atlas Series 593, {V['EPISODES'][ep]}\n"
         f"      state=PlaybackState {{state=3, position={position}, speed={speed}, updated={stamp or int(t*1000)}}}\n")
    return O["Moment"](float(t),window,V["EPISODES"][ep],V["observed_episode"](raw,V["EPISODES"][ep],P))

class Check(unittest.TestCase):
 def fixture(self,missing=(),fence=100.):
    marks=[]
    def evidence(bucket,kind,cut):
       return cut==fence and (bucket,kind) not in missing
    return O["Observe"](fence,42,"abc",N(after=evidence),P,marks.append),marks
 def drive(self,x,until=144):
    for t in range(102,until+1,2):
       if t<=144:x.feed(row(t,12000+(t-100)*1000))
 def test_auto_marker_and_early_tail_both_need_playing_and_new_body(self):
    x,m=self.fixture();self.drive(x)
    self.assertFalse(x.feed(row(144.5,400,1)))
    self.assertTrue(x.feed(row(147.5,3400,1)))
    self.assertEqual(tuple(m),O["STEPS"])
 def test_zero_start_or_late_sample_do_not_count_as_opening(self):
    for t,pos in ((102,1500),(113,13000),(110,12100)):
       with self.subTest(t=t,pos=pos):
          x,m=self.fixture()
          with self.assertRaisesRegex(O["Refused"],"OPENING_NOT_PROVEN"):x.feed(row(t,pos))
          self.assertEqual(m,[])
 def test_early_wrong_owner_and_natural_end_are_not_marker(self):
    for setup,sample,cause in ((126,row(126.4,200,1),"TAIL_NOT_PROVEN"),(144,row(166,200,1),"TAIL_NOT_PROVEN"),
           (144,row(144.5,300,1,owner=66),"OWNER_OR_CLOCK"),(144,row(144.5,300,1,record="Old"),"MEDIA_SESSION_CHANGED"),
           (144,row(144.5,300,1,window="b"),"OWNER_OR_CLOCK"),(144,row(144.5,300,2),"UNEXPECTED_EPISODE")):
       x,m=self.fixture();self.drive(x,setup)
       with self.assertRaisesRegex(O["Refused"],cause):x.feed(sample)
       self.assertEqual(m,[O["STEPS"][0]])
 def test_wrong_next_body_frozen_or_changed_publication_not_counted(self):
    for missing,advanced in ((("full","/atlas-ep02.mp4"),True),(("finished","play-2"),True),(None,False)):
       x,m=self.fixture((missing,) if missing else ());self.drive(x)
       self.assertFalse(x.feed(row(144.5,400,1)))
       self.assertFalse(x.feed(row(147.5,3400 if advanced else 400,1,stamp=None if advanced else 144500)))
       self.assertEqual(m,[O["STEPS"][0]])
 def test_forged_jump_to_tail_refused_even_with_valid_title(self):
    x,m=self.fixture();self.drive(x,108)
    with self.assertRaisesRegex(O["Refused"],"NOT_CONTINUOUS"):x.feed(row(109,55500))
    self.assertEqual(m,[O["STEPS"][0]])
if __name__=="__main__":unittest.main(verbosity=2)
