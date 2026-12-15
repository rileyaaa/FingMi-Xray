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
    ("SIGNED_APT_INDEX_REFUSED", dict.fromkeys(O,"MISSING"), True, "BOTH_MISSING", 1),
    ("APT_UPGRADE_PLAN_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_PLAN_REFUSED", 2),
    ("APT_REMOVAL_PLAN_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_PLAN_REFUSED", 2),
    ("FFMPEG_SIGNED_HASH_REFUSED", dict.fromkeys(O,"MISSING"), True, "PACKAGE_DIGEST", 3),
    ("UNAPPROVED_URI_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_CLOSURE_REFUSED", 3),
    ("MISSING_URI_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_CLOSURE_REFUSED", 3),
    ("MISSING_DEP_CACHE", dict.fromkeys(O,"MISSING"), True, "APT_CLOSURE_REFUSED", 4),
    ("TAMPERED_DEP_CACHE", dict.fromkeys(O,"MISSING"), True, "APT_CLOSURE_REFUSED", 4),
    ("FOREIGN_ARCHIVE_CACHE", dict.fromkeys(O,"MISSING"), True, "APT_CLOSURE_REFUSED", 4),
    ("APT_DIRTY_STATE_REFUSED", dict.fromkeys(O,"MISSING"), True, "APT_PLAN_REFUSED", 4),
    ("TIME_BOUND_NO_RETRY", dict.fromkeys(O,"MISSING"), True, "APT_CLOSURE_REFUSED", 4),
    ("INSTALL_ZERO_BUT_FFPROBE_MISSING", dict.fromkeys(O,"MISSING"), True, "FFPROBE_MISSING", 5),
    ("VERIFIED_CACHE_OFFLINE_INSTALL", dict.fromkeys(O,"MISSING"), True, "", 5),
):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td).resolve()
        status=tmp/"status"; status.write_text(STATUS)
        body=b"only synthetic fake package" if official is None else official.read_bytes()
        dep=b"synthetic dependency bytes"
        sums=lambda v:hashlib.sha256(v).hexdigest()
        ff="ffmpeg_7%3a6.1.1-3ubuntu5_amd64.deb"; lib="new-lib_2_amd64.deb"
        uris=(f"'{F['ORIGIN']}/pool/universe/f/ffmpeg/{F['PACKAGE']}' {ff} {len(body)} SHA256:{sums(body)}\n"
              f"'{F['ORIGIN']}/pool/main/n/new-lib/{lib}' {lib} {len(dep)} SHA256:{sums(dep)}\n").encode()
        trace=[]
        report=Mock(side_effect=[first, {**O,"ffprobe":"MISSING"} if case=="INSTALL_ZERO_BUT_FFPROBE_MISSING" else O])
        def pretend(cmd, env, timeout, stdout=None):
            trace.append(cmd); step=len(trace)
            assert env["PATH"]==F["CLEAN_ENV"]["PATH"] and timeout in (12,45,75)
            conf=Path(env['APT_CONFIG']); scratch=conf.parent
            assert conf.is_file() and (scratch/'lists/partial').stat().st_mode&0o777==0o700
            assert (scratch/'archives/partial').stat().st_mode&0o777==0o700
            assert (scratch/'status').read_text()==STATUS and (scratch/'installed.pref').read_text()==F['installed_preferences'](STATUS)
            assert "Dir::Etc::sourceparts=-" in cmd and "APT::Get::AllowUnauthenticated=false" in cmd
            assert "Acquire::https::Verify-Peer=true" in cmd and "Acquire::https::Verify-Host=true" in cmd
            if step <= 3: assert cmd[0]=="/usr/bin/apt-get" and "/usr/bin/sudo" not in cmd
            if step==1:
                assert cmd[-1]=='update'
                if case=="SIGNED_APT_INDEX_REFUSED": raise subprocess.CalledProcessError(100,cmd)
            elif step==2:
                assert '--simulate' in cmd and cmd[-1]=='ffmpeg='+F['WANTED_VERSION']
                stdout.write(PLAN + {"APT_UPGRADE_PLAN_REFUSED":b"Inst old-lib [1] (2 [amd64])\n",
                                    "APT_REMOVAL_PLAN_REFUSED":b"Remv old-lib [1]\n"}.get(case,b""))
            elif step==3:
                assert '--print-uris' in cmd and '--download-only' in cmd and 'Acquire::ForceHash=sha256' in cmd
                raw=uris
                if case=="UNAPPROVED_URI_REFUSED": raw=raw.replace(F['ORIGIN'].encode(),b'https://example.invalid/ubuntu',1)
                if case=="FFMPEG_SIGNED_HASH_REFUSED": raw=raw.replace(sums(body).encode(),b'a'*64,1)
                if case=="MISSING_URI_REFUSED": raw=raw.split(b'\n',1)[0]+b'\n'
                stdout.write(raw)
            elif step==4:
                assert cmd[:3]==('/usr/bin/env','--chdir='+str(scratch/'archives'),'/usr/bin/apt-get')
                assert cmd[-3:]==('download','ffmpeg:amd64='+F['WANTED_VERSION'],'new-lib:amd64=2')
                if case=="TIME_BOUND_NO_RETRY": raise subprocess.TimeoutExpired(cmd,timeout)
                (scratch/'archives'/ff).write_bytes(body)
                if case!="MISSING_DEP_CACHE": (scratch/'archives'/lib).write_bytes(b'invalid' if case=="TAMPERED_DEP_CACHE" else dep)
                if case=="FOREIGN_ARCHIVE_CACHE": (scratch/'archives'/'foreign.deb').write_bytes(b'not planned')
                if case=="APT_DIRTY_STATE_REFUSED": status.write_text(STATUS.replace("1:2-3","1:2-4"))
            else:
                assert cmd[:4]==('/usr/bin/sudo','-n','/usr/bin/env','-i') and cmd.count('/usr/bin/apt-get')==1
                assert '--no-download' in cmd and '--no-remove' in cmd and '--no-upgrade' in cmd
                assert 'Dir::Bin::Methods='+str(scratch/'no-acquire-methods') in cmd and not list((scratch/'no-acquire-methods').iterdir())
                assert 'Dir::State::status='+str(status) in cmd and not any(x in cmd for x in ('update','download','--download-only','--ignore-missing'))
        with patch.dict(GO,observe=report,supported=lambda:host,PACKAGE_SIZE=len(body),PACKAGE_SHA=sums(body),DPKG_STATUS=status):
            try:
                F["ensure"](tmp, F["time"].monotonic()+1000, pretend)
            except need as error:
                assert str(error)=="MEDIA_STAGE_FIXTURE_"+expected,(case,error)
            else:
                assert not expected,case
        assert len(trace)==count,(case,trace)
        assert sum(cmd[0]=='/usr/bin/sudo' for cmd in trace)==int(count==5)
        print("TOOL_INTAKE_SCOPE",case,"commands",len(trace),"sudo_install",int(count==5))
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
    status=tmp/"status"; status.write_text(STATUS)
    clock=iter([0, 0, 0, F["INSTALL_BUDGET"] + 1])
    execute=Mock(return_value=None)
    with patch.dict(GO,observe=lambda:dict.fromkeys(O,"MISSING"),supported=lambda:True,DPKG_STATUS=status), \
            patch.object(F["time"],"monotonic",side_effect=lambda:next(clock)):
        try:
            F["ensure"](tmp,1000,execute)
        except need as error:
            assert str(error)=="MEDIA_STAGE_FIXTURE_BUDGET"
        else:
            raise AssertionError("command rc=0 after wall time cannot report success")
    execute.assert_called_once()
print("LATE_COMMAND_ZERO_EXIT_REFUSED; NO_RETRY_OR_BUILD_ADVANCE")

# An unexpected state name must not overwrite or follow any existing path.
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    outside=root/"outside"
    outside.mkdir()
    saved=outside/"untouched"
    saved.write_text("not apt state")
    (root/"lists").symlink_to(outside, target_is_directory=True)
    try:
        F["apt_directories"](root)
    except need as error:
        assert str(error)=="MEDIA_STAGE_FIXTURE_APT_DIRECTORIES"
    else:
        raise AssertionError("Accepted stale directory symlink")
    assert saved.read_text()=="not apt state" and len(list(outside.iterdir()))==1
    assert not (root/"archives").exists()
print("ONLY_FRESH_APT_PARENTS_AND_PARTIALS; STALE_SYMLINK_REFUSED_NO_EXTERNAL_WRITE")
