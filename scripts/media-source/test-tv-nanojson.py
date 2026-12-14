"""Host-only reproducibility / negative controls and actual NewPipe bytecode linkage inventory."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

N = runpy.run_path(str(Path(__file__).with_name("tv-nanojson.py")))
require, build = N["require"], N["build"]

# Never initialize a dependency or run the extractor. Include inherited public methods.
LOOKUP = """import java.lang.invoke.MethodType;
import java.lang.reflect.Modifier;
class Linkage {
    public static void main(String[] args) throws Exception {
        for (String name : args) {
            Class<?> c = Class.forName(name.replace('/', '.'), false, ClassLoader.getSystemClassLoader());
            System.out.println(name);
            // Nonpublic types can appear as erased return types, but not as callable owners.
            if (!Modifier.isPublic(c.getModifiers())) continue;
            for (var m : c.getMethods())
                System.out.println(name + ":" + m.getName() + ":" +
                    MethodType.methodType(m.getReturnType(), m.getParameterTypes()).descriptorString());
            for (var ctor : c.getConstructors())
                System.out.println(name + ":<init>:" +
                    MethodType.methodType(void.class, ctor.getParameterTypes()).descriptorString());
            for (var f : c.getFields())
                System.out.println(name + ":" + f.getName() + ":" + f.getType().descriptorString());
        }
    }
}
"""


def references(body):
    """Read member and type references from a verified consumer class. No class is executed."""
    require(body[:4] == b"\xca\xfe\xba\xbe", "Bad class")
    offset = 8

    def number(width=2):
        nonlocal offset
        offset += width
        return int.from_bytes(body[offset-width:offset], "big")

    pool = [None] * number()
    index = 1
    while index < len(pool):
        tag = number(1)
        if tag == 1:
            length = number()
            value = body[offset:offset + length].decode("utf-8", "replace")
            offset += length
        elif tag in {9, 10, 11, 12}:
            value = (number(), number())
        else:
            width = {3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2}[tag]
            value = number(width)
        pool[index] = (tag, value)
        index += 2 if tag in {5, 6} else 1
    refs = set()
    for tag, value in filter(None, pool):
        if tag == 1:
            for name in re.findall(r"com/grack/nanojson/Json[A-Za-z0-9_$]+", value):
                refs.add(name)
        elif tag in {9, 10, 11}:
            owner, pair = value
            name = pool[pool[owner][1]][1]
            if name.startswith(N["PACKAGE"]):
                method, descriptor = pool[pair][1]
                refs.add(name + ":" + pool[method][1] + ":" + pool[descriptor][1])
    return refs


def expected(body):
    used, refs = 0, set()
    with ZipFile(BytesIO(body)) as z:
        for path in z.namelist():
            if path.endswith(".class"):
                code = z.read(path)
                if b"com/grack/nanojson/" in code:
                    found = references(code)
                    if found:
                        used += 1
                        refs.update(found)
    return used, refs


def linkage(work, jar, data):
    used, refs = expected(data)
    types = sorted(name for name in refs if ":" not in name)
    require((used, len(types), len(refs)) == (110, 9, 67), "Incomplete NewPipe consumer scan")
    (work / "Linkage.java").write_text(LOOKUP)
    actual = set(N["java"](work, "-cp", str(jar), "Linkage.java", *types).splitlines())
    require(refs <= actual, "Missing type/member descriptors: " + repr(sorted(refs - actual)))
    # JsonWriterBase is a package-private erased result type, never an invocation owner.
    require(not any(r.startswith(N["PACKAGE"] + "JsonWriterBase:") for r in refs), "Nonpublic owner")
    return used, len(types), len(refs) - len(types)


def test(m2, seed, license_file, work):
    consumer = N["extractor"](m2)
    files = N["sources"](seed)
    local = work / "src"
    for name, body in files.items():
        p = local / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(body)
    dest = work / "first"
    receipt = build(m2, local, license_file, dest)
    again = build(m2, local, license_file, work / "second")
    require(receipt == again and receipt == json.loads((dest / "receipt.json").read_text()), "Receipts differ")
    jar = dest / N["JAR"]
    body = N["read"](jar, receipt["sha256"])
    require(body == (work / "second" / N["JAR"]).read_bytes(), "JAR is not reproducible")
    with ZipFile(jar) as archive:
        require(len(archive.namelist()) == len(set(archive.namelist())) == 21 and archive.testzip() is None and
                N["digest"](archive.read("META-INF/LICENSE")) == N["LICENSE"] and
                archive.read("META-INF/NOTICE") == N["NOTICE"].encode(), "Bad inventory/notices")
    used, types, members = linkage(work, jar, consumer)

    bad = work / "bad"
    failures = []

    def reject(label, fn, *args):
        try:
            fn(*args)
        except ValueError:
            require(not bad.exists(), "Partial export on " + label)
            failures.append(label)
            return
        raise AssertionError("Unexpected pass: " + label)

    name = next(iter(files))
    p, old = local / name, files[name]
    p.unlink()
    reject("absent", build, m2, local, license_file, bad)
    p.symlink_to(license_file)
    reject("linked", build, m2, local, license_file, bad)
    p.unlink()
    p.write_bytes(old[:-1] + b"!")
    reject("changed", build, m2, local, license_file, bad)
    p.write_bytes(old)
    extra = local / "Unreviewed.java"
    extra.write_text("class Unreviewed {}")
    reject("extra", build, m2, local, license_file, bad)
    extra.unlink()
    reject("license", build, m2, local, p, bad)
    reject("overwrite", build, m2, local, license_file, dest)
    reject("pollute", build, m2, local, license_file, local / "bad")
    invalid = work / "invalid"
    other = invalid / (N["EXTRACTOR"] + ".pom")
    other.parent.mkdir(parents=True)
    pom = (m2 / (N["EXTRACTOR"] + ".pom")).read_bytes()
    other.write_bytes(pom.replace(N["REV"].encode(), b"x" * 40))
    reject("wrong-revision", build, invalid, local, license_file, bad)
    other.write_bytes(pom)
    other.with_suffix(".jar").write_bytes(consumer[:-1])
    reject("wrong-consumer", build, invalid, local, license_file, bad)
    with patch.dict(build.__globals__, {"fetch": lambda name, size: files[name]}):
        require(N["sources"](None) == files, "Mismatch in immutable fetch path")
        key = list(files)[-1]
        files[key] = files[key][:-1]
        reject("truncated-download", build, m2, None, license_file, bad)
    require(len(failures) == 10, "Missing negative controls")
    print(f"NANOJSON source=14 classes=19 reproducible=2/2 negative={len(failures)}/10 "
          f"NewPipeConsumers={used} types={types} descriptors={members} JVM_ONLY sha256={receipt['sha256']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m2", type=Path, required=True)
    parser.add_argument("--license", type=Path, default=N["DEFAULT_LICENSE"])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--seed", type=Path)
    source.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        test(args.m2, args.seed, args.license, Path(directory))
