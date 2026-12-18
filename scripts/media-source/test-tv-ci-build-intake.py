"""Exercise the standalone intake against real locked checkout files and synthetic receipts."""
import copy
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
T = runpy.run_path(str(HERE / "tv-ci-build-intake.py"))
D, J = T["DEP"], T["J"]
plan, compiler, overlap = T["read_plan"]()
ido = dict(run="111",attempt="1",source="a"*40)
checked = 0


def check(value, label):
    global checked
    if not value:
        raise AssertionError(label)
    checked += 1
    print("PASS",label)


def fake(phase, ordinal, why):
    report = D["fresh_report"](ido)
    report.update(phase=phase,ordinal=ordinal,status="INCOMPLETE",reason=why,overlap=overlap)
    for name, row in report["counts"].items():
        if name == phase:
            row.update(state="INCOMPLETE",verified=ordinal-1,publisher=ordinal-1)
            break
        row.update(state="VERIFIED",verified=row["expected"],publisher=row["expected"])
    return report


def handoff(data, identity=ido):
    raw = data if isinstance(data,bytes) else json.dumps(data).encode("ascii")
    return T["handoff"](raw,plan=plan,compiler=compiler,overlap=overlap,identity=identity)


def refused(body, expected, label, *, identity=ido):
    try:
        handoff(body,identity)
    except ValueError as error:
        check(str(error)==expected,label)
    else:
        raise AssertionError(label)


real = T["verify_checkout"](T["ROOT"],plan)
check(not real["failures"] and real["verified"]["allowlist"]==len(J["CHECKOUT"]), "REAL_LOCKED_PUBLISHER_CHECKOUT")
check(overlap==114 and {p:len(plan[p]) for p in T["ORDER"]}==D["COUNTS"], "SAME_PRODUCTION_GRAPH")
policy = T["version_pins"]()
check(len(policy["gradle"]["sha256"])==64 and len(policy["jbr"]["sha512"])==128
      and "ANDROID" in policy["other_not_run"] and len(policy["derived"])==3,"TOOLCHAIN_NOT_PROMOTED")

in_compiler={r.sha256 for r in plan["COMPILER"]}
maven={r.sha256:r for r in plan["MAVEN"]}
n, original = next((i, r) for i, r in enumerate(plan["COMPILER"],1)
                   if r.address not in J["COORD_FOR_URL"] and r.sha256 in maven and
                   r.address == maven[r.sha256].address)
row = fake("COMPILER",n,"HTTP_429_RETRY_AFTER_PRESENT")
parsed = handoff(row)
match = maven[original.sha256]
check(parsed["source"]==original.address and parsed["bytes"]==match.exact
      and parsed["sha256"]==original.sha256 and parsed["repo_path"] is None
      and parsed["maven_layout"]=="m2/"+match.checkout,"COMPILER_GETS_EXACT_HANDOFF_BUT_NO_UNSUPPORTED_CHECKOUT")
n, original = next((i,r) for i,r in enumerate(plan["MAVEN"],1)
                    if r.checkout not in J["CHECKOUT"] and r.sha256 not in in_compiler)
parsed = handoff(fake("MAVEN",n,"PUBLISHER_INPUT_MISSING"))
check((parsed["repo_path"], parsed["source"], parsed["sha256"], parsed["bytes"])==
     ("m2/"+original.checkout,original.address,original.sha256,original.exact),"PINNED_MAVEN_PATH")
n, original = next((i,r) for i,r in enumerate(plan["MEDIA_METADATA"],1))
parsed = handoff(fake("MEDIA_METADATA",n,"HTTP_429_NO_RETRY_AFTER"))
check(parsed["sha256"]==original.sha256 and parsed["bytes"] is None and parsed["repo_path"] is None,
      "NO_GUESSED_MEDIA_METADATA_SIZE_OR_PATH")
n = next(i for i,r in enumerate(plan["COMPILER"],1) if r.address == J["CENTRAL"]+J["OKHTTP_COORD"])
refused(fake("COMPILER",n,"HTTP_429_NO_RETRY_AFTER"),"PUBLISHER_BLOCK_CONTRADICTS_CHECKOUT","OKHTTP_NOT_FETCHED")
n = next(i for i,r in enumerate(plan["MAVEN"],1) if r.checkout not in J["CHECKOUT"] and r.sha256 in in_compiler)
refused(fake("MAVEN",n,"HTTP_429_NO_RETRY_AFTER"),"PUBLISHER_BLOCK_CONTRADICTS_SAME_JOB_SEED","SAME_JOB_ALIAS_NOT_FETCHED")
refused(row,"RECEIPT_IDENTITY_OR_SCOPE","WRONG_SOURCE_OR_RUN",identity={**ido,"source":"b"*40})
bad=copy.deepcopy(row);bad["counts"]["COMPILER"]["verified"]=1
refused(bad,"RECEIPT_CAUSAL_COUNTS","INCONSISTENT_ORDINAL")
bad=copy.deepcopy(row);bad["counts"]["MAVEN"]["state"]="VERIFIED"
refused(bad,"RECEIPT_CAUSAL_COUNTS","FUTURE_PHASE_NOT_WITNESSED")
bad=copy.deepcopy(row);bad["reason"]=["HTTP_429_RETRY_AFTER_PRESENT"]
refused(bad,"NO_ELIGIBLE_PUBLISHER_BLOCK","WRONG_REASON_TYPE")
bad=copy.deepcopy(row);bad["reason"]="ORIGIN_REDIRECT_REFUSED"
refused(bad,"NO_ELIGIBLE_PUBLISHER_BLOCK","NO_UPLOAD_HINT_ON_UNVERIFIED_REDIRECT")
bad=copy.deepcopy(row);bad["android"]="VERIFIED"
refused(bad,"RECEIPT_IDENTITY_OR_SCOPE","NO_FAKE_ANDROID")
raw=json.dumps(row).encode("ascii")
refused(raw[:-1]+b',"ordinal":2}',"DUPLICATE_RECEIPT_KEY","DUPLICATE_KEYS")
refused(b" "*8193,"RECEIPT_SIZE","EXTRA_LARGE_RECEIPT")

