"""Strict, atomic <=8 KiB receipt for the synthetic TV Android Actions job."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

BOUND = 8192
JOB = "android-test"
SUITE = "TV593_ANDROID11_SYNTHETIC"
ABIS = ("arm64-v8a", "armeabi-v7a")
CASES = ("A02", "A03-A07", "B01-B08", "C01-C02", "D08", "D07", "D09")
PHASES = ("INITIAL", "RUNNER_READY", "AVD_READY", "ANDROID_READY")
CAUSES = set("""
HOSTED_LINUX_RUNNER_ONLY SYSTEMD_REQUIRED KVM_DEVICE_MISSING KVM_API KVM_PERMISSION_OR_UNAVAILABLE
LOOPBACK_ONLY_REQUIRED ISOLATION_LAUNCH_FAILED ISOLATION_PATH_UNSUPPORTED RUNNER_PREFLIGHT_REQUIRED
CI_SOURCE_MISMATCH PRIOR_STEP_FAILED JOB_CANCELLED RECEIPT_NOT_FINAL
ADB_NAMESPACE AVD_DISK_LOW SDK_REQUIRED SDK_LICENSE_REQUIRED
SDK_DOWNLOAD_FAILED AVD_CREATE_FAILED AVD_NOT_PREPARED APK_INPUT_REFUSED EMULATOR_EXITED_DURING_BOOT
ANDROID_BOOT_INCOMPLETE API30_ADB OFFICIAL_NATIVE_BRIDGE_REQUIRED HOST_INPUT_FAILED
ADB_PRECONDITION INSTALL_REFUSED CLEANUP_FAILED RUNTIME_FAILURE INCOMPLETE_BATCH ANDROID_RECEIPT_INCOMPLETE
""".split())
FINAL = ("VERIFIED_BATCH", "INCOMPLETE", "NOT_RUN")
CASE_EVIDENCE = {"STARTED", "VERIFIED", "ASSERTION_NOT_MET", "APP_CRASH_OR_ANR"}

def require(ok, label):
    if not ok:
        raise ValueError(label)

def unique(items):
    out = {}
    for key, value in items:
        require(key not in out, "DUPLICATE")
        out[key] = value
    return out

def canonical(body):
    return json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")

def identity(env):
    out = {key: env.get(name, "") for key, name in
           (("run", "GITHUB_RUN_ID"), ("attempt", "GITHUB_RUN_ATTEMPT"),
            ("source", "GITHUB_SHA"), ("job", "GITHUB_JOB"))}
    exact_identity(out)
    return out

def exact_identity(out):
    require(type(out) is dict and set(out) == {"run", "attempt", "source", "job"} and out["job"] == JOB and
            all(isinstance(out[k], str) for k in out) and re.fullmatch("[1-9][0-9]{0,19}", out["run"]) and
            re.fullmatch("[1-9][0-9]{0,5}", out["attempt"]) and re.fullmatch("[a-f0-9]{40}", out["source"]),
            "CI_IDENTITY")

def complete(body):
    return body["phase"] == "ANDROID_READY" and all(
        row["install"] == "VERIFIED" and list(row["cases"].values()).count("VERIFIED") == len(CASES)
        for row in body["tests"].values())

def check(body):
    require(type(body) is dict and set(body) == {"v","suite","identity","phase","cause","final","tests"} and
            type(body["v"]) is int and body["v"] == 1 and body["suite"] == SUITE, "SCHEMA")
    exact_identity(body["identity"])
    phase, cause, final, tests = (body[k] for k in ("phase","cause","final","tests"))
    require(phase in PHASES and (cause is None or (isinstance(cause,str) and cause in CAUSES)) and
            (final is None or final in FINAL) and type(tests) is dict and set(tests) == set(ABIS), "RUN_STATE")
    for rec in tests.values():
        require(type(rec) is dict and set(rec) == {"install","cases"} and
                rec["install"] in ("NOT_RUN","UNADVERTISED","STARTED","VERIFIED") and
                type(rec["cases"]) is dict and set(rec["cases"]) <= set(CASES) and
                all(isinstance(k,str) and k in CASE_EVIDENCE for k in rec["cases"].values()), "ABI_STATE")
        require(phase == "ANDROID_READY" or rec["install"] == "NOT_RUN", "ANDROID_NOT_VERIFIED")
        require(not rec["cases"] or rec["install"] == "VERIFIED", "APK_NOT_VERIFIED")
        visible = [k for k in CASES if k in rec["cases"]]
        require(visible == list(CASES[:len(visible)]) and
                all(rec["cases"][k] != "STARTED" for k in visible[:-1]), "CASE_ORDER")
    require(final != "VERIFIED_BATCH" or (cause is None and complete(body)), "FALSE_COMPLETE")
    require(final != "NOT_RUN" or phase != "ANDROID_READY", "FALSE_NOT_RUN")
    require((cause is None or final in ("NOT_RUN","INCOMPLETE")) and
            (final != "INCOMPLETE" or phase == "ANDROID_READY"), "FINAL_STATE")
    return body

def encode(body):
    check(body)
    blob = canonical(body)
    raw = canonical({"checkpoint": body, "sha256":hashlib.sha256(blob).hexdigest()}) + b"\n"
    require(len(raw) <= BOUND,"SIZE")
    return raw

def decode(raw, expected):
    require(type(raw) is bytes and 2 <= len(raw) <= BOUND, "SIZE")
    box = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    require(type(box) is dict and set(box) == {"checkpoint","sha256"}, "ENVELOPE")
    body = check(box["checkpoint"])
    require(expected == body["identity"] and encode(body) == raw, "WRONG_RUN_OR_CHECKSUM")
    return body

def exact_dir(folder):
    info = folder.lstat()
    require(folder.resolve() == folder and stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and
            stat.S_IMODE(info.st_mode) == 0o700, "RECEIPT_FOLDER")

def read_fixed(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s = os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and
                stat.S_IMODE(s.st_mode) == 0o600 and s.st_nlink == 1 and s.st_size <= limit, "RECEIPT_FILE")
        data = f.read(limit+1)
    require(len(data) <= limit, "SIZE")
    return data

def write(folder, raw):
    exact_dir(folder)
    with tempfile.NamedTemporaryFile(dir=folder, mode="wb", prefix=".checkpoint-", delete=False) as f:
        name = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            os.replace(name, folder/"receipt.json")
            d = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
            try:
                os.fsync(d)
            finally:
                os.close(d)
        finally:
            name.unlink(missing_ok=True)

class Receipt:
    def __init__(self, folder, who):
        self.folder, self.who = Path(folder), who
        exact_identity(who)

    def start(self):
        self.folder.mkdir(mode=0o700)
        write(self.folder, encode(dict(v=1, suite=SUITE, identity=self.who, phase="INITIAL",
              cause=None, final=None, tests={a:dict(install="NOT_RUN",cases={}) for a in ABIS})))

    def load(self):
        exact_dir(self.folder)
        return decode(read_fixed(self.folder/"receipt.json", BOUND), self.who)

    def edit(self, update):
        # Only one writer is ever active: outer process waits for the isolated child.
        body = self.load()
        require(body["final"] is None, "RECEIPT_CLOSED")
        update(body)
        write(self.folder, encode(body))

    def advance(self, phase):
        def update(body):
            require(PHASES.index(phase) == PHASES.index(body["phase"])+1, "PHASE_ORDER")
            body["phase"] = phase
        self.edit(update)

    def install(self, abi, state):
        def update(body):
            row = body["tests"][abi]
            require(body["phase"] == "ANDROID_READY" and (row["install"],state) in
                    (("NOT_RUN","STARTED"),("STARTED","VERIFIED"),("NOT_RUN","UNADVERTISED")), "INSTALL_ORDER")
            row["install"] = state
        self.edit(update)

    def case(self, abi, key, outcome):
        def update(body):
            row = body["tests"][abi]
            prev = row["cases"].get(key)
            require(row["install"] == "VERIFIED" and (prev,outcome) in
                    ((None,"STARTED"),("STARTED","VERIFIED"),("STARTED","ASSERTION_NOT_MET"),
                     ("STARTED","APP_CRASH_OR_ANR")), "CASE_TRANSITION")
            row["cases"][key] = outcome
        self.edit(update)

    def finish(self, refusal=None):
        body = self.load()
        if body["final"] is not None:
            return
        def update(body):
            body["cause"] = refusal
            body["final"] = ("NOT_RUN" if body["phase"] != "ANDROID_READY" else
                             "VERIFIED_BATCH" if refusal is None and complete(body) else "INCOMPLETE")
        self.edit(update)

    def export(self, dest, job_status):
        # The workflow supplies the status of the primary job before this best-effort step.
        # If a prior step was fatal after the child recorded evidence, retain the cases
        # but never export a verified completion for a failed/cancelled primary job.
        causes = {"success": "RECEIPT_NOT_FINAL", "failure": "PRIOR_STEP_FAILED", "cancelled": "JOB_CANCELLED"}
        require(job_status in causes, "CI_JOB_STATUS")
        body = self.load()
        if body["final"] is None or (body["final"] == "VERIFIED_BATCH" and job_status != "success"):
            body["final"] = "INCOMPLETE" if body["phase"] == "ANDROID_READY" else "NOT_RUN"
            body["cause"] = causes[job_status]
        raw = encode(body)
        dest.mkdir(mode=0o700)
        write(dest, raw)
        return body

def signed_pair(pair, who):
    exact_identity(who)
    data = json.loads(read_fixed(pair/"signed-pair.json", 512).decode("ascii"), object_pairs_hook=unique)
    require(type(data) is dict and set(data) == {"identity", "sha256"} and data["identity"] == who,
            "APK_INPUT_REFUSED")
    hashes = data["sha256"]
    require(type(hashes) is dict and set(hashes) == set(ABIS) and
            all(isinstance(v,str) and re.fullmatch("[a-f0-9]{64}",v) for v in hashes.values()),
            "APK_INPUT_REFUSED")
    return hashes

def failure(label):
    if label in CAUSES:
        return label
    if label.startswith(("SDK_LICENSE","EMULATOR_LICENSE","API30_IMAGE_LICENSE")):
        return "SDK_LICENSE_REQUIRED"
    if label.endswith("_DOWNLOAD_FAILED") or label.endswith("_DOWNLOAD_TIMEOUT"):
        return "SDK_DOWNLOAD_FAILED"
    if label.startswith(("KVM_ACCEL",)):
        return "KVM_PERMISSION_OR_UNAVAILABLE"
    if label.startswith(("SDK","ADB_MISSING","API30_IMAGE","EMULATOR_MISSING")):
        return "SDK_REQUIRED"
    if label.startswith(("AVD_DISK",)):
        return "AVD_DISK_LOW"
    if label.startswith(("AVD_CREATE","LIST_AVD","AVD_PATH")):
        return "AVD_CREATE_FAILED"
    if label.startswith(("ISOLATED_",)):
        return "ISOLATION_LAUNCH_FAILED"
    if label.startswith(("ADB_","HARDWARE_IME","ANDROID_KEY")):
        return "ADB_PRECONDITION"
    if label.startswith(("INSTALLED_","INSTALL_","PACKAGE_","BASE_PATH","EXISTING_INSTALL","BOOT_PERMISSION")):
        return "INSTALL_REFUSED"
    if label in ("TEST_UNINSTALL_FAILED","FIXTURE_UNINSTALL_FAILED"):
        return "CLEANUP_FAILED"
    if label.startswith(("MISSING_","PAIR_TEMP_PATH")):
        return "APK_INPUT_REFUSED"
    return "RUNTIME_FAILURE"
