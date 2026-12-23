"""Exact reviewed corpus, staging identity, and APT-free media preflight."""
from io import BytesIO
import json
from pathlib import Path
import runpy
import tempfile
from unittest.mock import Mock, patch
from zipfile import ZIP_STORED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
P = runpy.run_path(str(HERE / "tv-ci-pinned-media.py"))
C,A = P["CI"],P["A"]
S = runpy.run_path(str(HERE / "tv-ci-media-stage.py"))
WHO = {"run":"501","attempt":"1","source":"a"*40,"job":"android-test"}
BACKUP = P["FIXTURES"] / (P["NAME"] + ".zip")
META = P["FIXTURES"] / (P["NAME"] + ".lock.json")
EXPECTED = P["REJECTED"]


def refused(action, label=EXPECTED):
    try:
        action()
    except ValueError as e:
        assert str(e) == label,(str(e),label)
    else:
        raise AssertionError("expected " + label)


data = P["check_assets"]()
assert len(data)==29
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    folder=root/"own-media"
    P["stage_assets"](folder,WHO)
    verified=A["load_assets"](folder,WHO)
    P["attest_staged"](verified)
    refused(lambda:A["load_assets"](folder,{**WHO,"run":"502"}),"MEDIA_IDENTITY")
    # Re-sealing a staged copy cannot make different bytes the reviewed fixture.
    local=(folder/"tracks.mkv")
    raw=local.read_bytes()
    local.write_bytes(raw[:-1]+bytes((raw[-1]^1,)))
    doc=json.loads((folder/"inputs.json").read_bytes())
    doc["files"]["tracks.mkv"][1]=A["digest"](local.read_bytes())
    (folder/"inputs.json").write_bytes(C["canonical"](doc))
    refused(lambda:P["attest_staged"](A["load_assets"](folder,WHO)))
    try:
        P["stage_assets"](folder,WHO)
    except FileExistsError:
        assert local.read_bytes()!=raw
    else:
        raise AssertionError("existing output overwritten")

for scenario in ("archive_changed","lock_changed","archive_link","malformed_lock","unapproved_entry","wrong_mkv_pin","wrong_stream","resealed_archive_and_lock"):
    with tempfile.TemporaryDirectory() as td:
        folder=Path(td).resolve()
        lock=folder/META.name
        archive=folder/BACKUP.name
        raw=BACKUP.read_bytes()
        doc=json.loads(META.read_bytes())
        if scenario in ("unapproved_entry","resealed_archive_and_lock"):
            b=BytesIO()
            replaced = {**data,"notes.txt":b"not approved"} if scenario=="unapproved_entry" else dict(data)
            if scenario=="resealed_archive_and_lock":
                replaced["tracks.mkv"] = bytes(len(data["tracks.mkv"]))
                doc["files"]["tracks.mkv"]=[len(replaced["tracks.mkv"]),A["digest"](replaced["tracks.mkv"])]
            with ZipFile(b,"w") as z:
                for n,media in sorted(replaced.items()):
                    zi=ZipInfo(n);zi.create_system=3;zi.external_attr=0o100644<<16
                    z.writestr(zi,media,compress_type=ZIP_STORED)
            raw=b.getvalue()
            doc["archive"]=[len(raw),A["digest"](raw)]
        elif scenario=="archive_changed":
            raw=raw[:-1]+bytes((raw[-1]^1,))
        elif scenario=="lock_changed":
            doc["fixture"]="unknown"
        elif scenario=="wrong_mkv_pin":
            doc["files"]["tracks.mkv"][1]="a"*64
        elif scenario=="wrong_stream":
            doc["streams"]["mkv"][2][2]="eng"
        lock.write_bytes(b'{"schema":1,"schema":2}' if scenario=="malformed_lock" else C["canonical"](doc))
        if scenario=="archive_link":
            archive.symlink_to(BACKUP)
        else:
            archive.write_bytes(raw)
        refused(lambda:P["check_assets"](folder))
        print("PINNED_FIXTURE_REFUSED",scenario)

scope=S["stage"].__globals__
for result in ("VALID_BEFORE_BUILD","BAD_BYTES_NO_BUILD"):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        sdk, java = root/"sdk",root/"jbr"
        for tool in (sdk/"build-tools/37.0.0/aapt2",java/"bin/java"):
            tool.parent.mkdir(parents=True)
            tool.touch()
        receipt=C["Receipt"](root/"tv-synth-receipt",WHO)
        receipt.start(media=True,adaptive_release=True)
        receipt.advance("RUNNER_READY")
        apt=Mock(side_effect=AssertionError("APT should be unreachable"))
        compile_=Mock(side_effect=ValueError("BEFORE_ANY_CHILD_STARTED"))
        source=Mock(side_effect=ValueError(EXPECTED)) if result.startswith("BAD") else Mock(return_value=data)
        with patch.dict(scope,FIXTURE={**S["FIXTURE"],"ensure":apt},
                        checkout_fixture_pins=lambda: {**P,"check_assets":source},run_stage=compile_), patch.object(S["subprocess"], "check_output", return_value=WHO["source"]):
            refused(lambda:S["stage"](root,sdk,java,WHO,checkout_fixtures=True),
                    EXPECTED if result.startswith("BAD") else "BEFORE_ANY_CHILD_STARTED")
        apt.assert_not_called()
        source.assert_called_once()
        if result.startswith("BAD"):
            compile_.assert_not_called()
            assert receipt.load()["cause"]==EXPECTED and receipt.load()["final"]=="NOT_RUN"
        else:
            compile_.assert_called_once()
        print("HOSTED_PINNED_MEDIA_APT_ZERO",result)
print("PINNED_MEDIA_EXACT 29; wrong run, resealed output and existing directory refused")

for v,phase,final in ((1,"RUNNER_READY","NOT_RUN"),(4,"RUNNER_READY","NOT_RUN"),
                      (5,"RUNNER_READY","NOT_RUN"),(6,"AVD_READY","NOT_RUN"),(6,"ANDROID_READY","INCOMPLETE")):
    with tempfile.TemporaryDirectory() as td:
        r=C["Receipt"](Path(td).resolve()/"receipt",WHO)
        r.start(media=v!=1,hls_only=v==5)
        shape=r.load()
        if v==4:
            shape["v"]=4
        shape.update(phase=phase,final=final,cause=EXPECTED)
        refused(lambda:C["check"](shape),"PINNED_MEDIA_CAUSE_SCOPE")
print("PINNED_FIXTURE_FAILURE_CAUSE_RUNNER_READY_NOT_RUN_COMPAT")
