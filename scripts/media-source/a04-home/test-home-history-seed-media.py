"""True synthesized H.264 bodies and stub MediaSession snapshots (not device playback)."""
from pathlib import Path
import runpy
import time
import unittest
here=Path(__file__).resolve().parent
read=lambda p:runpy.run_path(str(here/p))
m=read("home-history-seed-media.py")
p=runpy.run_path(str(here.parent/"tv-ci-media-proof.py"))
Actual=read("test-home-history-fixture.py")["Actual"]
FILMS=m["FILMS"];CLIPS=m["CLIPS"];PKG=m["PKG"]
OWNER=("1234","a1b2c3",PKG,".ui.activity.VideoActivity")

def need(ok,code):
    if not ok:raise ValueError(code)
def state(title=FILMS[0], pos=4200, updated=12500, pid=1234, status="PLAYING", number=3,
          ep="Atlas Episode One", tag="AtlasPlayer"):
    return (f"    {tag} {PKG}/{tag} (userId=0)\n"
            f"      ownerPid={pid}, ownerUid=10278, userId=0\n"
            f"      package={PKG}\n      active=true\n"
            f"      state=PlaybackState {{state={status}({number}), position={pos}, speed=1.0, updated={updated}}}\n"
            f"      metadata: size=2, description={title}, {ep}, null\n")

class Model:
    def __init__(self,raw,owner=OWNER):
        self.t=time.monotonic();self.seq=iter(raw);self.raw="";self.owner=owner;self.n=0; self.drift=False
    def at(self):return self.t
    def focus(self):return self.owner
    def snapshot(self):
        self.n+=1
        self.raw=next(self.seq,self.raw)
        if self.drift:self.owner=(*OWNER[:1],"f3",*OWNER[2:])
        return self.raw
    def wait(self,cb,code,seconds):
        end=self.t+seconds
        while self.t<end:
            result=cb()
            if result is not None:return result
            self.t+=1.
        raise ValueError(code)

class Media(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Actual.setUpClass.__func__(cls)
    mini=Actual.mini
    get=Actual.get
    full=Actual.full
    def seed(self,s,j=0,*,body=True,detail=True):
        start=time.monotonic()
        if detail:self.assertEqual(self.get(s,"/atlas-api.json?ac=detail&ids=atlas-"+("north","south")[j])[0],200)
        gate=time.monotonic()
        if body:
            self.assertEqual(self.get(s,CLIPS[j]),(200,self.clips[j]))
            self.assertTrue(self.full(s,CLIPS[j],gate))
        return start,gate
    def probe(self,s,d,ts,title=FILMS[0]):
        return m["advance"](p,s.journal,OWNER,title,*ts,d.focus,d.snapshot,d.wait,need,deadline=d.at()+25,clock=d.at)
    def test_both_actual_payloads_require_matching_title_and_publication(self):
        for j,n in enumerate(FILMS):
            with self.subTest(j=j), self.mini() as s:
                ts=self.seed(s,j); d=Model([state(n),state(n,pos=5200,updated=13500)])
                ok=self.probe(s,d,ts,n)
                self.assertEqual((5200,2),(ok.position,d.n))
    def test_epoch_other_body_no_detail_or_head_never_reads_playback(self):
        for mode in ("wrong-film","old-body","old-detail","no-detail","head"):
            with self.subTest(mode=mode), self.mini() as s:
                if mode=="old-body":self.seed(s,0,detail=False)
                if mode=="old-detail":self.seed(s,0,body=False)
                if mode=="wrong-film":self.seed(s,1)
                ts=self.seed(s,0,body=mode in ("no-detail","old-detail"),detail=mode!="no-detail")
                if mode=="head":self.assertEqual(self.get(s,CLIPS[0],method="HEAD"),(200,b""))
                d=Model([state(),state(pos=5200,updated=13500)])
                with self.assertRaisesRegex(ValueError,"^A04_SEED_MEDIA_NOT_WITNESSED$"):self.probe(s,d,ts)
                self.assertEqual(0,d.n)
    def test_other_title_episode_paused_wrong_pid_frozen_and_discontinuous_never_pass(self):
        for mode,h in (
            ("title",state(FILMS[1],pos=5200,updated=13500)),
            ("episode",state(pos=5200,updated=13500,ep="Atlas Episode Two")),
            ("paused",state(pos=5200,updated=13500,status="PAUSED",number=2)),
            ("wrong-owner",state(pos=5200,updated=13500,pid=4342)),
            ("freeze",state(pos=4200,updated=13500)),
            ("repeated",state(pos=5200,updated=12500)),
            ("jump",state(pos=30000,updated=13500)),
        ):
            with self.subTest(mode=mode), self.mini() as s:
                ts=self.seed(s)
                d=Model([state(),h])
                with self.assertRaisesRegex(ValueError,"^A04_SEED_MEDIA_NOT_WITNESSED$"):self.probe(s,d,ts)
                self.assertGreaterEqual(d.n,2)
    def test_window_drift_and_session_replacement_refuse_instead_of_polling(self):
        with self.mini() as s:
            ts=self.seed(s)
            d=Model([state(),state(pos=5200,updated=13500,tag="Another")])
            with self.assertRaisesRegex(ValueError,"^A04_SEED_MEDIA_SESSION_CHANGED$"):self.probe(s,d,ts)
            self.assertEqual(2,d.n)
        with self.mini() as s:
            ts=self.seed(s);d=Model([state()]);d.drift=True
            with self.assertRaisesRegex(ValueError,"^A04_SEED_MEDIA_OWNER_OR_TIME$"):self.probe(s,d,ts)
            self.assertEqual(1,d.n)

if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Media)
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
