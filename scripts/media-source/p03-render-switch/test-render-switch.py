import ast
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest

ROOT=Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/"p03-render-switch/actor.py"))
F=A["F"]
P=runpy.run_path(str(ROOT/"p03-render-switch/hosted.py"))
C=runpy.run_path(str(ROOT/"tv-ci-vod-codec.py"))
R=runpy.run_path(str(ROOT/"tv-ci-receipt.py"))
L=runpy.run_path(str(ROOT/"tv-ci-lane.py"))
E,LATE="GRID_PHASE_EARLY","GRID_PHASE_LATE"
CUTOFF="P03_RENDER_TWO_PHASES_UNWITNESSED"
W=A["WIRE"]
Shot=W["Exposure"]

def point(position=5000,ts=8000,*,owner=(974,10107,0),tag="one",title="TITLE_MATCH",status="PLAYING",speed=1.):
    return NS(position=position,updated=ts,owner=owner,record_tag=tag,title=title,
              status=status,speed=speed,active=True)

class Panel:
    def __init__(self,initial,trials):
        self.samples=iter((initial,*(sample for samples,_,_ in trials for sample in samples)))
        self.flashes=iter(z for x,y,z in trials if len(y)==2)
        self.times=iter(t for x,y,z in trials for t in y)
        self.shots=[]
    def next_point(self):return next(self.samples,None)
    def next_tick(self):
        self.tick=next(self.times,None)
        return self.tick
    def show(self,mode,*,timeout):
        if timeout>4:raise AssertionError("visual operation ran past its slot")
        self.shots.append(mode)
        result=next(self.flashes)
        return Shot(mode,self.tick,self.tick+15) if result is True else result
    def wait(self,callback,label,seconds):
        if label!=CUTOFF or seconds!=47:raise AssertionError("changed wait fence")
        for _ in range(8):
            if (x:=callback()) is not None:return x
        raise ValueError(label)
    def verify(self):
        anchor=self.next_point()
        return A["screen_pair"](self.next_point,self.show,self.next_tick,self.wait,C,anchor,974,10107)

def nominal():
    return [((point(5000,8000),point(5600,8600)),(8550,8630),True),
            ((point(24000,27000),point(24400,27400)),(27350,27500),True)]

