"""Noble amd64 host tools, for generating and proving trusted synthetic files only."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time
from urllib.parse import unquote

# Canonical's Noble release package (independent of the App's FFmpeg source lock):
# https://packages.ubuntu.com/noble/amd64/ffmpeg/download
ORIGIN = "https://archive.ubuntu.com/ubuntu"
PACKAGE = "ffmpeg_6.1.1-3ubuntu5_amd64.deb"
PACKAGE_SHA = "1a23baace5f2688a47e28119aedae6993cd638e6279a7227dfc52d9a337a1c17"
PACKAGE_SIZE = 1878920
VERSION = "6.1.1-3ubuntu5"
TOOLS = {
    "ffmpeg": "ed16af623947494a72e284b6eb8ff225f2da22b38b5d5069c2fd4b4ba3384e41",
    "ffprobe": "272f6ebc634a63d9c8b4ca68e964119d980f25154e5aa2c35e5487da48e9a58f",
}
BIN = Path("/usr/bin")
CLEAN_ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "LANG": "C"}
KEYRING = Path("/usr/share/keyrings/ubuntu-archive-keyring.gpg")
INSTALL_BUDGET = 150
DPKG_STATUS = Path("/var/lib/dpkg/status")
PLAN_REFUSED = "MEDIA_STAGE_FIXTURE_APT_PLAN_REFUSED"
CLOSURE_REFUSED = "MEDIA_STAGE_FIXTURE_APT_CLOSURE_REFUSED"
WANTED_VERSION = "7:" + VERSION
MAX_APT_REPORT = 262144
MAX_ARCHIVES = 512
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024


class ToolError(ValueError):
    pass


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def status(name):
    """Use and attest the canonical Ubuntu binary even if ambient PATH hides it."""
    path = BIN / name
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "MISSING"
    except OSError:
        return "UNTRUSTED"
    try:
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
                or not info.st_mode & 0o111 or digest(path) != TOOLS[name]):
            return "UNTRUSTED"
        result = subprocess.run([path, "-version"], env=CLEAN_ENV, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=5, check=False, text=True, errors="replace")
    except (OSError, subprocess.SubprocessError):
        return "UNUSABLE"
    first = result.stdout.splitlines()[:1]
    if not result.returncode and first and first[0].split()[:3] == [name, "version", VERSION]:
        return "VERIFIED"
    return "UNUSABLE"


def observe():
    observed = {}
    for tool in TOOLS:
        state = observed[tool] = status(tool)
        option = shutil.which(tool)
        location = ("NO_PATH_ENTRY" if option is None else "CANONICAL_PATH" if
                    Path(option).resolve() == BIN / tool else "PATH_ALIAS_IGNORED")
        print("TV_MEDIA_FIXTURE_TOOL", tool, state, location, flush=True)
    return observed


def missing_cause(states):
    missing = [key for key, val in states.items() if val == "MISSING"]
    if len(missing) == 2:
        return "MEDIA_STAGE_FIXTURE_BOTH_MISSING"
    return ("MEDIA_STAGE_FIXTURE_FFMPEG_MISSING" if missing == ["ffmpeg"]
            else "MEDIA_STAGE_FIXTURE_FFPROBE_MISSING")


def supported():
    release = Path("/etc/os-release").read_text(encoding="utf8")
    return (re.search(r'(?m)^ID="?ubuntu"?$', release) and
            re.search(r'(?m)^VERSION_CODENAME="?noble"?$', release) and
            os.uname().machine == "x86_64" and KEYRING.is_file())


def installed_preferences(raw):
    # Freeze the installed system's versions only for this APT invocation.
    # Never change global apt preferences, dpkg selections, or a package hold.
    pins = {}
    for block in raw.split("\n\n"):
        fields = dict(re.findall(r"(?m)^(Package|Status|Architecture|Version): ([^\n]+)$", block))
        if not fields:
            continue
        words = fields.get("Status", "").split()
        if len(words) != 3 or words[1] != "ok":
            raise ToolError(PLAN_REFUSED)
        if words[2] in {"not-installed", "config-files"}:
            continue
        name, arch, version = (fields.get(k, "") for k in ("Package", "Architecture", "Version"))
        if (words[2] != "installed" or not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", name)
                or not re.fullmatch(r"[a-z0-9-]+", arch) or not re.fullmatch(r"[0-9][0-9A-Za-z.+:~\-]*", version)):
            raise ToolError(PLAN_REFUSED)
        key = name + ":" + ("amd64" if arch == "all" else arch)
        if key in pins:
            raise ToolError(PLAN_REFUSED)
        pins[key] = version
    if not pins:
        raise ToolError(PLAN_REFUSED)
    return "".join(f"Package: {key}\nPin: version {version}\nPin-Priority: 100\n\n"
                   f"Package: {key}\nPin: version *\nPin-Priority: -1\n\n"
                   for key, version in sorted(pins.items()))


def check_plan(plan):
    new, configured = {}, []
    for line in plan.splitlines():
        if line.startswith(("Remv ", "Purg ")):
            raise ToolError(PLAN_REFUSED)
        if line.startswith("Inst "):
            m = re.fullmatch(r"Inst ([a-z0-9][a-z0-9+.:\-]+) \(([0-9][A-Za-z0-9.+:~\-]*)[^\n]* \[(amd64|all)\]\)", line)
            if not m or m[1] in new:  # Existing versions inject an extra [old-version] field.
                raise ToolError(PLAN_REFUSED)
            name, version, arch = m.groups()
            if ":" in name and name.split(":",1)[1] not in (arch, "amd64"):
                raise ToolError(PLAN_REFUSED)
            new[name] = (name.split(":",1)[0], version, arch)
        if line.startswith("Conf "):
            m = re.fullmatch(r"Conf ([a-z0-9][a-z0-9+.:\-]+) \(.*\)", line)
            if not m:
                raise ToolError(PLAN_REFUSED)
            configured.append(m[1])
    sizes = re.findall(r"(?m)^0 upgraded, ([1-9][0-9]*) newly installed, 0 to remove and \d+ not upgraded\.$", plan)
    items = set(new.values())
    if (("ffmpeg", WANTED_VERSION, "amd64") not in items or sorted(new) != sorted(configured)
            or len(items) != len(new) or len(items) > MAX_ARCHIVES or sizes != [str(len(new))]):
        raise ToolError(PLAN_REFUSED)
    return sorted(items)


def signed_archive_plan(text, planned, *, origin=ORIGIN):
    # APT's URI report comes only from the just verified signed indexes and
    # includes each exact archive's cache filename, byte count and SHA-256.
    expected = {f"{name}_{version}_{arch}.deb" for name,version,arch in planned}
    found, total = {}, 0
    for row in text.splitlines():
        if not row.startswith("'"):
            continue
        m = re.fullmatch(r"'([^'\s]+)' ([A-Za-z0-9+.%:~_\-]+\.deb) ([1-9][0-9]{0,8}) SHA256:([a-f0-9]{64})", row)
        if not m:
            raise ToolError(CLOSURE_REFUSED)
        uri, filename, size, sha = m.groups(); size = int(size)
        prefix = origin + "/pool/"
        rest = unquote(uri[len(prefix):]) if uri.startswith(prefix) else ""
        if (not re.fullmatch(r"(?:main|universe)/[A-Za-z0-9+./~_\-]+\.deb", rest)
                or any(x in {"", ".", ".."} for x in rest.split("/"))
                or unquote(filename) not in expected or filename in found):
            raise ToolError(CLOSURE_REFUSED)
        expected.remove(unquote(filename))
        if unquote(filename) == f"ffmpeg_{WANTED_VERSION}_amd64.deb":
            if rest != "universe/f/ffmpeg/"+PACKAGE or (size,sha)!=(PACKAGE_SIZE,PACKAGE_SHA):
                raise ToolError("MEDIA_STAGE_FIXTURE_PACKAGE_DIGEST")
        found[filename]=(size,sha); total+=size
    if expected or not found or total > MAX_ARCHIVE_BYTES:
        raise ToolError(CLOSURE_REFUSED)
    return found


def trust_cache(cache, expected):
    if {p.name for p in cache.glob("*.deb")} != set(expected):
        raise ToolError(CLOSURE_REFUSED)
    for name,(size,sha) in expected.items():
        p = cache / name
        st = p.lstat()
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_nlink != 1
                or st.st_mode & 0o022 or st.st_size != size or digest(p) != sha):
            raise ToolError(CLOSURE_REFUSED)


def apt_directories(scratch):
    # APT does not recursively create custom state parents. The runner owns
    # these fresh directories; root APT can give its normal _apt worker
    # ownership of partial without any extra sudo or change to system caches.
    try:
        for name in ("lists", "archives"):
            parent = scratch / name
            parent.mkdir(mode=0o755)
            parent.chmod(0o755)
            partial = parent / "partial"
            partial.mkdir(mode=0o700)
            partial.chmod(0o700)
    except OSError:
        raise ToolError("MEDIA_STAGE_FIXTURE_APT_DIRECTORIES") from None


def apt_arguments(scratch):
    # Only the signed, versioned Noble release pocket and local job-owned lists.
    # Never accept a PPA, mutable updates pocket, or unsigned/insecure package.
    return (
        "/usr/bin/apt-get",
        "-o", "Dir::State::status=" + str(scratch / "status"),
        "-o", "Dir::State::extended_states=" + str(scratch / "extended_states"),
        "-o", "Acquire::ForceHash=sha256", "-o", "APT::Update::Error-Mode=any",
        "-o", "Acquire::Languages=none", "-o", "Acquire::IndexTargets::deb::DEP-11::DefaultEnabled=false",
        "-o", "Acquire::IndexTargets::deb::CNF::DefaultEnabled=false",
        "-o", "Dir::Etc::sourcelist=" + str(scratch / "ubuntu.list"),
        "-o", "Dir::Etc::sourceparts=-", "-o", "Dir::Etc::trustedparts=-",
        "-o", "Dir::Etc::preferences=" + str(scratch / "installed.pref"), "-o", "Dir::Etc::preferencesparts=-",
        "-o", "APT::Get::allow-downgrades=false",
        "-o", "Dir::State::lists=" + str(scratch / "lists"),
        "-o", "Dir::Cache::archives=" + str(scratch / "archives"),
        "-o", "Dir::Cache::pkgcache=", "-o", "Dir::Cache::srcpkgcache=",
        "-o", "APT::Get::AllowUnauthenticated=false", "-o", "Acquire::AllowInsecureRepositories=false",
        "-o", "Acquire::AllowDowngradeToInsecureRepositories=false",
        "-o", "Acquire::https::Verify-Peer=true", "-o", "Acquire::https::Verify-Host=true",
        "-o", "Acquire::https::AllowRedirect=false", "-o", "Acquire::Check-Valid-Until=true",
        "-o", "Acquire::Retries=0", "-o", "Acquire::https::Timeout=12", "-o", "DPkg::Lock::Timeout=5",
    )


def ensure(tmp, job_deadline, run):
    deadline = min(job_deadline, time.monotonic() + INSTALL_BUDGET)
    def check_budget():
        if time.monotonic() >= deadline:
            raise ToolError("MEDIA_STAGE_FIXTURE_BUDGET")
    states = observe()
    check_budget()
    if all(val == "VERIFIED" for val in states.values()):
        return
    # Do not replace an existing mismatched or broken executable.
    if any(val not in {"VERIFIED", "MISSING"} for val in states.values()):
        raise ToolError("MEDIA_STAGE_FIXTURE_TOOL_UNVERIFIED")
    refusal = missing_cause(states)
    if not supported():
        raise ToolError(refusal)
    scratch = Path(tempfile.mkdtemp(prefix="tv-fixture-apt-", dir=tmp))
    # Only public Canonical metadata/package inside this disposable runner directory.
    # APT's _apt worker must be able to read the local, already-verified .deb.
    scratch.chmod(0o755)
    apt_directories(scratch)
    if os.getuid() == 0 or os.geteuid() == 0:
        raise ToolError(CLOSURE_REFUSED)
    apt = apt_arguments(scratch)
    config = scratch / "ubuntu.list"
    config.write_text(f"deb [arch=amd64 signed-by={KEYRING}] {ORIGIN} noble main universe\n", encoding="ascii")
    config.chmod(0o644)
    apt_conf = scratch / "isolated.conf"
    # The user's machine and the host's periodic APT hooks are not part of
    # this acquisition. In particular no pre/post command needs to run.
    apt_conf.write_text('Dir::Etc::main "/dev/null";\nDir::Etc::parts "-";\n', encoding="ascii")
    empty_methods = scratch / "no-acquire-methods"
    empty_methods.mkdir(mode=0o700)
    original = DPKG_STATUS.read_bytes()
    (scratch / "status").write_bytes(original)
    (scratch / "installed.pref").write_text(installed_preferences(original.decode("utf-8")), encoding="ascii")
    env = dict(CLEAN_ENV, HOME=str(scratch), APT_CONFIG=str(apt_conf))

    def bounded(label, cmd, budget, stdout=None):
        allowed = min(budget, deadline - time.monotonic())
        if allowed <= 0:
            raise ToolError("MEDIA_STAGE_FIXTURE_BUDGET")
        try:
            if stdout is None:
                run(cmd, env, allowed)
            else:
                run(cmd, env, allowed, stdout=stdout)
        except (OSError, subprocess.SubprocessError):
            print("TV_MEDIA_FIXTURE_SETUP", label, "FAILED", flush=True)
            raise ToolError({"PLAN":PLAN_REFUSED,"URIS":CLOSURE_REFUSED,"DOWNLOAD":CLOSURE_REFUSED}.get(label,refusal)) from None
        check_budget()

    def capture(label, cmd):
        with (scratch / (label.lower()+".txt")).open("xb+") as report:
            bounded(label, cmd, 12, stdout=report)
            report.seek(0)
            raw = report.read(MAX_APT_REPORT+1)
        if len(raw) > MAX_APT_REPORT:
            raise ToolError(CLOSURE_REFUSED)
        return raw.decode("utf-8", errors="replace")

    bounded("SIGNED_INDEX", (*apt, "update"), 45)
    args = ("--no-install-recommends", "--no-upgrade", "--no-remove", "install", "ffmpeg="+WANTED_VERSION)
    plan = check_plan(capture("PLAN", (*apt,"--simulate",*args)))
    expected = signed_archive_plan(capture("URIS", (*apt,"-y","--print-uris","--download-only",*args)), plan)
    cache = scratch / "archives"
    # apt-get download only fetches explicitly named archives into its CWD.
    # No sudo, system installation or root Acquire is reachable on this path.
    specs = tuple(f"{name}:{arch}={version}" for name,version,arch in plan)
    bounded("DOWNLOAD", ("/usr/bin/env","--chdir="+str(cache),*apt,"download",*specs), 75)
    try:
        trust_cache(cache, expected)
    except OSError:
        raise ToolError(CLOSURE_REFUSED) from None
    if DPKG_STATUS.read_bytes() != original:
        raise ToolError(PLAN_REFUSED)
    check_budget()
    print("TV_MEDIA_FIXTURE_SETUP VERIFIED_ARCHIVES",len(expected),"INSTALL_NO_DOWNLOAD",flush=True)
    # Only the existing system-package install is privileged. An empty method
    # directory also prevents every Acquire transport in this invocation.
    root = ("/usr/bin/sudo","-n","/usr/bin/env","-i",*(f"{k}={v}" for k,v in env.items()),
            "DEBIAN_FRONTEND=noninteractive",*apt,
            "-o","Dir::State::status="+str(DPKG_STATUS),
            "-o","Dir::Bin::Methods="+str(empty_methods),"-y","--no-download",*args)
    bounded("INSTALL",root,75)
    states = observe()
    check_budget()
    if any(val != "VERIFIED" for val in states.values()):
        raise ToolError(missing_cause(states) if set(states.values()) <= {"MISSING", "VERIFIED"}
                        else "MEDIA_STAGE_FIXTURE_TOOL_UNVERIFIED")
