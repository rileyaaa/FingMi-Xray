"""Verify publisher-locked dependency bytes only. Never unpack, execute or publish an input."""
from dataclasses import dataclass
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COUNTS = dict(COMPILER=122, MAVEN=835, MEDIA_METADATA=17)
PUBLISHERS = {
    "dl.google.com": "/dl/android/maven2/",
    "repo.maven.apache.org": "/maven2/",
    "jitpack.io": "/",
}
SECONDS = 2400
CHUNK = 1 << 20
JUPNP = runpy.run_path(str(HERE / "tv-jupnp-checkout.py"))
OMITTED = ("JBR_GRADLE_DISTRIBUTIONS", "SDK_NDK_EMULATOR", "APT_MEDIA_TOOLS",
           "NATIVE_SOURCE_AND_DERIVED_INPUTS")


class Refused(ValueError):
    """Only fixed labels leave the checked download boundary."""


def need(ok, label):
    if not ok:
        raise Refused(label)


@dataclass(frozen=True)
class Entry:
    address: str
    sha256: str
    limit: int
    exact: int = 0
    checkout: str = ""


def check_entry(entry):
    parts = urlsplit(entry.address)
    need(parts.scheme == "https" and parts.netloc in PUBLISHERS and
         parts.path.startswith(PUBLISHERS[parts.netloc]) and not parts.query and not parts.fragment and
         re.fullmatch(r"/[A-Za-z0-9._+/-]+", parts.path) and
         all(part not in ("", ".", "..") for part in parts.path.split("/")[1:]), "ORIGIN_LOCK_REFUSED")
    need(re.fullmatch(r"[0-9a-f]{64}", entry.sha256) and
         type(entry.limit) is int and 1 <= entry.limit <= 128 << 20 and
         type(entry.exact) is int and 0 <= entry.exact <= entry.limit, "DIGEST_OR_SIZE_LOCK_REFUSED")


def load_plan():
    # Invoke the existing lock parsers, not any assembler, SDK installer or builder.
    pre = runpy.run_path(str(HERE / "tv-preflight.py"))
    m = runpy.run_path(str(HERE / "tv-maven.py"))
    assemble = m["A"]
    maven = m["parse"](m["read"](HERE / "assemble-maven.lock", m["LOCK"]))
    modules = assemble["read"](HERE / "app-media-modules.lock", assemble["MODS"]).decode("ascii")
    compiler_lock = pre["plan"]()
    try:
        for _, name, url, _ in compiler_lock:
            JUPNP["compiler_coordinate"](name, url)
        for coord, (_, _, origin) in maven.items():
            JUPNP["maven_coordinate"](coord, origin)
    except JUPNP["Refused"] as error:
        raise Refused(str(error)) from None
    plan = {
        "COMPILER": [Entry(url, pin, cap << 20) for pin, _, url, cap in compiler_lock],
        "MAVEN": [Entry(m["ORIGINS"][origin] + coord, pin, size, size, coord)
                  for coord, (pin, size, origin) in maven.items()],
        "MEDIA_METADATA": [Entry(url, pin, 2 << 20) for pin, _, url in
                           (row.split() for row in modules.splitlines())],
    }
    need({phase: len(entries) for phase, entries in plan.items()} == COUNTS, "LOCK_COUNTS_REFUSED")
    for body in plan.values():
        need(len({entry.address for entry in body}) == len(body), "DUPLICATE_LOCK_ADDRESS")
        for entry in body:
            check_entry(entry)
    observed_sizes = {}
    for row in plan["MAVEN"]:
        known = observed_sizes.setdefault(row.sha256, row.exact)
        need(row.exact == known, "SHARED_DIGEST_SIZE_CONFLICT")
    for coord in JUPNP["CHECKOUT"]:
        url = JUPNP["CENTRAL"] + coord
        compiler_rows = [row for row in plan["COMPILER"] if row.address == url]
        maven_rows = [row for row in plan["MAVEN"] if row.checkout == coord]
        need(len(compiler_rows) == int(coord not in JUPNP["MAVEN_ONLY"]) and
             len(maven_rows) == 1 and maven_rows[0].address == url, "JUPNP_LOCK_COORDINATE_MISMATCH")
        try:
            if compiler_rows:
                JUPNP["check_pin"](compiler_rows[0].sha256, coordinate=coord)
            JUPNP["check_pin"](maven_rows[0].sha256, maven_rows[0].exact, coordinate=coord)
        except JUPNP["Refused"] as error:
            raise Refused(str(error)) from None
    compiler = {row.sha256 for row in plan["COMPILER"]}
    overlap = sum(row.sha256 in compiler for row in plan["MAVEN"])
    need(overlap == 114, "COMPILER_MAVEN_INTERSECTION_CHANGED")
    return plan, pre["TV"]["NoRedirect"], overlap


