#!/usr/bin/env python3
"""Compare pinned libmpv AudioTrack JNI maps against the actual public Android jar."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

BLOCK = re.compile(r"static const struct MPJniField (\w+)\[\] = \{\n(.*?)\n\};", re.S)
MEMBER = re.compile(r'\s*\{"([^"]+)",\s*(NULL|"[^"]+"),\s*(MP_JNI_[A-Z_]+),\s*'
                    r'OFFSET\([^)]+\),\s*([01])\},\s*')
DESCRIPTOR = re.compile(r" +descriptor: (\S+)")


def public_members(javap, classfile, name):
    result = subprocess.check_output([javap, "-public", "-s", str(classfile)], text=True)
    members = set()
    signature = None
    for line in result.splitlines():
        stripped = line.strip()
        if line.startswith("  public ") and stripped.endswith(";"):
            signature = stripped[:-1]
        elif signature and (desc := DESCRIPTOR.fullmatch(line)):
            opening = signature.find("(")
            symbol = signature.split()[-1] if opening < 0 else signature[:opening].split()[-1]
            if symbol == name.replace("/", "."):
                symbol = "<init>"
            members.add((symbol, desc[1]))
            signature = None
    return members


def check(source, sdk, javap):
    definition = Path(source).read_text()
    maps = BLOCK.findall(definition)
    if len(maps) != 8:
        raise SystemExit("unexpected AudioTrack JNI map count; review changes")
    required = []; absent_optional = []; missing = []
    with ZipFile(sdk) as jar, TemporaryDirectory() as tmp:
        for _, mapping in maps:
            name = None
            for line in mapping.splitlines():
                if line.strip().rstrip(",") == "{0}":
                    continue
                entry = MEMBER.fullmatch(line)
                if not entry:
                    raise SystemExit(f"unrecognized AudioTrack JNI map: {line}")
                symbol, kind, tag, mandatory = entry.groups()
                if tag == "MP_JNI_CLASS":
                    if name or not re.fullmatch(r"(android/media|java/nio)/[\w$]+", symbol):
                        raise SystemExit("invalid Java class in AudioTrack map")
                    name = symbol
                    try:
                        classfile = Path(tmp, f"{name.split('/')[-1]}.class")
                        classfile.write_bytes(jar.read(f"{name}.class"))
                        public = public_members(javap, classfile, name)
                    except KeyError:
                        public = set()
                        if mandatory == "1":
                            missing.append(name)
                else:
                    if not name or kind == "NULL":
                        raise SystemExit("missing class or descriptor")
                    pair = (symbol, kind.strip('"'))
                    full = f"{name}->{symbol}:{pair[1]}"
                    if mandatory == "1":
                        required.append(full)
                        if pair not in public:
                            missing.append(full)
                    elif pair not in public:
                        absent_optional.append(full)
    if missing:
        raise SystemExit("missing required public SDK member(s): " + ", ".join(missing))
    if '"getLatency", "()I"' in definition:
        raise SystemExit("unexpected non-SDK AudioTrack.getLatency lookup")
    print(f"PASS: all {len(required)} mandatory AudioTrack JNI members use public SDK signatures")
    if absent_optional:
        print("Not required by upstream mapping: " + ", ".join(absent_optional))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: check-audiotrack-sdk.py <ao_audiotrack.c> <android.jar> <javap>")
    check(*sys.argv[1:])
