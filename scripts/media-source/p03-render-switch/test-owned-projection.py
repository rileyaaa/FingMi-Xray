"""Run restricted ordinary media helper staging and cross-lane identity guards on the host."""
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch
import ast,runpy,shutil,subprocess,zipfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
H=runpy.run_path(str(HERE/"project-helper.py"))
READY=b"dex\n035\0AtlasMKVProof TRACK_CHIP_CLICKED P03_TIMED_GRID_EARLY P03_TIMED_GRID_LATE"
NODE=b"""E: manifest
  package org.fingmi593.wholeproof
  E: application
    A: android:testOnly(0x01010272)=true
    A: android:allowBackup(0x01010280)=false
  E: instrumentation .WholeProof
"""
checks=0
def ok():
    global checks
    checks+=1
def refuses(code, f):
    try:
        f()
    except ValueError as e:
        assert str(e)==code,(e,code)
        ok()
    else:
        raise AssertionError(code)

p05=runpy.run_path(str(BASE/"p05-tv-aspect/project-scale.py"))
source=BASE/"media-proof-helper"
original=H["inputs"](BASE)
before=original["WholeProof.java"]
after=H["projected"](before)
assert len(original)==29 and H["blob"](before)==H["STOCK"] and H["blob"](after)==H["PROJECTED"]
host_leaf="GuideRowsTest.java"
assert set(H["HOST_ONLY"])=={host_leaf} and host_leaf not in original
assert H["blob"]((source/host_leaf).read_bytes())==H["HOST_ONLY"][host_leaf]
assert (len(before),len(after))==(99600,100287)
assert b"P03_TIMED_GRID_" not in before and after.count(b"P03_TIMED_GRID_")==8
ok()
for name,raw in original.items():
    assert H["blob"](raw)==p05["BASE"][name]
ok()
refuses("P03_RENDER_HELPER_WHOLE_PIN",lambda:H["projected"](after))
refuses("P03_RENDER_HELPER_WHOLE_PIN",lambda:H["projected"](before[:-1]+b" "))

class Tool:
    def __init__(self, code=READY,tree=NODE):
        self.events=[]
        self.code=code
        self.tree=tree

    def run(self, argv, **kw):
        executable=Path(argv[0]).name
        self.events.append(executable)
        assert kw["check"] is True and kw["timeout"]==40
        files=[Path(x) for x in argv]
        if executable=="javac":
            names={f.name for f in files if f.suffix==".java"}
            assert names==set(original)-{"AndroidManifest.xml"} and len(names)==28
            for f in [f for f in files if f.suffix==".java"]:
                assert f.parent.name=="p03-render-helper-source" and f.parent.stat().st_mode&0o777==0o700
                assert f.read_bytes()==(after if f.name=="WholeProof.java" else original[f.name])
        elif executable=="jar":
            files[3].write_bytes(b"synthetic jar")
        elif executable=="d8":
            assert argv[argv.index("--min-api")+1]=="30"
            (files[argv.index("--output")+1]/"classes.dex").write_bytes(self.code)
        elif executable=="aapt2":
            manifest=files[argv.index("--manifest")+1]
            assert manifest.read_bytes()==original["AndroidManifest.xml"]
            with zipfile.ZipFile(files[argv.index("-o")+1],"x") as z:
                z.writestr("AndroidManifest.xml",b"synthetic packed manifest")
        elif executable=="zipalign":
            assert argv[1:4]==("-P","16","4")
            shutil.copyfile(files[-2],files[-1])
        else:
            raise AssertionError(executable)

    def dump(self, argv, **kwargs):
        assert Path(argv[0]).name=="aapt2" and argv[1:3]==["dump","xmltree"]
        assert kwargs=={"timeout":15}
        return self.tree

