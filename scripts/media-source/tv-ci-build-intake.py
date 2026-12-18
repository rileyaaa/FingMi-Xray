"""Offline intake check for the locked 593 TV build. No fetch, build, signing or upload."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEP = runpy.run_path(str(HERE / "tv-ci-dependencies.py"))
PRE = runpy.run_path(str(HERE / "tv-preflight.py"))
APK = runpy.run_path(str(HERE / "tv-test-apk.py"))
J = DEP["JUPNP"]
ORDER = tuple(DEP["COUNTS"])
BLOCKED = frozenset({
    "HTTP_429_RETRY_AFTER_PRESENT", "HTTP_429_NO_RETRY_AFTER",
    "PUBLISHER_INPUT_MISSING", "PUBLISHER_BACKOFF_HEADER",
})


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def exact_json(raw):
    def pairs(items):
        out = {}
        for key, value in items:
            require(key not in out, "DUPLICATE_RECEIPT_KEY")
            out[key] = value
        return out
    require(isinstance(raw, bytes) and 0 < len(raw) <= 8192, "RECEIPT_SIZE")
    return json.loads(raw.decode("ascii"), object_pairs_hook=pairs)


def read_plan():
    plan, _, overlap = DEP["load_plan"]()
    maven = APK["inventory"]()  # Requires the independent assemble SHA256SUMS digest too.
    require([(row.checkout, row.sha256, row.exact, row.address) for row in plan["MAVEN"]] ==
            [(path, pin, size, APK["M"]["ORIGINS"][origin]+path) for path,(pin,size,origin) in maven.items()],
            "ASSEMBLY_PLAN_MISMATCH")
    compiler = PRE["plan"]()
    require([(p, u) for p, _, u, _ in compiler] ==
            [(row.sha256,row.address) for row in plan["COMPILER"]], "COMPILER_PLAN_MISMATCH")
    return plan, compiler, overlap


def verify_checkout(root, plan):
    """Check precisely the files the production preflight or Maven intake will read."""
    require(root == root.resolve(strict=True) and root.is_dir(), "CHECKOUT_ROOT")
    owned = J["CHECKOUT"]
    verified = dict(allowlist=0, maven_only=0, bytes=0)
    failed = []
    for entry in plan["MAVEN"]:
        rel = "m2/" + entry.checkout
        mandatory = entry.checkout in owned
        if not mandatory and not os.path.lexists(root / rel):
            continue
        try:
            if mandatory:
                data = J["read_checkout"](root, entry.sha256, entry.exact, coordinate=entry.checkout)
                count = len(data)
            else:
                now = time.monotonic
                count = DEP["from_checkout"](root, entry, now, now() + 15)
            require(count == entry.exact, "CHECKOUT_SIZE_MISMATCH")
        except (DEP["Refused"], J["Refused"], ValueError, OSError, RuntimeError) as exc:
            code = str(exc)
            if not re.fullmatch(r"(?:JUPNP|OKHTTP|CHECKOUT|DEPENDENCY|SHA256|BYTE)_[A-Z0-9_]{1,48}", code):
                code = "CHECKOUT_INPUT_REFUSED"
            failed.append(dict(path=rel, reason=code, source=entry.address, bytes=entry.exact, sha256=entry.sha256))
        else:
            verified["allowlist" if mandatory else "maven_only"] += 1
            verified["bytes"] += count
    return dict(verified=verified, failures=failed)


def maven_match(entry, plan):
    hits = [m for m in plan["MAVEN"] if (m.address, m.sha256) == (entry.address, entry.sha256)]
    require(len(hits) <= 1, "AMBIGUOUS_LOCK_MATCH")
    return hits[0] if hits else None


def handoff(raw, *, plan, compiler, overlap, identity):
    """Resolve a confirmed run's ordinal against unchanged locks; never fetch or suggest an upload."""
    row = exact_json(raw)
    cause = DEP["fresh_report"](identity)
    require(type(row) is dict and row.keys() == cause.keys(), "RECEIPT_SCHEMA")
    require(type(row["v"]) is int and row["v"] == 1 and row["lane"] == "dependency-only" and
            row["identity"] == identity and row["not_covered"] == cause["not_covered"] and row["overlap"] == overlap and
            row["android"] == row["apk"] == "NOT_RUN", "RECEIPT_IDENTITY_OR_SCOPE")
    phase, ordinal, reason = row["phase"], row["ordinal"], row["reason"]
    require(row["status"] == "INCOMPLETE" and phase in ORDER and type(reason) is str and reason in BLOCKED and
            type(ordinal) is int and 1 <= ordinal <= len(plan[phase]), "NO_ELIGIBLE_PUBLISHER_BLOCK")
    require(type(row["counts"]) is dict and set(row["counts"]) == set(ORDER), "RECEIPT_COUNTS")
    for i, name in enumerate(ORDER):
        count = row["counts"][name]
        expected = DEP["COUNTS"][name]
        boundary = ORDER.index(phase)
        state, seen = (("VERIFIED", expected) if i < boundary else
                       ("INCOMPLETE", ordinal - 1) if i == boundary else ("NOT_RUN", 0))
        require(type(count) is dict and count.keys() == cause["counts"][name].keys() and
                count["state"] == state and all(type(count[k]) is int and 0 <= count[k] <= expected
                                              for k in ("expected","verified","checkout","publisher","seed")) and
                count["expected"] == expected and count["verified"] == seen and
                count["publisher"] + count["checkout"] + count["seed"] == seen, "RECEIPT_CAUSAL_COUNTS")
    entry = plan[phase][ordinal - 1]
    match = maven_match(entry, plan)
    file_name = (compiler[ordinal - 1][1] if phase == "COMPILER" else urlsplit(entry.address).path.rsplit("/", 1)[-1])
    dest = match.checkout if match else None
    if dest in J["CHECKOUT"]:
        # These coordinates are never fetched by the actual dependency-only lane.
        raise ValueError("PUBLISHER_BLOCK_CONTRADICTS_CHECKOUT")
    if phase == "MAVEN":
        require(not any(c.sha256 == entry.sha256 for c in plan["COMPILER"]), "PUBLISHER_BLOCK_CONTRADICTS_SAME_JOB_SEED")
    return dict(
        phase=phase, ordinal=ordinal, reason=reason, source=entry.address, file=file_name,
        bytes=entry.exact or (match.exact if match else None), sha256=entry.sha256,
        repo_path=("m2/" + dest) if dest and phase=="MAVEN" else None,
        maven_layout=("m2/" + dest) if dest else None,
        handling="PRIVATE_REVIEW_ONLY_NO_DOWNLOAD_OR_UPLOAD",
    )


