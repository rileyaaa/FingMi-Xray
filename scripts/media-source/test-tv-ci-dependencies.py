"""Offline verifier tests: real lock parsers and transport fixtures, never a publisher call."""
from email.message import Message
import hashlib
from io import BytesIO
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
from urllib.error import HTTPError, URLError
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
T = runpy.run_path(str(HERE / "tv-ci-dependencies.py"))
L = runpy.run_path(str(HERE / "tv-ci-lane.py"))
PLAN, _, OVERLAP = T["load_plan"]()
PHASES = tuple(T["COUNTS"])
assert OVERLAP == 114


def h(data):
    return hashlib.sha256(data).hexdigest()


class Reply(BytesIO):
    def __init__(self, data, address, *, status=200, length=None, backoff=None):
        super().__init__(data)
        self.address = address
        self.status = status
        self.headers = Message()
        if length is not None:
            self.headers["Content-Length"] = str(length)
        if backoff is not None:
            self.headers["Retry-After"] = backoff

    def geturl(self):
        return self.address


def blocked(*_args, **_kw):
    raise AssertionError("Fixture tried a real socket or a subprocess")


def small(transfer, entry_override=None, seconds=30):
    bodies = (b"synthetic compiler", b"synthetic Maven", b"synthetic Maven extension metadata")
    urls = tuple("https://repo.maven.apache.org/maven2/fake/" + phase for phase in PHASES)
    entries = [T["Entry"](url, h(data), len(data), len(data), "fixture/maven" if i == 1 else "")
               for i, (url, data) in enumerate(zip(urls, bodies))]
    if entry_override:
        entries[1] = entry_override(entries[1])
    plan = {phase: [entry] for phase, entry in zip(PHASES, entries)}
    out = T["fresh_report"]()
    for row in out["counts"].values():
        row["expected"] = 1
    trace = []
    def opened(url, *, timeout):
        assert 1 <= timeout <= 90
        trace.append(url)
        return transfer(url, bodies[urls.index(url)], trace)
    with tempfile.TemporaryDirectory() as td:
        T["verify"](plan, Path(td), opened, out, clock=lambda: 4, seconds=seconds)
    return out, trace


def fault(which, ordinal=1):
    def fault_open(address, data, trace):
        if len(trace) != ordinal:
            return Reply(data, address, length=len(data))
        if which in ("429_NONE", "429_PRESENT", "ABSENT"):
            heads = Message()
            if which == "429_PRESENT":
                heads["Retry-After"] = "SYNTHETIC-NOT-A-LOG-FIELD"
            raise HTTPError(address, 404 if which == "ABSENT" else 429, "UNSAFE-DETAIL", heads, BytesIO(b"opaque"))
        if which == "TIMEOUT":
            raise TimeoutError
        if which == "NETWORK":
            raise URLError("opaque")
        if which == "SIZE":
            return Reply(data[:-1], address)
        if which == "DIGEST":
            return Reply(b"x" * len(data), address, length=len(data))
        if which == "REDIRECT":
            return Reply(data, "https://example.invalid/unapproved", length=len(data))
        if which == "HEADER":
            return Reply(data, address, length=len(data), backoff="SYNTHETIC-NOT-A-LOG-FIELD")
        return Reply(data, address, length=len(data))
    return fault_open


def markers():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / ".ac").mkdir()
        f = root / ".ac/fingmi593-tv-test"
        run = b"run=20261215t131415z-01\n"
        cases = {
            b"mode=full\n": "full",
            b"mode=synthetic-media\n": "synthetic-media",
            b"mode=synthetic-media\n" + run: "synthetic-media",
            b"mode=dependency-only\n" + run: "dependency-only",
            b"mode=dependency-only\n": None,
            b"mode=full\n" + run: None,
            b"mode=bad\n" + run: None,
            b"mode=dependency-only \n" + run: None,
            b" mode=dependency-only\n" + run: None,
            b"mode=dependency-only\r\n" + run: None,
            b"mode=dependency-only\n" + run + b"\n": None,
            b"mode=dependency-only\nrun=20260231t131415z-01\n": None,
            b"mode=dependency-only\nrun=20261215t131415z-00\n": None,
            b"mode=dependency-only\nrun=$(echo a)\n": None,
            b"mode=dependency-only\nrun=\xff\n": None,
        }
        for data, want in cases.items():
            f.write_bytes(data)
            try:
                got = L["select_mode"](root)
            except ValueError:
                got = None
            assert got == want, (data, got, want)
        f.rename(root / "other")
        f.symlink_to(root / "other")
        try:
            L["select_mode"](root)
        except ValueError:
            pass
        else:
            raise AssertionError("resolved a symlink marker")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "nested").mkdir()
        (root / "nested/fingmi593-tv-test").write_bytes(b"mode=full\n")
        (root / ".ac").symlink_to(root / "nested", target_is_directory=True)
        try:
            L["select_mode"](root)
        except ValueError:
            pass
        else:
            raise AssertionError("resolved symlink marker parent")
    print("MARKER_EXACT_AND_FAIL_CLOSED", len(cases) + 2)


