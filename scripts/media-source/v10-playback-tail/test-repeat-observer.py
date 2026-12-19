import pathlib,runpy,unittest
from dataclasses import replace
R=pathlib.Path(__file__).resolve().parent
C=runpy.run_path(str(R/"repeat-observer.py"))
T=runpy.run_path(str(R/"test-preload-witness.py"));W=C["W"];P=T["P"];A=T["A"]
def sample(t,pos,episode=A,pid=590,stamp=None):
    src=T["s"](t,episode,pos,int(t*1000) if stamp is None else stamp,pid)
    return W["Read"](src.seen,episode,src.window,src.stats)
def body(*extras):
    return (W["Wire"]("play-1",101.,101.2),W["Wire"](W["FIRST"],101.2,102.3,True),*extras)
def repeat(control="REPEAT_SELECTED_READBACK",wire=()):
    return C["RepeatWatch"](sample(107,20000),sample(110,23000),wire or body(),590,"6bcafa30",100.,
                            lambda a,b,dt:P["publication_pair"](a,b,dt,anchored=True),control)
def at_marker(w):
    for t,pos in ((116,29000),(122,35000),(128,41000),(134,47000),(140,53000)):
        assert w.feed(sample(t,pos),body()) is None
    return w

class Test(unittest.TestCase):
    def test_marker_rewind_same_owned_clip_now_moves_forward(self):
        w=at_marker(repeat())
        self.assertIsNone(w.feed(sample(143,12100),body()))
        self.assertEqual(w.feed(sample(146,15100),body()),C["REPEAT_SEEN"])
    def test_reopen_or_escape_to_another_episode_never_repeat(self):
        for ep,pid in ((T["B"],590),(A,591)):
            w=at_marker(repeat())
            with self.assertRaisesRegex(ValueError,"CLOCK_OR_OWNER"):
                w.feed(sample(143,12100,ep,pid),body())
        w=at_marker(repeat())
        with self.assertRaisesRegex(ValueError,"EVIDENCE_NOT_SINGLE_EPISODE"):
            w.feed(sample(143,12100),body(W["Wire"]("play-1",142.,142.6)))
    def test_very_early_seek_or_zero_reset_does_not_count(self):
        w=repeat()
        with self.assertRaisesRegex(ValueError,"EVIDENCE_NOT_MARKER_REWIND"):
            w.feed(sample(113,12100),body())
        w=at_marker(repeat())
        with self.assertRaisesRegex(ValueError,"EVIDENCE_NOT_MARKER_REWIND"):
            w.feed(sample(143,0),body())
    def test_armed_readback_and_original_body_are_required(self):
        with self.assertRaisesRegex(ValueError,"CONTROL_NOT_WITNESSED"):
            repeat("CLICK_SENT")
        with self.assertRaisesRegex(ValueError,"EVIDENCE_NOT_SINGLE_EPISODE"):
            repeat(wire=body()[:1])
    def test_frozen_or_incoherent_publication_never_earns_repeat(self):
        w=at_marker(repeat());self.assertIsNone(w.feed(sample(143,12100),body()))
        self.assertIsNone(w.feed(sample(144,12100,stamp=143000),body()))
        with self.assertRaisesRegex(ValueError,"STALE_CHANGED"):
            w.feed(sample(145,14100,stamp=143000),body())
if __name__=="__main__":unittest.main(verbosity=2)
