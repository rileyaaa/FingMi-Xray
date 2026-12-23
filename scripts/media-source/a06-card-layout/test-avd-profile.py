"""Rehearse existing AVD prepare and Android-ready guard; never starts a guest."""
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import ast,re,unittest

P=Path(__file__).resolve().parent
R=P.parent/"tv-emulator-test.py"
A=run_path(str(P/"avd-profile.py"))
F=ast.parse(R.read_text())
C=run_path(str(P.parent/"tv-ci-receipt.py"))
SIZE=(1080,1920,320)
assert A["PLAN"]==SIZE
PLAN_TEXT="hw.lcd.width=1080\nhw.lcd.height=1920\nhw.lcd.density=320\n"
SAMPLE="avd.ini.displayname=Owned synthetic TV\nhw.keyboard=yes\n"

class ProfileTests(unittest.TestCase):
    def folder(self,root,conf):
        p=root/"avd/fm593.avd/config.ini"
        p.parent.mkdir(parents=True)
        p.write_text(conf)
        return p
    def test_owned_profile_replaces_only_three_geometry_fields(self):
        with TemporaryDirectory() as n:
            root=Path(n)
            for i,fmt in enumerate(("", "hw.lcd.width=320\nhw.lcd.height=480\nhw.lcd.density=160\n",
                                     "hw.lcd.width=640\nhw.lcd.density=240\n")):
                p=self.folder(root/str(i),SAMPLE+fmt)
                self.assertEqual(A["prepare"](root/str(i),"fm593"),SIZE)
                self.assertEqual(p.read_text(),SAMPLE+PLAN_TEXT)
                # Not an emulator or SDK default change.
                self.assertFalse(any(x.name!="config.ini" for x in p.parent.iterdir()))
    def test_ambiguous_profile_or_foreign_symlink_refuses_before_writing(self):
        with TemporaryDirectory() as n:
            root=Path(n)
            for i,conf in enumerate((SAMPLE+"hw.lcd.width=480\nhw.lcd.width=720\n",
                 SAMPLE+"hw.lcd.width=invalid\n", SAMPLE+"hw.lcd.width\n")):
                d=root/str(i);p=self.folder(d,conf)
                with self.assertRaises(ValueError):A["prepare"](d,"fm593")
                self.assertEqual(p.read_text(),conf)
            p=self.folder(root/"single",SAMPLE)
            q=root/"untouched.ini";q.write_text("outside synthetic sentinel\n")
            p.unlink();p.symlink_to(q)
            with self.assertRaises(ValueError):A["prepare"](root/"single","fm593")
            self.assertEqual(q.read_text(),"outside synthetic sentinel\n")
    def test_boot_readback_only_reads_known_locked_panel_and_density(self):
        with TemporaryDirectory() as n:
            root=Path(n);p=self.folder(root,SAMPLE+PLAN_TEXT)
            for pair,s in ((("Physical size: 1080x1920","Physical density: 320"),SIZE),
                           (("Physical size: 1920x1080","Physical density: 320"),(1920,1080,320))):
                cmds=[]
                def shell(*args,timeout):
                    cmds.append((args,timeout))
                    return pair[0] if args[1]=="size" else pair[1]
                self.assertEqual(A["readback"](root,"fm593",shell),s)
                self.assertEqual(cmds,[(("wm","size"),6),(("wm","density"),6)])
            for ws,wd in (("Physical size: 640x1280","Physical density: 320"),
                         ("Physical size: 1080x1920","Physical density: 160"),
                         ("Physical size: 1080x1920\nOverride size: 1280x720","Physical density: 320"),
                         ("Physical size: 1080x1920","Physical density: 320\nOverride density: 240")):
                with self.assertRaises(ValueError):
                    A["readback"](root,"fm593",lambda *x,**kw:ws if x[1]=="size" else wd)
            p.write_text(SAMPLE+"hw.lcd.width=640\nhw.lcd.height=1280\nhw.lcd.density=320\n")
            with self.assertRaises(ValueError):
                A["readback"](root,"fm593",lambda *_x,**_kw:self.fail("unowned plan read guest"))
    def hook(self,where,marker):
        fn=next(n for n in F.body if isinstance(n,ast.FunctionDef) and n.name==where)
        hooks=[n for n in ast.walk(fn) if isinstance(n,ast.If)
               and any(isinstance(x,ast.Constant) and x.value==marker for x in ast.walk(n))
               and isinstance(n.test,ast.Compare) and len(n.test.comparators)==1
               and isinstance(n.test.ops[0],ast.In)
               and isinstance(n.test.comparators[0],ast.Tuple)
               and tuple(ast.literal_eval(x.slice) for x in n.test.comparators[0].elts
                         if isinstance(x,ast.Subscript))==("A06_CARD_LAYOUT_VERSION","A06_CATEGORY_SIZE_VERSION")]
        self.assertEqual(len(hooks),1)
        return compile(ast.Module(body=hooks,type_ignores=[]),str(R),"exec")
    def test_exact_runner_two_hooks_preserve_other_scope(self):
        a=self.hook("prepare","A06_CARD_DISPLAY_PLAN")
        b=self.hook("isolated","A06_CARD_DISPLAY_PHYSICAL")
        app=P/"avd-profile.py"
        def load(p):
            self.assertEqual(Path(p),app)
            return A
        with TemporaryDirectory() as n:
            root=Path(n);self.folder(root,SAMPLE)
            marks=[];reads=[]
            def shell(*a,timeout):
                reads.append(a);self.assertEqual(timeout,6)
                return {"size":"Physical size: 1080x1920","density":"Physical density: 320"}[a[1]]
            v={"CI":C,"root":root,"AVD":"fm593","runpy":NS(run_path=load),
               "__file__":str(R),"Path":Path,"Stop":ValueError,"print":lambda *a:marks.append(a),
               "shell":shell}
            for setting in ("V09_DETAIL_TAIL_VERSION","A06_WALL_VERSION","A06_SETTINGS_VERSION","A06_CARD_LAYOUT_VERSION"):
                value=C[setting]
                exec(a,{**v,"display_profile":value});exec(b,{**v,"profile":value})
                if setting!="A06_CARD_LAYOUT_VERSION":
                    self.assertEqual((marks,reads),([],[]))
            self.assertEqual(marks,[("A06_CARD_DISPLAY_PLAN",*SIZE),("A06_CARD_DISPLAY_PHYSICAL",*SIZE)])
            self.assertEqual(reads,[("wm","size"),("wm","density")])
            marks.clear();reads.clear()
            separate=root/"category"
            self.folder(separate,SAMPLE)
            exec(a,{**v,"root":separate,"display_profile":C["A06_CATEGORY_SIZE_VERSION"]})
            exec(b,{**v,"root":separate,"profile":C["A06_CATEGORY_SIZE_VERSION"]})
            self.assertEqual(marks,[("A06_CARD_DISPLAY_PLAN",*SIZE),("A06_CARD_DISPLAY_PHYSICAL",*SIZE)])
            self.assertEqual(reads,[("wm","size"),("wm","density")])
            with self.assertRaisesRegex(ValueError,"A06_AVD_PROFILE_PHYSICAL_UNWITNESSED"):
                exec(b,{**v,"profile":C["A06_CARD_LAYOUT_VERSION"],"shell":lambda *_a,**_k:"Physical size: 320x480"})

if __name__=="__main__":unittest.main(verbosity=2)
