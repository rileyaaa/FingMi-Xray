"""Check both real build intake paths without fetching or running the vendor JAR."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
import shutil
import tempfile
import urllib.request
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/"tv-preflight.py"))
M=runpy.run_path(str(HERE/"tv-maven.py"))
D=runpy.run_path(str(HERE/"tv-ci-dependencies.py"))
J=P["JUPNP"]
C=J["OKHTTP_COORD"]
N,S,H=J["CHECKOUT"][C]
F=D["load_plan"]()[0]
assert {k:len(v) for k,v in F.items()}=={"COMPILER":122,"MAVEN":835,"MEDIA_METADATA":17}
compiler_rows=[i for i in P["plan"]() if i[1]==N]
maven_rows=M["parse"](M["read"](HERE/"assemble-maven.lock",M["LOCK"]))
assert compiler_rows==[(H,N,J["CENTRAL"]+C,4)] and maven_rows[C]==(H,S,"central")
assert J["maven_coordinate"](C,"central")==J["compiler_coordinate"](N,J["CENTRAL"]+C)==C
ROOT=M["ROOT"]
canonical=ROOT/"m2"/C
assert canonical.stat().st_size==963622
expected=J["read_checkout"](ROOT,H,S,coordinate=C)

def no_net(*args,**kwargs):
    raise AssertionError("validated publisher checkout attempted network")

class NeverNetwork:
    open=staticmethod(no_net)

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp).resolve()
    log=io.StringIO()
    with redirect_stdout(log), patch.dict(P["stage"].__globals__,plan=lambda:compiler_rows,
                                          build_opener=lambda *_:NeverNetwork()):
        P["stage"](work/"compiler")
    assert (work/"compiler"/N).read_bytes()==expected
    assert "OKHTTP_PINNED_CHECKOUT COMPILER 963622 "+H in log.getvalue()
    with redirect_stdout(log), patch.object(urllib.request,"build_opener",lambda *_:NeverNetwork()):
        M["layout"](work/"seed",work/"gradle",{C:maven_rows[C]},fetch=True)
    assert "OKHTTP_PINNED_CHECKOUT MAVEN 963622 "+H in log.getvalue()
    assert (work/"gradle"/C).read_bytes()==expected
    assert (work/"gradle"/"SHA256SUMS").read_text()==H+"  "+C+"\n"

    isolated=work/"wrong"
    target=isolated/"m2"/C
    target.parent.mkdir(parents=True)
    shutil.copyfile(canonical,target)
    for name in J["OKHTTP_RIGHTS"]:
        shutil.copyfile(canonical.parent/name,target.parent/name)

    def refused(probe):
        try:
            probe()
        except J["Refused"] as error:
            assert str(error)=="OKHTTP_CHECKOUT_NOTICE_REFUSED"
        else:
            raise AssertionError("missing or replaced notice accepted")

    note=target.parent/"NOTICE"
    note.unlink()
    refused(lambda:J["read_checkout"](isolated,H,S,coordinate=C))
    note.write_bytes(b"changed notice")
    refused(lambda:J["read_checkout"](isolated,H,S,coordinate=C))
    note.unlink()
    note.symlink_to(canonical.parent/"NOTICE")
    refused(lambda:J["read_checkout"](isolated,H,S,coordinate=C))

print("OKHTTP_VERIFIED_CHECKOUT 963622 "+H+"; actual JAR on compiler and Gradle intake, no network")
print("OKHTTP_LOCKED_NOTICES 4 verified; missing/wrong/symlink 3/3 refused")
print("UNCHANGED_LOCK_CARDINALITIES compiler=122 maven=835 metadata=17")
