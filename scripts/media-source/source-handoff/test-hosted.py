from pathlib import Path
import runpy,time,unittest
from types import SimpleNamespace
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
R=runpy.run_path(str(HERE/"hosted.py"))
CASE=runpy.run_path(str(HERE/"entry.py"))
class Hosted(unittest.TestCase):
    def test_real_package_equivalence_reader(self):
        raw="package:/data/app/~~Ab/tv_2==/base.apk"
        for paths,hash_result,expected in (
           ([raw,raw],"a"*64+"   "+raw[8:],True),
           ([raw,raw],"b"*64+"   "+raw[8:],False),
           ([raw,raw.replace("tv_2","tv_3")],"a"*64+"   "+raw[8:],False),
           ([raw+"\npackage:/data/app/other/split.apk"],"",False),
           ([raw.replace("tv_2","..")],"",False)):
            with self.subTest(paths=paths):
                phase=iter(paths)
                def shell(*args,timeout):
                    if args[:2]==("pm","path"):return next(phase)
                    self.assertEqual(args,("sha256sum",raw[8:]));return hash_result
                self.assertIs(R["installed"](shell,"a"*64),expected)

    def test_actual_adapter_binds_verified_assets_and_yields_only_owned_final(self):
        for mode in ("normal","bad_pid","wrong_folder","incomplete"):
            with self.subTest(mode=mode):
                calls=[];facts=[]
                def shell(*a,timeout):
                    self.assertEqual(a,("pidof",R["PKG"]))
                    return "42" if mode!="bad_pid" else "42 44"
                def Normal(guest,vod,*x):
                    self.assertEqual(guest["profile_driver"].pid,"42")
                    return ("stock normal",guest["profile_driver"].pid)
                S=runpy.run_path(str(ROOT/"v06-profile/profile-journey.py"))
                hooks={
                    "tv-ci-source-storage.py":{"Driver":type("D",(),{"__init__":lambda *x:None})},
                    "v06-profile/profile-journey.py":dict(S,Normal=Normal),
                    "tv-ci-vod.py":{},
                }
                def source(guest,profile,vod,clips,normal,manifest,report,*,deadline,installed):
                    self.assertEqual(manifest,dict(abi="arm64-v8a",attempt=1,api=30,apk="a"*64,generator=CASE["GENERATOR"]))
                    self.assertEqual(set(clips),{"north","south"})
                    self.assertEqual(normal,("stock normal","42"))
                    self.assertIs(installed,R["installed"])
                    calls.append("source")
                    report("A_REQUEST_PENDING")
                    return CASE["FINAL"] if mode=="normal" else None
                hooks["source-handoff/entry.py"]={"run":source,"FINAL":CASE["FINAL"]}
                env=R["run"].__globals__
                def rp(path):return hooks[Path(path).relative_to(ROOT).as_posix()]
                with patch.dict(env,{"runpy":SimpleNamespace(run_path=rp)}):
                    args=({"shell":shell},"arm64-v8a","a"*64,ROOT if mode!="wrong_folder" else HERE,facts.append)
                    if mode=="normal":
                        self.assertIs(R["run"](*args,deadline=time.monotonic()+580),True)
                        self.assertEqual(facts,["A_REQUEST_PENDING",CASE["FINAL"]])
                        self.assertEqual(calls,["source"])
                    else:
                        with self.assertRaises(ValueError):R["run"](*args,deadline=time.monotonic()+580)
                        self.assertNotIn(CASE["FINAL"],facts)
                        self.assertEqual(calls,["source"] if mode=="incomplete" else [])
if __name__=="__main__":unittest.main(verbosity=2)
