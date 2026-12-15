"""Exercise fixture-tool intake without network, privilege escalation or device access."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
from unittest.mock import Mock, patch

F = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-fixture-tools.py")))
GO = F["ensure"].__globals__
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--official-deb", type=Path)
official = parser.parse_args().official_deb
need = F["ToolError"]

if official:
    official = official.resolve(strict=True)
    assert official.stat().st_size == F["PACKAGE_SIZE"] and F["digest"](official) == F["PACKAGE_SHA"]
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["/usr/bin/dpkg-deb", "--extract", official, td], check=True, timeout=15)
        for name,pin in F["TOOLS"].items():
            b = Path(td)/"usr"/"bin"/name
            assert F["digest"](b)==pin and b"version 6.1.1-3ubuntu5" in b.read_bytes()
    print("REAL_OFFICIAL_NOBLE_DEB_SHA_AND_BOTH_EXECUTABLE_SHAS_VERIFIED; NO_HOST_INSTALL")

STATUS = "Package: installed-shared\nStatus: install ok installed\nArchitecture: amd64\nVersion: 1:2-3\n\n"
PLAN = b"0 upgraded, 2 newly installed, 0 to remove and 0 not upgraded.\nInst ffmpeg (7:6.1.1-3ubuntu5 [amd64])\nInst new-lib (2 [amd64])\nConf new-lib (2 [amd64])\nConf ffmpeg (7:6.1.1-3ubuntu5 [amd64])\n"
O = {"ffmpeg":"VERIFIED","ffprobe":"VERIFIED"}
for case, first, host, expected, count in (
    ("READY_WITHOUT_PATH", O, True, "", 0),
    ("FFMPEG_MISSING_ONLY", {**O,"ffmpeg":"MISSING"}, False, "FFMPEG_MISSING", 0),
    ("FFPROBE_MISSING_ONLY", {**O,"ffprobe":"MISSING"}, False, "FFPROBE_MISSING", 0),
    ("BOTH_MISSING", dict.fromkeys(O,"MISSING"), False, "BOTH_MISSING", 0),
    ("UNAPPROVED_EXECUTABLE", {**O,"ffmpeg":"UNTRUSTED"}, True, "TOOL_UNVERIFIED", 0),
    ("DYNAMIC_LOADER_OR_VERSION_FAILED", {**O,"ffprobe":"UNUSABLE"}, True, "TOOL_UNVERIFIED", 0),
    ("FETCH_ZERO_NO_BYTES", dict.fromkeys(O,"MISSING"), True, "PACKAGE_DIGEST", 1),
    ("FETCH_ZERO_WRONG_BYTES", dict.fromkeys(O,"MISSING"), True, "PACKAGE_DIGEST", 1),
    ("SIGNED_APT_INDEX_REFUSED", dict.fromkeys(O,"MISSING"), True, "BOTH_MISSING", 2),
    ("TIME_BOUND_NO_RETRY", dict.fromkeys(O,"MISSING"), True, "BOTH_MISSING", 4),
    ("INSTALL_ZERO_BUT_FFPROBE_MISSING", dict.fromkeys(O,"MISSING"), True, "FFPROBE_MISSING", 4),
    ("LOCKED_INSTALL_FALLBACK", dict.fromkeys(O,"MISSING"), True, "", 4),
    ("APT_UPGRADE_PLAN_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_PLAN_REFUSED", 3),
    ("APT_REMOVAL_PLAN_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_PLAN_REFUSED", 3),
    ("APT_DIRTY_STATE_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_PLAN_REFUSED", 3),
):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td).resolve()
        status=tmp/"status"
        status.write_text(STATUS)
        body=b"only synthetic fake package" if official is None else official.read_bytes()
        trace=[]
        report=Mock(side_effect=[first, {**O,"ffprobe":"MISSING"} if case=="INSTALL_ZERO_BUT_FFPROBE_MISSING" else O])
        def pretend(cmd, env, timeout, stdout=None):
            trace.append(cmd)
            assert env["PATH"]==F["CLEAN_ENV"]["PATH"] and timeout in (12,25,45,75)
            if len(trace)==1:
                package=Path(cmd[-1])
                assert cmd[0]=="/usr/bin/curl" and cmd[cmd.index("--proto")+1]=="=https"
                assert package.name==F["PACKAGE"] and cmd[-3]==F["ORIGIN"]+"/pool/universe/f/ffmpeg/"+F["PACKAGE"]
                if case!="FETCH_ZERO_NO_BYTES":
                    package.write_bytes(body if case!="FETCH_ZERO_WRONG_BYTES" else body[:-1] + b"!")
            if len(trace)>=2:
                assert cmd[:6]==("/usr/bin/sudo","-n","/usr/bin/env","DEBIAN_FRONTEND=noninteractive","/usr/bin/apt-get","-o")
                assert "Dir::Etc::sourceparts=-" in cmd and "APT::Get::AllowUnauthenticated=false" in cmd
                assert "Acquire::https::Verify-Peer=true" in cmd and "Acquire::https::Verify-Host=true" in cmd
                src,=[Path(p.split("=",1)[1]) for p in cmd if p.startswith("Dir::Etc::sourcelist=")]
                assert src.read_text()==f"deb [arch=amd64 signed-by={F['KEYRING']}] {F['ORIGIN']} noble main universe\n"
                if case=="SIGNED_APT_INDEX_REFUSED":
                    raise subprocess.CalledProcessError(100,cmd)
            if len(trace)>=3:
                prefs,=[Path(x.split("=",1)[1]) for x in cmd if x.startswith("Dir::Etc::preferences=")]
                assert prefs.read_text()==F["installed_preferences"](STATUS)
                assert ("--simulate" in cmd) == (len(trace)==3)
                if len(trace)==3:
                    stdout.write(PLAN + ({"APT_UPGRADE_PLAN_REFUSED":b"Inst old-lib [1] (2 [amd64])\n",
                                         "APT_REMOVAL_PLAN_REFUSED":b"Remv old-lib [1]\n"}.get(case,b"")))
                    if case=="APT_DIRTY_STATE_REFUSED":
                        status.write_text(STATUS.replace("1:2-3","1:2-4"))
                assert cmd[-5:-1]==("--no-install-recommends","--no-upgrade","--no-remove","install")
                assert Path(cmd[-1]).read_bytes()==body
                if len(trace)==4 and case=="TIME_BOUND_NO_RETRY":
                    raise subprocess.TimeoutExpired(cmd,timeout)
        with patch.dict(GO,observe=report,supported=lambda:host,PACKAGE_SIZE=len(body),
                        PACKAGE_SHA=hashlib.sha256(body).hexdigest(),DPKG_STATUS=status):
            try:
                F["ensure"](tmp, F["time"].monotonic()+1000, pretend)
            except need as error:
                assert str(error)=="MEDIA_STAGE_FIXTURE_"+expected,(case,error)
            else:
                assert not expected,case
        assert len(trace)==count,(case,trace)
        print("TOOL_INTAKE_SCOPE",case,"commands",len(trace))
# Diagnose the two lookups independently even when the first one fails.
with patch.dict(GO,status=lambda tool: "MISSING" if tool=="ffmpeg" else "VERIFIED"), \
     patch.object(F["shutil"],"which",side_effect=["/untrusted/ffmpeg",None]):
    assert F["observe"]()=={"ffmpeg":"MISSING","ffprobe":"VERIFIED"}
# The physical Debian environment has different binaries, so running -version
# must never happen for those bytes. Do not install anything on this host.
with patch.object(subprocess,"run",side_effect=AssertionError("unapproved host binary executed")):
    for name in F["TOOLS"]:
        value=F["status"](name)
        assert value in ("MISSING","UNTRUSTED"),value
print("PER_TOOL_PATH_STATUS; FOREIGN_LOCAL_BINARIES_REFUSED_WITHOUT_EXECUTION")
# Exercise the real per-binary version gate with fixed-file SHA, mode and owner
# separate from executable stdout. Do not run any fixture binary.
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    body = b"exact fake binary bytes"
    pins = {name:hashlib.sha256(body).hexdigest() for name in F["TOOLS"]}
    for name in F["TOOLS"]:
        (root/name).write_bytes(body)
    spec = Mock(st_mode=0o100755, st_uid=0)
    for name in F["TOOLS"]:
        for candidate, expected in ((name+" version "+F["VERSION"]+" Copyright Ubuntu\n","VERIFIED"),
                                    (name+" version 7.1-1 Copyright Debian\n","UNUSABLE"),
                                    ("other version "+F["VERSION"]+"\n","UNUSABLE")):
            with patch.dict(GO,BIN=root,TOOLS=pins),patch.object(Path,"lstat",return_value=spec), \
                    patch.object(subprocess,"run",return_value=Mock(stdout=candidate,returncode=0)) as call:
                assert F["status"](name)==expected
                call.assert_called_once()
                assert call.call_args.args[0]==[root/name,"-version"]
                assert call.call_args.kwargs["env"]==F["CLEAN_ENV"] and call.call_args.kwargs["timeout"]==5
print("BOTH_EXACT_PINNED_VERSION_LINES_ACCEPTED; WRONG_NAME_OR_VERSION_REJECTED")
with tempfile.TemporaryDirectory() as td:
    tmp=Path(td)
    clock=iter([0, 0, 0, F["INSTALL_BUDGET"] + 1])
    execute=Mock(return_value=None)
    with patch.dict(GO,observe=lambda:dict.fromkeys(O,"MISSING"),supported=lambda:True), \
            patch.object(F["time"],"monotonic",side_effect=lambda:next(clock)):
        try:
            F["ensure"](tmp,1000,execute)
        except need as error:
            assert str(error)=="MEDIA_STAGE_FIXTURE_BUDGET"
        else:
            raise AssertionError("command rc=0 after wall time cannot report success")
    execute.assert_called_once()
print("LATE_COMMAND_ZERO_EXIT_REFUSED; NO_RETRY_OR_BUILD_ADVANCE")