with TemporaryDirectory(prefix="tv593-intake-test-") as tmp:
    root=Path(tmp).resolve()
    source=T["ROOT"]
    coords=[e.checkout for e in plan["MAVEN"] if os.path.lexists(source/"m2"/e.checkout)]
    for coord in coords:
        src=source/"m2"/coord
        dest=root/"m2"/coord
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src,dest)
    model=root/"m2"/J["OKHTTP_COORD"]
    for name in J["OKHTTP_RIGHTS"]:
        shutil.copyfile((source/"m2"/J["OKHTTP_COORD"]).parent/name,model.parent/name)
    def fails():
        return T["verify_checkout"](root,plan)["failures"]
    check(not fails(),"CLEAN_PRIVATE_COPY")
    notice=model.parent/"NOTICE"
    old=notice.read_bytes()
    notice.write_bytes(bytes([old[0]^1])+old[1:])
    check([(f["path"],f["reason"]) for f in fails()]==
          [("m2/"+J["OKHTTP_COORD"],"OKHTTP_CHECKOUT_NOTICE_REFUSED")],"SAME_SIZE_NOTICE_REJECTED")
    notice.write_bytes(old)
    jar=model.read_bytes();model.unlink()
    check([(f["path"],f["reason"]) for f in fails()]==
          [("m2/"+J["OKHTTP_COORD"],"JUPNP_CHECKOUT_REQUIRED")],"MISSING_MANDATORY_BINARY")
    model.symlink_to(source/"m2"/J["OKHTTP_COORD"])
    check([(f["path"],f["reason"]) for f in fails()]==
          [("m2/"+J["OKHTTP_COORD"],"JUPNP_CHECKOUT_PATH_REFUSED")],"VALID_BYTES_THROUGH_SYMLINK_REJECTED")
    model.unlink();model.write_bytes(jar[:-1]+bytes([jar[-1]^1]))
    check([(f["path"],f["reason"]) for f in fails()]==
          [("m2/"+J["OKHTTP_COORD"],"JUPNP_CHECKOUT_SHA256_MISMATCH")],"SAME_SIZE_BINARY_WRONG_HASH")
    model.write_bytes(jar)
    generic=next(c for c in coords if c not in J["CHECKOUT"])
    file=root/"m2"/generic
    file.write_bytes(file.read_bytes()[:-1])
    check([(f["path"],f["reason"]) for f in fails()]==
          [("m2/"+generic,"CHECKOUT_SIZE_MISMATCH")],"GENERIC_LAYOUT_CHECKS_SIZE")

repo=T["ROOT"]
head_id="a"*40
calls=[
    ("/usr/bin/git","-C",repo,"rev-parse","--show-toplevel"),
    ("/usr/bin/git","-C",repo,"rev-parse","--verify","HEAD"),
    ("/usr/bin/git","-C",repo,"diff","--no-ext-diff","--quiet",head_id,"--","scripts/media-source",
     "gradle/libs.versions.toml","scripts/fingmi593-public-bootstrap.sha256","scripts/mpv-surface-probe/native-av-cohort.py"),
]
with patch.object(subprocess,"check_output", side_effect=(str(repo)+"\n",head_id+"\n","")) as git:
    check(T["clean_head"](repo)==head_id and [c.args[0] for c in git.call_args_list]==calls,
          "CURRENT_COMMIT_AND_EXACT_SCOPE")
with patch.object(subprocess,"check_output", side_effect=(str(repo),head_id,subprocess.CalledProcessError(1,calls[2]))):
    try:
        T["clean_head"](repo)
    except subprocess.CalledProcessError:
        check(True,"DIRTY_LOCK_NOT_ASSIGNED_TO_OFFICIAL_HEAD")
    else:
        raise AssertionError("DIRTY_LOCK_ACCEPTED")
with patch.object(subprocess,"check_output", return_value=str(repo.parent)):
    try:
        T["clean_head"](repo)
    except ValueError as error:
        check(str(error)=="EXPECTED_GIT_CHECKOUT","PARENT_WORKSPACE_NOT_ACTUAL_CHECKOUT")
    else:
        raise AssertionError("WRONG_CHECKOUT_ACCEPTED")

print(f"TV593_DEPENDENCY_BUILD_INTAKE {checked}/{checked}; REAL LOCAL LOCKED BYTES; NO NETWORK OR BUILD")