def remaining(clock, deadline):
    seconds = deadline - clock()
    need(seconds >= 1, "DEPENDENCY_TIME_BUDGET")
    return min(seconds, 90)


def digest_verified(body, entry, clock, deadline, declared=None):
    count = 0
    digest = hashlib.sha256()
    while True:
        remaining(clock, deadline)
        data = body.read(min(CHUNK, entry.limit + 1 - count))
        remaining(clock, deadline)
        if not data:
            break
        count += len(data)
        need(count <= entry.limit, "BYTE_LIMIT")
        digest.update(data)
    need(count > 0 and (declared is None or declared == count) and
         (not entry.exact or entry.exact == count), "BYTE_COUNT_MISMATCH")
    need(digest.hexdigest() == entry.sha256, "SHA256_MISMATCH")
    return count


def reject_status(code, headers):
    if code == 429:
        suffix = "RETRY_AFTER_PRESENT" if headers is not None and headers.get("Retry-After") is not None else "NO_RETRY_AFTER"
        raise Refused("HTTP_429_" + suffix)
    if code in (404, 410):
        raise Refused("PUBLISHER_INPUT_MISSING")
    need(code == 200, "PUBLISHER_HTTP_ERROR")
    need(headers is None or headers.get("Retry-After") is None, "PUBLISHER_BACKOFF_HEADER")


def fetch(entry, open_https, clock, deadline):
    # No retry, cross-origin redirect, local proxy, or alternate publisher.
    try:
        with open_https(entry.address, timeout=remaining(clock, deadline)) as response:
            reject_status(response.status, response.headers)
            need(response.geturl() == entry.address, "ORIGIN_REDIRECT_REFUSED")
            lengths = response.headers.get_all("Content-Length", [])
            need(len(lengths) <= 1 and all(re.fullmatch(r"[0-9]{1,10}", n) for n in lengths), "BYTE_COUNT_HEADER_REFUSED")
            given = int(lengths[0]) if lengths else None
            need(given is None or 0 < given <= entry.limit, "BYTE_COUNT_HEADER_REFUSED")
            return digest_verified(response, entry, clock, deadline, given)
    except HTTPError as error:
        with error:
            reject_status(error.code, error.headers)
        raise Refused("PUBLISHER_HTTP_ERROR") from None
    except Refused:
        raise
    except TimeoutError:
        raise Refused("PUBLISHER_TRANSFER_TIMEOUT") from None
    except URLError as error:
        code = "PUBLISHER_TRANSFER_TIMEOUT" if isinstance(error.reason, TimeoutError) else "PUBLISHER_TRANSFER_UNAVAILABLE"
        raise Refused(code) from None
    except (HTTPException, OSError):
        raise Refused("PUBLISHER_TRANSFER_UNAVAILABLE") from None
    except ValueError:  # Existing NoRedirect refuses before opening a new URL.
        raise Refused("ORIGIN_REDIRECT_REFUSED") from None


def from_checkout(root, entry, clock, deadline):
    path = root / "m2" / entry.checkout
    if not os.path.lexists(path):
        return None
    try:
        need(path.resolve() == path and path.is_relative_to(root / "m2"), "CHECKOUT_SOURCE_REFUSED")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as current:
            info = os.fstat(current.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_size == entry.exact, "CHECKOUT_SIZE_MISMATCH")
            return digest_verified(current, entry, clock, deadline)
    except (OSError, RuntimeError):
        raise Refused("CHECKOUT_INPUT_UNREADABLE") from None


def fresh_report(identity=None):
    return dict(v=1, lane="dependency-only", identity=identity or {}, status="NOT_RUN",
                phase="LANE", ordinal=0, reason=None, android="NOT_RUN", apk="NOT_RUN",
                not_covered=list(OMITTED), overlap=None,
                counts={phase: dict(state="NOT_RUN", expected=count, verified=0, publisher=0, seed=0, checkout=0)
                        for phase, count in COUNTS.items()})


