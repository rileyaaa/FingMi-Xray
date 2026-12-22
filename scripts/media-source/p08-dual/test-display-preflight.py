"""Offline controls for the owned synthetic AVD; executes both runner hooks."""
import ast
from pathlib import Path
import runpy
import shutil
import tempfile
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "tv-emulator-test.py"
if not RUNNER.is_file():
    RUNNER = HERE / "tv-emulator-test.py"
HELPER = HERE / "display-preflight.py"
D = runpy.run_path(str(HELPER))
CI = runpy.run_path(str(RUNNER.with_name("tv-ci-receipt.py")))
# Use the exact runtime constants, but keep fixed expected scopes and labels.
# Distinguish the two V04 profiles at preparation; boot shares one flag.
PROFILES = {
    "p08": ("P08_DUAL_TRACKS_VERSION", "DUAL", "p08_dual"),
    "p05": ("P05_ASPECT_VERSION", "P05_ASPECT", "p05_aspect"),
    "p05-cold": ("P05_ASPECT_COLD_VERSION", "P05_ASPECT", "p05_aspect"),
    "v04": ("V04_VOD_LINES_VERSION", "V04", "v04_lines"),
    "v04-tail": ("V04_VOD_LINES_TAIL_VERSION", "V04", "v04_lines"),
    "p09": ("P09_MANAGEMENT_VERSION", "P09", "p09_management"),
    "l06-logo": ("GUIDE_LOGO_RENDER_VERSION", "L06_GUIDE", "guide_logo_render"),
    "l06-late-nondisplay": ("GUIDE_LATE_ONLY_VERSION", None, None),
    "a03-nondisplay": ("A03_HOME_TASK_VERSION", None, None),
}
FLAGS = {flag: mark for _, mark, flag in PROFILES.values() if flag is not None}
DEFAULTS = """# Exact form of Android emulator hardware-properties.ini
name = hw.lcd.width
type = integer
default = 320
abstract = LCD pixel width

name = hw.lcd.height
type = integer
default = 640
abstract = LCD pixel height

name = hw.lcd.depth
type = integer
enum = 16, 32
default = 16

name = hw.lcd.density
type = integer
enum = 120, 160, 240, 213, 320
default = 160
"""
def vals(w, h, d):
    return "".join(f"{k}={v}\n" for k, v in zip(D["KEYS"], (w,h,d)))