def version_pins():
    return dict(
        jbr=dict(source=APK["JBR_URL"], sha512=APK["JBR"]),
        gradle=dict(source=APK["GRADLE_URL"], sha256=APK["A"]["GRADLE"]),
        assembled_maven_SHA256SUMS=APK["MIRROR"],
        native_sources={n: dict(rows=len((HERE / n).read_text().splitlines()),
                                lock_sha256=hashlib.sha256((HERE / n).read_bytes()).hexdigest())
                        for n in ("ffmpeg.lock", "mpv.lock", "disc.lock")},
        derived={n: dict(revision=APK[k][k2], lock_sha256=APK[k]["LOCK"])
                 for n,k,k2 in (("rtmp","R","COMMIT"),("sardine","S","COMMIT"),("nanojson","N","REV"))},
        other_not_run=["SDK_NDK_EMULATOR", "APT_MEDIA_TOOLS", "NATIVE_BUILD", "APK", "ANDROID"],
    )


def clean_head(root):
    def git(*args):
        return subprocess.check_output(("/usr/bin/git","-C",root,*args), text=True, timeout=10,
                                       stderr=subprocess.DEVNULL).strip()
    require(Path(git("rev-parse","--show-toplevel"))==root, "EXPECTED_GIT_CHECKOUT")
    head=git("rev-parse","--verify","HEAD")
    require(re.fullmatch("[a-f0-9]{40}",head), "EXPECTED_CHECKOUT_SHA")
    # Do not attach the official SHA to diagnostics resolved with edited locks.
    # No application (including Mobile) or workflow paths are inspected.
    git("diff","--no-ext-diff","--quiet",head,"--","scripts/media-source",
        "gradle/libs.versions.toml","scripts/fingmi593-public-bootstrap.sha256",
        "scripts/mpv-surface-probe/native-av-cohort.py")
    return head


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt-run", help="Resolve one exact dependency-only receipt from stdin")
    parser.add_argument("--attempt", default="1")
    args = parser.parse_args(argv)
    try:
        head=clean_head(ROOT) if args.receipt_run else None
        plan, compiler, overlap = read_plan()
        if args.receipt_run:
            need_id = lambda s,n: re.fullmatch(r"[1-9][0-9]{0,"+str(n-1)+r"}", s)
            require(need_id(args.receipt_run,20) and need_id(args.attempt,6), "EXPECTED_RUN_ID")
            result = handoff(sys.stdin.buffer.read(8193),plan=plan,compiler=compiler,overlap=overlap,
                             identity=dict(run=args.receipt_run,attempt=args.attempt,source=head))
        else:
            result = dict(checkout=verify_checkout(ROOT, plan), locked={p:len(plan[p]) for p in ORDER},
                          same_job_compiler_to_maven=overlap, pins=version_pins(), status="LOCAL_INPUT_AUDIT_ONLY")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        code = str(error)
        label = code if re.fullmatch("[A-Z0-9_]{5,75}",code) else "LOCAL_BUILD_INTAKE_REFUSED"
        print(json.dumps(dict(status="REFUSED",reason=label),sort_keys=True))
        return 2
    print(json.dumps(result,sort_keys=True))
    return 2 if result.get("checkout",{}).get("failures") else 0


if __name__ == "__main__":
    raise SystemExit(main())