gate=SimpleNamespace(java=Path("/not-executed/java/bin/java"),tools=Path("/not-executed/build-tools"))
with TemporaryDirectory(prefix="p03-owned-helper-check-") as scratch:
    work=Path(scratch)
    strict=lambda w,t: H["build"](gate,Path("/not-executed/sdk37"),w,base=BASE,scope=H["SCOPE"])
    def stage(name, tool):
        folder=work/name
        folder.mkdir()
        with patch.object(subprocess,"run",tool.run),patch.object(subprocess,"check_output",tool.dump):
            return strict(folder, tool)
    tool=Tool()
    packaged=stage("correct",tool)
    assert packaged==work/"correct/helper/aligned.apk"
    with zipfile.ZipFile(packaged) as z:
        assert z.namelist()==["AndroidManifest.xml","classes.dex"] and z.read("classes.dex")==READY
    assert tool.events==["javac","jar","d8","aapt2","zipalign"]
    ok()
    assert {n:(source/n).read_bytes() for n in original}==original
    assert not (work/"correct/p03-render-helper-source"/host_leaf).exists()
    with TemporaryDirectory(prefix="p03-control-scale-") as reference:
        ref=Path(reference)
        p05["cook"](source,ref/"valid")
        assert b"P03_TIMED_GRID_" not in (ref/"valid/WholeProof.java").read_bytes()
        untouched=ref/"altered"
        shutil.copytree(source,untouched)
        (untouched/"WholeProof.java").write_bytes(after)
        refuses("P05_PROJECTION_SCOPE", lambda:p05["cook"](untouched,ref/"refused"))
    ok()
    refuses("P03_RENDER_HELPER_DEX_SCOPE",lambda:stage("missing",Tool(READY.replace(b"P03_TIMED_GRID_EARLY",b"NOT_A_REAL_MODE"))))
    refuses("P03_RENDER_HELPER_DEX_SCOPE",lambda:stage("duplicate",Tool(READY+b" P03_TIMED_GRID_EARLY")))
    refuses("MEDIA_HELPER_CODE",lambda:stage("extra-behavior",Tool(READY+b" ACTION_SET_TEXT")))
    refuses("MEDIA_HELPER_MANIFEST",lambda:stage("manifest",Tool(tree=NODE+b"  E: receiver unrelated\n")))
    refuses("P03_RENDER_HELPER_BUILD_SCOPE",lambda:H["build"](gate,Path("/nonexistent"),work,base=BASE,scope="tv-p05-aspect-present"))
    refuses("P03_RENDER_HELPER_PRIVATE_DESTINATION",lambda:strict(work/"correct",tool))
    other=work/"source-copy";other.mkdir()
    shutil.copytree(source,other/"media-proof-helper")
    (other/"p05-tv-aspect").mkdir()
    shutil.copyfile(BASE/"p05-tv-aspect/project-scale.py",other/"p05-tv-aspect/project-scale.py")
    copied=other/"media-proof-helper"
    host=copied/host_leaf
    original_host=host.read_bytes()
    host.unlink()
    refuses("P03_RENDER_HELPER_SOURCE_TREE",lambda:H["inputs"](other))
    host.write_bytes(original_host[:-1]+b" ")
    refuses("P03_RENDER_HELPER_INPUT_PIN",lambda:H["inputs"](other))
    host.unlink()
    host.symlink_to(source/host_leaf)
    refuses("P03_RENDER_HELPER_INPUT",lambda:H["inputs"](other))
    host.unlink()
    host.write_bytes(original_host)
    extra=copied/"UnknownSuite.java"
    extra.write_text("class UnknownSuite {}")
    refuses("P03_RENDER_HELPER_SOURCE_TREE",lambda:H["inputs"](other))
    extra.unlink()
    old=other/"media-proof-helper/FrameGrid.java"
    original_grid=old.read_bytes()
    old.write_bytes(original_grid[:-1]+b" ")
    refuses("P03_RENDER_HELPER_INPUT_PIN",lambda:H["inputs"](other))
    old.unlink()
    old.symlink_to(source/"FrameGrid.java")
    refuses("P03_RENDER_HELPER_INPUT",lambda:H["inputs"](other))

# Keep the signer in the original one-time TV staging graph. This AST check
# inspects only the normal local-sources predicate and dedicated P03 graft.
node=ast.parse((BASE/"tv-test-apk.py").read_text())
fn=next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=="assemble")
decl=next(n for n in fn.body if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=="p03_render")
assert ast.unparse(decl.value)=="local_sources and module('ci-lane')['tv_p03_render_switch'](A['ROOT'])"
route=[n for n in ast.walk(fn) if isinstance(n,ast.If) and ast.unparse(n.test)=="p03_render"]
assert len(route)==1 and "p03-render-switch/project-helper.py" in ast.unparse(route[0].body[0])
assert ast.unparse(route[0].body[1])=="p05_unsigned = render['build'](gate, sdk, work, base=HERE, scope=render['SCOPE'])"
ok()
assert checks==20,checks
print("P03_OWNED_PROJECTION",checks,"exact private source/normal fake packing and cross-scope rejection checks; no SDK or Android")