class Display(unittest.TestCase):
    def test_defaults_doubling_and_dp_exact(self):
        body, dims = D["configure"]("hw.keyboard=yes\nsnapshot.present=no\n", lambda: DEFAULTS)
        self.assertEqual(dims, (640,1280,320))
        self.assertEqual(body, "hw.keyboard=yes\nsnapshot.present=no\n"+vals(*dims))
        self.assertEqual((dims[0]*160//dims[2],dims[1]*160//dims[2]), (320,640))

    def test_preserves_valid_or_explicit_values(self):
        for triple in ((1920,1080,320),(720,1280,240),(1280,640,320)):
            with self.subTest(triple=triple):
                body, dims = D["configure"](vals(*triple), self.fail)
                self.assertEqual(dims, triple)
                self.assertEqual(body, vals(*triple))
        self.assertEqual(D["configure"]("hw.lcd.density = 120\n", lambda: DEFAULTS)[1], (640,1280,240))

    def test_ambiguous_refused(self):
        for content in ("hw.lcd.width=320\nhw.lcd.width=320", "hw.lcd.width=unknown", "hw.lcd.width = 0",
                        "hw.lcd.width", "hw.lcd.height=0320", "hw.lcd.density=-160"):
            with self.subTest(content=content), self.assertRaisesRegex(ValueError, "^DUAL_DISPLAY_CONFIG_REFUSED$"):
                D["configure"](content,lambda:DEFAULTS)
        for sdk in ("", DEFAULTS + "\nname = hw.lcd.width\ndefault = 320", DEFAULTS.replace("default = 320", "default = 0")):
            with self.subTest(sdk=sdk[:12]), self.assertRaisesRegex(ValueError, "^DUAL_DISPLAY_DEFAULT_REFUSED$"):
                D["configure"]("",lambda:sdk)

    def test_unsuitable_input_or_scaling_stops(self):
        for triple in ((330,1050,160), (200,640,160), (320,640,213), (1920,1920,320),
                       (320,640,480), (1280,720,655), (351,350,160)):
            with self.subTest(triple=triple), self.assertRaisesRegex(ValueError, "^DUAL_DISPLAY_PHYSICAL_SIZE_UNSUITABLE$"):
                D["configure"](vals(*triple), self.fail)

    def test_physical_readback_refuses_override_and_wrong_monitor(self):
        config = vals(640,1280,320)
        for size in ("Physical size: 640x1280","Physical size: 1280x640"):
            self.assertIn(D["verify"](config,size,"Physical density: 320"), ((640,1280,320),(1280,640,320)))
        for size, density in (("Physical size: 320x640","Physical density: 160"),
                              ("Physical size: 640x1280\nOverride size: 640x1280","Physical density: 320"),
                              ("Physical size: 640x1280","Physical density: 320\nOverride density: 320"),
                              ("Physical size: 1280x640","Physical density: 160"), ("","Physical density: 320"),
                              ("Physical size: 640x1280\nPhysical size: 640x1280","Physical density: 320")):
            with self.subTest(size=size,density=density), self.assertRaisesRegex(ValueError, "^DUAL_DISPLAY_PHYSICAL_MISMATCH$"):
                D["verify"](config,size,density)

    def test_ownership_links_are_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"origin"
            c = root/"avd"/"fm593.avd"/"config.ini"
            c.parent.mkdir(parents=True)
            c.write_text(vals(640,1280,320))
            self.assertEqual(D["read_owned"](root, "fm593"), (c, vals(640,1280,320)))
            private = Path(tmp)/"other"
            c.rename(private)
            c.symlink_to(private)
            with self.assertRaisesRegex(ValueError, "^DUAL_DISPLAY_CONFIG_REFUSED$"):
                D["read_owned"](root, "fm593")
            c.unlink()
            c.hardlink_to(private)
            with self.assertRaisesRegex(ValueError, "^DUAL_DISPLAY_CONFIG_REFUSED$"):
                D["read_owned"](root, "fm593")
            self.assertEqual(private.read_text(), vals(640,1280,320))


class Hooks(unittest.TestCase):
    def test_exact_owned_prepare_and_other_lane(self):
        tree=ast.parse(RUNNER.read_text())
        prepare=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="prepare")
        marks=[]; subprocess_calls=[]
        expected_calls=["AVD_CREATE","LIST_AVD","LIST_AVD"]
        def call(label,*args,**kw):
            subprocess_calls.append(label)
            if label=="LIST_AVD":return "fm593"
            if label!="AVD_CREATE":self.fail("unexpected prepare call: "+label)
            self.assertEqual(kw, {"stdin":"no\n","timeout":90})
            c=Path(args[-1])/"config.ini"
            c.parent.mkdir(parents=True)
            c.write_text("hw.keyboard=no\naudio=exact\n")
        def enforce(ok,label):
            if not ok:raise ValueError(label)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);helper_copy=root/"p08-dual"
            helper_copy.mkdir();shutil.copyfile(HELPER,helper_copy/HELPER.name)
            sdk=root/"sdk"
            for rel,body in (("emulator/emulator",""),("emulator/lib/hardware-properties.ini",DEFAULTS),
                    ("platform-tools/adb",""),("system-images/android-30/google_apis/x86_64/system.img",""),
                    ("system-images/android-30/google_apis/x86_64/source.properties","Pkg.Revision=16\n"),
                    ("cmdline-tools/latest/bin/sdkmanager",""),("cmdline-tools/latest/bin/avdmanager","")):
                path=sdk/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body)
            actual_version={m:CI[setting] for m,(setting,_,_) in PROFILES.items()}
            env={"__file__":str(root/"tv-emulator-test.py"),"Path":Path,"re":__import__("re"),
                 "shutil":SimpleNamespace(disk_usage=lambda _:SimpleNamespace(free=40*1024**3)),
                 "GIB":1024**3,"MEDIA_MODES":(),"IMAGE":"official","AVD":"fm593","CI":CI,
                 "regression_version":actual_version.get,"require":enforce,"Stop":ValueError,
                 "sdk_tools":lambda *args:None,"private":lambda *args,**kw:None,
                 "runpy":runpy,"call":call,"print":lambda *args:marks.append(args)}
            exec(compile(ast.Module(body=[prepare],type_ignores=[]),str(RUNNER),"exec"),env)
            for mode in (*PROFILES,"unscoped"):
                with self.subTest(mode=mode):
                    dest=root/mode
                    marks.clear();subprocess_calls.clear()
                    env["prepare"](dest,sdk,mode=mode)
                    expected=PROFILES.get(mode, (None,None,None))[1]
                    output=(dest/"avd/fm593.avd/config.ini").read_text()
                    self.assertIn("audio=exact",output)
                    self.assertEqual(output.count("hw.keyboard=yes"),1)
                    self.assertNotIn("hw.keyboard=no",output)
                    self.assertEqual([n for n in marks if str(n[0]).endswith("_DISPLAY_PLAN")],
                                     [] if expected is None else [(expected+"_DISPLAY_PLAN",640,1280,320)])
                    actual=[line for line in output.splitlines() if any(line.startswith(k+"=") for k in D["KEYS"])]
                    self.assertEqual(actual, [] if expected is None else vals(640,1280,320).splitlines())
                    self.assertEqual(subprocess_calls, expected_calls)

    def test_exact_boot_inner_block_uses_only_reads(self):
        t=ast.parse(RUNNER.read_text())
        candidates=[n for n in ast.walk(t) if isinstance(n,ast.If) and
                    any(isinstance(k,ast.Constant) and k.value=="DUAL_DISPLAY_PHYSICAL" for k in ast.walk(n))]
        # Locate the exact branch, not any enclosing try or enclosing if.
        hooks=[n for n in candidates if isinstance(n.test,ast.BoolOp) and isinstance(n.test.op,ast.Or)
               and all(isinstance(k,ast.Name) for k in n.test.values)
               and {k.id for k in n.test.values}==set(FLAGS)]
        self.assertEqual(len(hooks),1,"expected current stock physical display guard")
        self.assertEqual(len(hooks[0].test.values),len(FLAGS))
        code=compile(ast.Module(body=hooks,type_ignores=[]),str(RUNNER),"exec")
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);cfg=r/"avd"/"fm593.avd"/"config.ini";cfg.parent.mkdir(parents=True)
            cfg.write_text(vals(640,1280,320))
            def real_helper(name):
                self.assertEqual(Path(name),HELPER)
                return D
            for flag in (None,*FLAGS):
                with self.subTest(flag=flag):
                    seen=[];marks=[]
                    def shell(*a,**kw):
                        seen.append((a,kw))
                        self.assertEqual(a[0],"wm")
                        return {"size":"Physical size: 1280x640","density":"Physical density: 320"}[a[1]]
                    env={**{f:f==flag for f in FLAGS},"runpy":SimpleNamespace(run_path=real_helper),
                         "Path":Path,"__file__":str(RUNNER),"root":r,"AVD":"fm593","shell":shell,
                         "Stop":ValueError,"print":lambda *a:marks.append(a)}
                    exec(code,env)
                    expected=FLAGS.get(flag)
                    self.assertEqual(seen,[] if flag is None else [
                        (("wm","size"),{"timeout":6}),(("wm","density"),{"timeout":6})])
                    self.assertEqual(marks,[] if expected is None else [(expected+"_DISPLAY_PHYSICAL",1280,640,320)])
                    if flag is not None:
                        env["shell"]=lambda *a,**kw:"Override size: 1280x640"
                        with self.assertRaisesRegex(ValueError,"^DUAL_DISPLAY_PHYSICAL_MISMATCH$"):
                            exec(code,env)

if __name__ == "__main__":
    unittest.main(verbosity=2)