def verify(plan, root, open_https, report, *, clock=time.monotonic, seconds=SECONDS):
    # The bytes themselves are never installed or materialized as an artifact.
    # A hash already streamed and authenticated suffices for an exact-sized alias.
    need(tuple(plan) == tuple(COUNTS) and all(len(plan[p]) == report["counts"][p]["expected"] for p in COUNTS),
         "LOCK_COUNTS_REFUSED")
    deadline, verified = clock() + seconds, {}
    for phase in COUNTS:
        result = report["counts"][phase]
        report.update(phase=phase, ordinal=0)
        result["state"] = "STARTED"
        for i, entry in enumerate(plan[phase], 1):
            report["ordinal"] = i
            try:
                remaining(clock, deadline)
                method = "publisher"
                coord = (JUPNP["COORD_FOR_URL"].get(entry.address) if phase == "COMPILER"
                         else JUPNP["maven_coordinate"](entry.checkout or "", "central") if phase == "MAVEN"
                         else None)
                if coord is not None:
                    need(entry.address == JUPNP["CENTRAL"] + coord, "JUPNP_LOCK_COORDINATE_MISMATCH")
                    JUPNP["check_pin"](entry.sha256, entry.exact or None, coordinate=coord)
                if phase == "MAVEN" and entry.sha256 in verified:
                    size = verified[entry.sha256]
                    need(size == entry.exact, "SAME_JOB_SEED_SIZE_MISMATCH")
                    method = "seed"
                elif coord is not None:
                    size = len(JUPNP["read_checkout"](root, entry.sha256, entry.exact or None, coordinate=coord))
                    remaining(clock, deadline)
                    method = "checkout"
                else:
                    size = from_checkout(root, entry, clock, deadline) if phase == "MAVEN" else None
                    if size is None:
                        size = fetch(entry, open_https, clock, deadline)
                    else:
                        method = "checkout"
                # Keep only the compiler hashes as the same-job reuse set.
                if phase == "COMPILER":
                    verified[entry.sha256] = size
            except (Refused, JUPNP["Refused"]) as error:
                result["state"] = "INCOMPLETE"
                report.update(status="INCOMPLETE", reason=str(error))
                return False
            result[method] += 1
            result["verified"] += 1
        result["state"] = "VERIFIED"
    report.update(status="CHECKED_LOCKS_ONLY", phase="COMPLETE", ordinal=0)
    return True


def hosted_identity(env):
    rules = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "push",
             "GITHUB_REPOSITORY": "rileyaaa/FingMi-Xray", "GITHUB_REPOSITORY_ID": "1350293419",
             "GITHUB_REF": "refs/heads/FingMi-Xray_5.9.3-clean", "RUNNER_ENVIRONMENT": "github-hosted",
             "RUNNER_OS": "Linux", "GITHUB_JOB": "android-test"}
    need(all(env.get(key) == val for key, val in rules.items()), "HOSTED_LANE_REQUIRED")
    identity = {label: env.get(key, "") for label, key in (("run", "GITHUB_RUN_ID"),
                ("attempt", "GITHUB_RUN_ATTEMPT"), ("source", "GITHUB_SHA"))}
    need(re.fullmatch(r"[1-9][0-9]{0,19}", identity["run"]) and
         re.fullmatch(r"[1-9][0-9]{0,5}", identity["attempt"]) and
         re.fullmatch(r"[a-f0-9]{40}", identity["source"]), "HOSTED_IDENTITY_REQUIRED")
    return identity


def main():
    report = fresh_report()
    success = False
    try:
        need(len(sys.argv) == 1, "NO_UNVERIFIED_ARGUMENTS")
        identity = hosted_identity(os.environ)
        report["identity"] = identity
        lanes = runpy.run_path(str(HERE / "tv-ci-lane.py"))
        need(lanes["select_mode"](ROOT) == lanes["DEPENDENCY_MODE"], "DEPENDENCY_MODE_REQUIRED")
        head = subprocess.check_output(("/usr/bin/git", "-C", ROOT, "rev-parse", "--verify", "HEAD"),
                                       text=True, stderr=subprocess.DEVNULL, timeout=10).strip()
        need(head == identity["source"], "CI_SOURCE_MISMATCH")
        need(not os.environ.get("FINGMI_CENTRAL_LIMIT"), "DECLARED_BACKOFF_ACTIVE")
        report["phase"] = "LOCKS"
        plan, redirects, overlap = load_plan()
        report["overlap"] = overlap
        success = verify(plan, ROOT, build_opener(ProxyHandler({}), redirects()).open, report)
    except Refused as error:
        report["reason"] = str(error)
    except (OSError, ValueError, subprocess.SubprocessError):
        report["reason"] = "PREREQUISITE_OR_LOCK_VALIDATION_FAILED"
    print("TV593_DEPENDENCY_RECEIPT", json.dumps(report, sort_keys=True, ensure_ascii=True, separators=(",", ":")), flush=True)
    return 0 if success else 2


if __name__ == "__main__":
    raise SystemExit(main())