class Visual(unittest.TestCase):
    def test_full_pair(self):
        p=Panel(point(4810,7810),nominal())
        self.assertEqual(p.verify().position,24400)
        self.assertEqual(p.shots,[E,LATE])
    def test_bad_gate_releases_no_proof(self):
        mutations=(
            ("repeated-frame", ((point(10000,13000),),(13100,),True)),
            ("old-state-update", ((point(24000,27000),),(32000,),True)),
            ("cross-phase", ((point(31900,34900),point(33900,36900)),(35100,37300),Shot(LATE,36850,36920))),
            ("frozen", ((point(24000,27000),point(24000,27800)),(27100,27800),True)),
            ("no-frame", ((point(24000,27000),point(24400,27400)),(27350,27500),False)),
            ("metadata-only", ((point(24000,27500),point(24400,27500)),(27510,27560),True)),
            ("anchor-before", ((point(1000,27000),),(27100,),True)),
            ("modal-screen-delayed", ((point(24000,27000),point(24400,27400)),(27350,30800),True)),
        )
        for label,change in mutations:
            with self.subTest(label=label):
                p=Panel(point(4810,7810),[nominal()[0],change])
                with self.assertRaisesRegex(ValueError,CUTOFF):p.verify()
    def test_owner_stays_exact(self):
        for change in (dict(owner=(975,10107,0)),dict(owner=(974,10108,0)),
                       dict(owner=(974,10107,1)),dict(tag="two"),dict(title="TITLE_OTHER"),
                       dict(status="PAUSED"),dict(speed=1.25)):
            with self.subTest(change=change):
                trials=nominal()
                latest=trials[1]
                trials[1]=((latest[0][0],point(24400,27400,**change)),latest[1],True)
                with self.assertRaisesRegex(ValueError,"P03_RENDER_OWNER_CHANGED"):Panel(point(),trials).verify()
    def test_phase_boundaries(self):
        for shift in range(0,216000,36000):
            with self.subTest(shift=shift):
                self.assertEqual(A["phase_range"](shift+5600,shift+7000),E)
                self.assertEqual(A["phase_range"](shift+22800,shift+25000),LATE)
                self.assertIsNone(A["phase_range"](shift+14400,shift+18300))
                self.assertIsNone(A["phase_range"](shift+34800,shift+36050))
        self.assertIsNone(A["phase_range"](0,1000))
        self.assertIsNone(A["phase_range"](216000,217000))
    def test_real_looped_movie_frame_phase(self):
        mask=("1010011011010011","1100100100101011")
        b=F["generate"]()
        with TemporaryDirectory(prefix="p03-finite-proof-") as d:
            p=Path(d)/"picture.mkv";p.write_bytes(b)
            for sec in (4,13,24,40,60,76,96,112,132,148,168,184,204):
                with self.subTest(sec=sec):
                    f=F["tool"]("ffmpeg","-v","error","-nostdin","-protocol_whitelist","file",
                                "-ss",sec,"-i",p,"-vf","scale=160:90,format=gray","-frames:v",1,
                                "-threads","1","-f","rawvideo","pipe:1")
                    self.assertEqual(len(f),14400)
                    bits=[]
                    for y in (11,33,56,78):
                        for x in (20,60,100,140):
                            points=[f[(y+dy)*160+x+dx] for dy in (-3,0,3) for dx in (-4,0,4)]
                            bits.append("1" if min(points)>=177 else "0" if max(points)<=72 else "?")
                    self.assertEqual("".join(bits),mask[int(sec%36>=20)])
    def test_timed_reply_and_window_non_substitution(self):
        def row(x,code=0):
            return NS(returncode=code,stdout="INSTRUMENTATION_STATUS: probe="+x+
                "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED"+
                "\nINSTRUMENTATION_CODE: -1\n")
        mode=W["MODES"][E]
        self.assertEqual(W["packet"](mode,row(mode+";20120;20200")),Shot(E,20120,20200))
        for reply in (row(mode+";20120;20200",1),row(mode+";20200;20120"),
                      row(mode+";20120;22300"),row(mode+";020120;20200"),
                      row("P03_TIMED_GRID_LATE;20120;20200"),row(mode+";20120;20200;raw"),
                      row(mode+";0;20200"),row(mode+";20120;9999999999999")):
            self.assertIsNone(W["packet"](mode,reply))
        self.assertIsNone(W["packet"](E,row(E+";20120;20200")))
        proof=((point(13800,20000),point(15900,22100)),(20050,22200),Shot(E,20120,20200))
        alternate=((point(24000,30200),point(24400,30600)),(30550,30750),Shot(LATE,30580,30610))
        result=Panel(point(13200,19400),[proof,alternate]).verify()
        self.assertEqual(result.position,24400)
        before=proof[0][0];a,b=proof[1]
        self.assertIsNone(A["phase_range"](before.position+a-before.updated-650,before.position+b-before.updated+675))
        for r in (Shot(E,20049,20080),Shot(E,20120,22210),Shot(LATE,20120,20200),
                  Shot(E,21700,22200),Shot(E,21700,20800),object()):
            with self.subTest(bad=r):
                with self.assertRaisesRegex(ValueError,CUTOFF):
                    Panel(point(13200,19400),[(proof[0],proof[1],r),alternate]).verify()
    def test_exact_engine_and_helper_modes(self):
        self.assertEqual(A["engine_private"](ROOT)["run"].__name__,"run")
        h=P["load"](ROOT)
        self.assertEqual(h["STEPS"],R["P03_RENDER_SWITCH_STEPS"][A["CASE"]])
        self.assertEqual((h["ACTIVE"],h["TOTAL_RESERVE"]),(435.,118.))
        helper=runpy.run_path(str(ROOT/"p03-render-switch/project-helper.py"))
        raw=(ROOT/"media-proof-helper/WholeProof.java").read_bytes()
        self.assertNotIn(b"P03_TIMED_GRID_",raw)
        java=helper["projected"](raw).decode()
        host=(ROOT/"tv-ci-media.py").read_text()
        self.assertEqual(len(h["TRACE_MODES"]),8)
        for n in h["TRACE_MODES"]:
            self.assertIn(f'"{n}"',java)
            if n not in W["MODES"].values():self.assertIn(f'"{n}"',host)
        self.assertEqual(set(h["TRACE_MODES"]) & set(W["MODES"].values()),set(W["MODES"].values()))
        self.assertFalse(set(h["TRACE_MODES"]) & set(W["MODES"]))
        self.assertEqual(h["failure_code"](ValueError("TV_ENGINE_PLAY_POSITION_REWOUND"),[]),
                         "TV_ENGINE_PLAY_POSITION_REWOUND")
        self.assertNotIn("arbitrary-value",h["failure_code"](ValueError("arbitrary-value"),[]))
    def test_exact_dispatch_and_reader(self):
        marker=b"mode=full\nscope=tv-p03-render-switch\nrun=20261221t000000z-12\n"
        for raw,accepted in ((marker,True),(marker[:-1],False),
                             (marker.replace(b"-12",b"-00"),False),
                             (marker.replace(b"render-switch",b"render-other"),False),
                             (marker.replace(b"20261221",b"20260230"),False)):
            self.assertEqual(L["tv_regression_marker"](raw),accepted)
            with TemporaryDirectory() as folder:
                p=Path(folder)/".ac";p.mkdir()
                (p/"fingmi593-tv-test").write_bytes(raw)
                self.assertEqual(L["tv_p03_render_switch"](Path(folder)),accepted)
                self.assertEqual(L["tv_stock_with_helper_pack"](Path(folder)),accepted)
        self.assertEqual(R["case_order"](82),(A["CASE"],))
        self.assertEqual(R["suite_for"](82),"TV593_ANDROID11_STOCK_ARM64_P03_RENDER_SWITCH")
        self.assertEqual(R["P06_TRACK_PICK_VERSION"],80)

    def test_isolated_builder_keeps_other_scopes_byte_identical(self):
        runpy.run_path(str(ROOT/"p03-render-switch/test-owned-projection.py"))

if __name__=="__main__":unittest.main(verbosity=2)