def local_corpus(root, compiler, maven, modules):
    pre = runpy.run_path(str(HERE / "tv-preflight.py"))
    mod_rows = (HERE / "app-media-modules.lock").read_text("ascii").splitlines()
    available = {row[2]: compiler / row[1] for row in pre["plan"]()}
    available.update({row.address: maven / row.checkout for row in PLAN["MAVEN"] if row.address not in available})
    for line in mod_rows:
        _, name, addr = line.split()
        available[addr] = modules / (name + "-1.11.1.module")
    report = T["fresh_report"]()
    report["overlap"] = OVERLAP
    trace = []
    def opened(url, *, timeout):
        assert 1 <= timeout <= 90
        trace.append(url)
        f = available[url]
        reply = f.open("rb")
        reply.status = 200
        reply.headers = Message()
        reply.headers["Content-Length"] = str(f.stat().st_size)
        reply.geturl = lambda: url
        return reply
    assert T["verify"](PLAN, root, opened, report), report
    assert [row["verified"] for row in report["counts"].values()] == [122,835,17]
    assert report["counts"]["MAVEN"]["seed"] == 114
    assert len(trace) == len(set(trace)) == sum(row["publisher"] for row in report["counts"].values())
    assert report["android"] == report["apk"] == "NOT_RUN"
    print("COMPLETE_REAL_LOCAL_LOCKED_CORPUS", report["counts"], "UNIQUE_TRANSPORT_FIXTURES", len(trace))
    print("COVERAGE_BOUNDARY", report["not_covered"])


if __name__ == "__main__":
    assert len(sys.argv) in (1,5)
    with patch.object(socket,"socket",blocked), patch.object(socket,"create_connection",blocked), \
         patch.object(subprocess,"Popen",blocked):
        markers()
        for case, reason in dict(ABSENT="PUBLISHER_INPUT_MISSING", SIZE="BYTE_COUNT_MISMATCH",
          DIGEST="SHA256_MISMATCH", **{"429_NONE":"HTTP_429_NO_RETRY_AFTER",
          "429_PRESENT":"HTTP_429_RETRY_AFTER_PRESENT"}, TIMEOUT="PUBLISHER_TRANSFER_TIMEOUT",
          NETWORK="PUBLISHER_TRANSFER_UNAVAILABLE", REDIRECT="ORIGIN_REDIRECT_REFUSED",
          HEADER="PUBLISHER_BACKOFF_HEADER").items():
            out, trace = small(fault(case))
            assert out["reason"] == reason and out["status"] == "INCOMPLETE" and len(trace) == 1, (out,trace)
            assert all(row["verified"] == 0 for row in out["counts"].values())
            assert not any(word in str(out) for word in ("https:", "opaque", "UNSAFE-DETAIL", "NOT-A-LOG-FIELD"))
            print("FAIL_CLOSED",case,reason,"REQUESTS",len(trace))
        for faulty_phase, ordinal, case, expect_states in (
            ("MAVEN",2,"429_NONE",("VERIFIED","INCOMPLETE","NOT_RUN")),
            ("MEDIA_METADATA",3,"DIGEST",("VERIFIED","VERIFIED","INCOMPLETE")),
        ):
            out, trace = small(fault(case,ordinal))
            assert out["phase"] == faulty_phase and out["status"] == "INCOMPLETE"
            assert tuple(row["state"] for row in out["counts"].values()) == expect_states
            assert len(trace) == ordinal and out["android"] == out["apk"] == "NOT_RUN"
            print("PARTIAL_STAGE_RECEIPT",faulty_phase,out["reason"],*expect_states,"REQUESTS",len(trace))
        def wrong_seed(entry):
            return T["Entry"](entry.address, h(b"synthetic compiler"),entry.limit,entry.exact,entry.checkout)
        out, trace = small(fault("NONE"), entry_override=wrong_seed)
        assert out["phase"] == "MAVEN" and out["reason"] == "SAME_JOB_SEED_SIZE_MISMATCH" and len(trace) == 1
        print("FAIL_CLOSED","SHARED_DIGEST_WRONG_SIZE","REQUESTS",len(trace))
        out, trace = small(fault("NONE"), seconds=0)
        assert out["reason"] == "DEPENDENCY_TIME_BUDGET" and not trace
        print("FAIL_CLOSED","DEADLINE_BEFORE_PRECHECK","REQUESTS",len(trace))
        out, trace = small(fault("NONE"))
        assert out["status"] == "CHECKED_LOCKS_ONLY" and len(trace) == 3
        print("PHASES_SEQ",*PHASES,"FIXTURE_REQUESTS",len(trace),"NO_ANDROID")
        if len(sys.argv) == 5:
            local_corpus(*(Path(x).resolve() for x in sys.argv[1:]))
    print("ALL_CHECKS_OFFLINE_NO_SOCKET_OR_PROCESS")
