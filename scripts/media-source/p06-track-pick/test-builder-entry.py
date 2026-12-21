"""Prove the exact stock one-purpose builder touches only the dedicated exit projection."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import runpy,subprocess
D=Path(__file__).resolve().parent
B=D.parent
P=runpy.run_path(str(D/"project_audio.py"))
S=B/"media-proof-helper"
H=B/"tv-ci-media-helper.py"
class ReachedJava(Exception):pass
with TemporaryDirectory() as native:
    work=Path(native).resolve()
    p=work/"specific-audio-format-source"
    obj=SimpleNamespace(java=Path("/pinned/jdk/bin/java"),tools=Path("/pinned/toolchain"))
    rec=[]; compact=False
    def external(argv,**kwargs):
        assert argv[0]==Path("/pinned/jdk/bin/javac")
        source=[a for a in argv if isinstance(a,Path) and a.suffix==".java"]
        assert all(x.parent==p for x in source)
        assert {"AudioFormatPanel.java","WholeProof.java"} <= {x.name for x in source}
        assert not {"ScaleWhole.java","ExitSeed.java"} & {x.name for x in source}
        assert (p/"AndroidManifest.xml").read_bytes()==(S/"AndroidManifest.xml").read_bytes()
        original=(D/"java/AudioFormatPanel.java").read_bytes()
        generated=(p/"AudioFormatPanel.java").read_bytes()
        assert generated==P["scoped_panel"](original,compact,Path.read_bytes)
        whole=(p/"WholeProof.java").read_bytes()
        assert (b'P06_COMPACT_READ_ONLY' in whole) is compact
        assert (b'compactReadOnly(ui)' in whole) is compact
        assert b'P06_FORMAT_PANEL_READ' in whole and b'PV_MODE_FULL' not in whole
        rec.append("ONLY_AUDIO_COMPILER_ENTRY")
        raise ReachedJava
    with patch.object(subprocess,"run",side_effect=external):
        try:P["build"](obj,Path("/pinned/sdk"),work,base=B,source=S,builder=H,scope="tv-exo-audio-focus")
        except ValueError as e:assert str(e)=="P06_SELECT_SCOPE"
        else:raise AssertionError("wrong scope")
        assert not rec and not p.exists()
        try:P["build"](obj,Path("/pinned/sdk"),work,base=B,source=S,builder=H,scope=P["SCOPE"])
        except ReachedJava:pass
        else:raise AssertionError("did not reach exact compiler")
        assert rec==["ONLY_AUDIO_COMPILER_ENTRY"]
    compact=True
    rec.clear()
    work=work/"scoped-view-only"
    work.mkdir()
    p=work/"specific-audio-format-source"
    with patch.object(subprocess,"run",side_effect=external):
        try:P["build"](obj,Path("/pinned/sdk"),work,base=B,source=S,builder=H,scope=P["VIEW_SCOPE"])
        except ReachedJava:pass
        else:raise AssertionError("view scope not reached")
        assert rec==["ONLY_AUDIO_COMPILER_ENTRY"]
print("P06 NORMAL TRACK BUILDER: 3/3 isolated collector, stock view-only read and wrong scope; no D8, sign, SDK or device")
