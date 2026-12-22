"""Exercise the reviewed publisher inputs through the real loaders; no JAR execution."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import runpy
import shutil
import socket
import subprocess
import tempfile
import urllib.request

S = Path(__file__).resolve().parent
BASE = S.parents[1]
P = runpy.run_path(str(S / "tv-preflight.py"))
M = runpy.run_path(str(S / "tv-maven.py"))
D = runpy.run_path(str(S / "tv-ci-dependencies.py"))
V = runpy.run_path(str(S / "tv-jupnp-checkout.py"))
PLAN, _, _ = D["load_plan"]()
MAVEN = M["parse"](M["read"](S / "assemble-maven.lock", M["LOCK"]))
COMPILER = P["plan"]()
RIGHTS = {
    V["ISTACK_COORD"]: (V["ISTACK_RIGHTS"], "ISTACK_CHECKOUT_NOTICE_REFUSED"),
    V["GUAVA_COORD"]: (V["GUAVA_RIGHTS"], "GUAVA_CHECKOUT_NOTICE_REFUSED"),
    V["OKHTTP_COORD"]: (V["OKHTTP_RIGHTS"], "OKHTTP_CHECKOUT_NOTICE_REFUSED"),
    V["DOH_COORD"]: (V["DOH_RIGHTS"], "DOH_CHECKOUT_NOTICE_REFUSED"),
    **{coord: (notices, "JAXB_CHECKOUT_NOTICE_REFUSED") for coord, notices in V["JAXB_RIGHTS"].items()},
}
# Gson is uploaded by the owner and must use the same locked checkout route
# for compiler, dependency-only and Maven assembly, never a network fallback.
assert V["GSON_COORD"] in V["CHECKOUT"]
assert V["GSON_COORD"] not in V["MAVEN_ONLY"]


def denied(*_a, **_kw):
    raise AssertionError("Unexpected live network or process invocation")


def verify(coord, where, variant, work):
    name, size, pin = V["CHECKOUT"][coord]
    url = V["CENTRAL"] + coord
    row = MAVEN[coord]
    compiler = [(p, n, u, c) for p, n, u, c in COMPILER if u == url]
    assert row == (pin, size, "central")
    compiler_required = coord not in V["MAVEN_ONLY"]
    assert len(compiler) == int(compiler_required)
    if compiler_required:
        assert compiler[0][:2] == (pin, name)
    source = BASE / "m2" / coord
    root = work / "checkout"
    local = root / "m2" / coord
    local.parent.mkdir(parents=True)
    if variant in ("good", "lock", "notice_missing", "notice_sha", "notice_link"):
        shutil.copyfile(source, local)
    elif variant == "sha":
        data = bytearray(source.read_bytes())
        data[-1] ^= 0x01
        local.write_bytes(data)
    elif variant == "size":
        local.write_bytes(b"wrong length")
    elif variant == "link":
        local.symlink_to(source)
    else:
        assert variant == "missing"
    approved, rights_error = RIGHTS.get(coord, ({}, None))
    for notice in approved:
        shutil.copyfile(source.parent / notice, local.parent / notice)
    if variant.startswith("notice_"):
        assert approved and variant in ("notice_missing", "notice_sha", "notice_link")
        notice = local.parent / "THIRD-PARTY.md"
        if variant == "notice_missing":
            notice.unlink()
        elif variant == "notice_sha":
            body = notice.read_bytes()
            notice.write_bytes(body[:-1] + bytes((body[-1] ^ 1,)))
        else:
            notice.unlink()
            notice.symlink_to(source.parent / notice.name)
    seed = work / "seed"
    seed_file = seed / coord
    # An unrelated exact seed must not bypass the approved checkout paths.
    seed_file.parent.mkdir(parents=True)
    shutil.copyfile(source, seed_file)
    calls = []
    outcomes = {k: "JUPNP_CHECKOUT_" + v for k, v in (
        ("missing", "REQUIRED"), ("sha", "SHA256_MISMATCH"), ("size", "SIZE_MISMATCH"),
        ("link", "PATH_REFUSED"))}
    outcomes["lock"] = "JUPNP_LOCK_FINGERPRINT_MISMATCH"
    if variant.startswith("notice_"):
        outcomes[variant] = rights_error
    slot = row if variant != "lock" else ("0" * 64, row[1], row[2])
    pins = compiler if variant != "lock" or not compiler else [("0" * 64, *compiler[0][1:])]
    if where == "compiler":
        f = P["stage"]
        g = f.__globals__
        kwargs = {"TV": {**g["TV"], "REPO": root}, "plan": lambda: pins,
                  "build_opener": lambda *_: SimpleNamespace(open=denied)}

        def run():
            f(work / "compiler")
            assert (work / "compiler" / name).read_bytes() == source.read_bytes()

    elif where == "assemble":
        f = M["layout"]
        g = f.__globals__
        kwargs = {"ROOT": root}

        def run():
            f(seed, work / "assembled", {coord: slot}, fetch=True)
            assert (work / "assembled" / coord).read_bytes() == source.read_bytes()

    else:
        f = D["verify"]
        g = f.__globals__
        kwargs = {}

        def run():
            a, b = [[x for x in PLAN[role] if x.address == url] for role in ("COMPILER", "MAVEN")]
            if variant == "lock":
                if compiler_required:
                    a = [D["Entry"](url, "0" * 64, 1 << 22)]
                else:
                    b = [D["Entry"](url, "0" * 64, size, size, coord)]
            plan = dict(COMPILER=a, MAVEN=b, MEDIA_METADATA=[])
            report = D["fresh_report"]()
            report["counts"]["COMPILER"]["expected"] = int(compiler_required)
            report["counts"]["MAVEN"]["expected"] = 1
            report["counts"]["MEDIA_METADATA"]["expected"] = 0
            if not f(plan, root, denied, report):
                raise ValueError(report["reason"])
            assert report["counts"]["COMPILER"]["checkout"] == int(compiler_required)
            assert report["counts"]["MAVEN"]["seed"] == int(compiler_required)
            assert report["counts"]["MAVEN"]["checkout"] == int(not compiler_required)
            assert sum(x["publisher"] for x in report["counts"].values()) == 0
            assert report["apk"] == report["android"] == "NOT_RUN"

    original = g["JUPNP"]["read_checkout"]

    def checked(*args, **kw):
        calls.append(kw.get("coordinate"))
        return original(*args, **kw)

    with patch.dict(g, kwargs), patch.dict(g["JUPNP"], read_checkout=checked):
        try:
            run()
        except ValueError as error:
            result = str(error)
        else:
            result = "LOCKED_CHECKOUT_OK"
    assert result == outcomes.get(variant, "LOCKED_CHECKOUT_OK"), (where, name, variant, result)
    assert calls == ([] if where == "dependency-only" and variant == "lock" else [coord]), calls
    assert not (work / "compiler").exists() or variant == "good"
    assert not (work / "assembled").exists() or variant == "good"
    print("OFFLINE_CHECKOUT_ONLY", name, where, variant, result, "PUBLISHER_REQUESTS", 0)


with patch.object(socket, "socket", denied), patch.object(socket, "create_connection", denied), \
     patch.object(subprocess, "Popen", denied), \
     patch.object(urllib.request, "build_opener", lambda *_: SimpleNamespace(open=denied)):
    for coord, (name, size, pin) in V["CHECKOUT"].items():
        source = BASE / "m2" / coord
        assert source.stat().st_size == size and hashlib.sha256(source.read_bytes()).hexdigest() == pin
        for where in (("dependency-only", "assemble") if coord in V["MAVEN_ONLY"]
                      else ("compiler", "dependency-only", "assemble")):
            notices = ("notice_missing", "notice_sha", "notice_link") if coord in RIGHTS else ()
            for variant in ("good", "missing", "size", "sha", "link", "lock", *notices):
                with tempfile.TemporaryDirectory(prefix="tv-checked-dependency-") as temp:
                    verify(coord, where, variant, Path(temp))
        for other in V["CHECKOUT"]:
            if other == coord:
                continue
            try:
                V["check_pin"](pin, size, coordinate=other)
            except V["Refused"] as error:
                assert str(error) == "JUPNP_LOCK_FINGERPRINT_MISMATCH"
            else:
                raise AssertionError("Cross-coordinate lock substitution accepted")
def refused(call, reason):
    try:
        call()
    except ValueError as error:
        assert str(error) == reason
    else:
        raise AssertionError("Invalid identity accepted: " + reason)


def wrong_compiler_identity(coord, work):
    name, _, pin = V["CHECKOUT"][coord]
    url = V["CENTRAL"] + coord
    bad = (("not-the-upstream-name.jar", url, "JUPNP_LOCK_NAME_MISMATCH"),
           (name, V["CENTRAL"] + "unused/" + name, "JUPNP_LOCK_ORIGIN_MISMATCH"))
    for n,u,reason in (() if coord in V["MAVEN_ONLY"] else bad):
        plan = lambda: [(pin, n, u, 1)]
        stage = P["stage"]
        kwargs = {"plan": plan, "build_opener": lambda *_: SimpleNamespace(open=denied)}
        with patch.dict(stage.__globals__, kwargs):
            refused(lambda: stage(work/"compiler"), reason)
        def fake_module(path):
            if Path(path).name == "tv-preflight.py":
                return {**P, "plan": plan}
            elif Path(path).name == "tv-maven.py":
                return M
            raise AssertionError(path)
        with patch.object(runpy, "run_path", side_effect=fake_module):
            refused(D["load_plan"], reason)
        assert not (work/"compiler").exists()
    for path,origin in (("unused/"+name,"central"),(coord,"google")):
        with patch.object(urllib.request, "build_opener", lambda *_: SimpleNamespace(open=denied)):
            refused(lambda: M["layout"](work/"seed",work/"assembled",
                                         {path:(pin,V["CHECKOUT"][coord][1],origin)},fetch=True),
                    "JUPNP_LOCK_ORIGIN_MISMATCH")
        assert not (work/"assembled").exists()


with patch.object(socket,"socket",denied), patch.object(subprocess,"Popen",denied):
    for coord in V["CHECKOUT"]:
        with tempfile.TemporaryDirectory(prefix="tv-dependency-identity-") as temp:
            wrong_compiler_identity(coord,Path(temp))
count = len(V["CHECKOUT"])
meta = len(V["MAVEN_ONLY"])
print(f"{(3*count-meta)*6} CHECKOUT LOADER CASES + {9*len(RIGHTS)} NOTICE REFUSALS; {count*(count-1)} CROSS-COORDINATE + "
      f"{6*(count-meta)+2*meta} LOCK ALIAS REFUSALS; ZERO NETWORK OR JAR EXECUTION")
