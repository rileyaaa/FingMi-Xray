"""Test the fixed source recipe with inert, local-only samples. Never need an APK/NDK."""
from pathlib import Path
import runpy
import shutil
from tempfile import TemporaryDirectory
import sys
from unittest.mock import patch
from urllib.error import HTTPError

RT = runpy.run_path(str(Path(__file__).resolve().with_name("tv-rtmp.py")))
base, verify = RT["BASE"], RT["verify"]


def reject(fn, *args):
    try:
        fn(*args)
    except (ValueError, FileNotFoundError, HTTPError):
        return
    raise AssertionError("Expected a rejected RTMP input")


def main(seed, headers):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        entries, units = RT["snapshot"](work / "original", seed)
        assert len(entries) == 29 and len(units) == 8
        with patch("urllib.request.OpenerDirector.open") as request:
            request.side_effect = HTTPError("https://unused.invalid/", 429, "rate", {}, None)
            reject(RT["snapshot"], work / "fetch", None)
            assert request.call_count == 1 and not (work / "fetch").exists()
        clone = work / "seed"
        shutil.copytree(work / "original", clone)
        for name in ("LICENSE", base + "cpp/librtmp/COPYING", base + "cpp/librtmp/rtmp.c",
                     base + RT["JAVA"] + "RTMPMuxer.java", "rtmp-client/CMakeLists.txt"):
            file = clone / name
            file.write_bytes(entries[name] + b"\n")
            reject(RT["snapshot"], work / "bad", clone)
            file.unlink()
            reject(RT["snapshot"], work / "bad", clone)
            file.symlink_to(seed / name)
            reject(RT["snapshot"], work / "bad", clone)
            file.unlink()
            file.write_bytes(entries[name])
        assert not (work / "bad").exists()

        # Actual javac JNI headers and native exports are inspected first.
        root = work / "original" / base
        jar, symbols = RT["javac"](root)
        assert len(symbols) == 16
        so = RT["compile_native"](root, units, symbols, includes=headers)
        result = RT["subprocess"].check_output(
            ["readelf", "-W", "-h", "-l", "-d", "--dyn-syms", root / "host" / RT["SO"]], text=True)
        for sym in symbols:
            reject(verify, result, symbols - {sym}, "host")
        reject(verify, result.replace(RT["SO"], "foreign.so"), symbols, "host")
        for abi in RT["TARGETS"]:
            reject(verify, result, symbols, abi)

        other = work / "other"
        RT["snapshot"](other, seed)
        jar2, symbols2 = RT["javac"](other / base)
        so2 = RT["compile_native"](other / base, units, symbols2, includes=headers)
        assert jar2 == jar and so2 == so and symbols == symbols2
        RT["subprocess"].run(["java", "-Djava.library.path=host", "-cp", "classes",
                              RT["HERE"] / "RtmpIdleCheck.java"], cwd=root, check=True)
        print("RTMP_VERIFIED 35 refusal cases; two fresh host builds identical", RT["digest"](jar))


if __name__ == "__main__":
    main(*(Path(p).resolve(strict=True) for p in sys.argv[1:]))
