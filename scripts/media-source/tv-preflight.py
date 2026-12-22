"""Stage the TV compiler's existing --extras inputs once, before the native build.

The type check re-reads each SHA independently. No partial set, second origin,
persistent cache, APK or secret is involved.
"""
import argparse
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
import os
import re
import runpy
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import build_opener

HERE = Path(__file__).resolve().parent
TV = runpy.run_path(str(HERE / "tv-compile.py"))
JUPNP = runpy.run_path(str(HERE / "tv-jupnp-checkout.py"))
require, checked = TV["require"], TV["checked"]
CENTRAL = "https://repo.maven.apache.org/maven2/"
GOOGLE = "https://dl.google.com/dl/android/maven2/"


def rows():
    def module(name):
        return runpy.run_path(str(HERE / f"tv-{name}.py"))

    # Start with the ten inputs that used to fail unlabelled after both ABI builds.
    lock = checked((HERE / "app-dlna.lock").read_bytes(),
                   "b6b7b99808fed76b8a03526330fb91fe669193e8ffed206be6570f3754f67756", "DLNA lock")
    for row in TV["dlna_pins"](lock.decode("ascii")):
        yield *row, 4
    for kind, pin, limit in (
        ("media", "a2579637547ad9b8e6330d92e8745ed0c66483079272a34dd5691052e9356472", 16),
        ("binding", module("bindings")["LOCK"], 8),
    ):
        raw = checked((HERE / f"app-{kind}.lock").read_bytes(), pin, kind + " lock")
        for line in raw.decode("ascii").splitlines():
            digest, name, url = line.split()
            yield digest, Path(name).name, url, limit
    for row in module("androidx")["pins"]():
        yield *row, 16
    for digest, name, url, _ in module("project")["pins"]():
        yield digest, name, url, 24
    for relative, digest, _ in module("event-index")["INPUTS"]:
        yield digest, Path(relative).name, CENTRAL + relative, 1
    captions = module("captions")
    yield captions["PIN"], "ui-sources.jar", captions["URL"], 2


def plan():
    items = list(rows())
    require(len({r[1] for r in items}) == len({r[2] for r in items}) == len(items) == 122,
            "Missing, duplicated or changed TV inputs")
    for pin, name, url, _ in items:
        require(re.fullmatch(r"[a-f0-9]{64}", pin) and re.fullmatch(r"[A-Za-z0-9._+-]+\.(?:aar|jar)", name)
                and url.startswith((CENTRAL, GOOGLE, "https://jitpack.io/")), "Unexpected compiler input")
    return items


def backoff_receipt(headers, status):
    # Never echo a raw origin header to the job log or use it to start a retry.
    hint = (headers or {}).get("Retry-After")
    if hint is None and status != 429:
        return ""
    wait = "unspecified" if hint is None else "unrecognized"
    if hint is not None:
        hint = hint.strip()
        if re.fullmatch(r"[0-9]{1,9}", hint):
            wait = f"{int(hint)}s"
        elif len(hint) == 29 and hint.isascii() and hint.endswith(" GMT"):
            try:
                canonical = format_datetime(parsedate_to_datetime(hint), usegmt=True)
                if canonical == hint:
                    wait = canonical
            except (ValueError, OverflowError):
                pass
    return f"; Retry-After={wait}; no retry"


def stage(dest):
    require(not os.environ.get("FINGMI_CENTRAL_LIMIT"), "Central backoff active")
    items = plan()
    dest = dest.absolute()
    require(dest.parent == dest.parent.resolve(strict=True) and not dest.is_relative_to(TV["REPO"])
            and not os.path.lexists(dest), "Choose a fresh external staging directory")
    fetch = build_opener(TV["NoRedirect"]()).open
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        work = Path(temp)
        for pin, name, url, limit in items:
            coord = JUPNP["compiler_coordinate"](name, url)
            if coord is not None:
                try:
                    body = JUPNP["read_checkout"](TV["REPO"], pin, coordinate=coord)
                except JUPNP["Refused"] as error:
                    raise ValueError(str(error)) from None
                (work / name).write_bytes(body)
                if coord in JUPNP["JAXB_RIGHTS"]:
                    print("JAXB_LOCKED_CHECKOUT COMPILER", name, len(body), pin, flush=True)
                if coord == JUPNP["ACTIVATION_COORD"]:
                    print("ACTIVATION_PINNED_CHECKOUT COMPILER", len(body), pin, flush=True)
                if coord == JUPNP["OKHTTP_COORD"]:
                    print("OKHTTP_PINNED_CHECKOUT COMPILER", len(body), pin, flush=True)
                if coord == JUPNP["ISTACK_COORD"]:
                    print("ISTACK_PINNED_CHECKOUT COMPILER", len(body), pin, flush=True)
                if coord == JUPNP["GUAVA_COORD"]:
                    print("GUAVA_PINNED_CHECKOUT COMPILER", len(body), pin, flush=True)
                if coord == JUPNP["JUNIVERSALCHARDET_COORD"]:
                    print("JUNIVERSALCHARDET_PINNED_CHECKOUT COMPILER", name, len(body), pin, flush=True)
                if coord == JUPNP["JAVAPOET_COORD"]:
                    print("JAVAPOET_PINNED_CHECKOUT COMPILER", name, len(body), pin, flush=True)
                continue
            try:
                with fetch(url, timeout=90) as response:
                    delay = backoff_receipt(response.headers, response.status)
                    require(response.geturl() == url and response.status == 200 and not delay,
                            "Unexpected response: " + name + delay)
                    body = response.read((limit << 20) + 1)
            except HTTPError as exc:
                with exc:
                    delay = backoff_receipt(exc.headers, exc.code)
                    raise ValueError(f"Blocked compiler input: {name} HTTP {exc.code}{delay}") from None
            except (URLError, TimeoutError) as exc:
                raise ValueError(f"Unavailable compiler input: {name} {type(exc).__name__}") from None
            require(len(body) <= limit << 20, "Oversized compiler input: " + name)
            (work / name).write_bytes(checked(body, pin, name))
        work.rename(dest)
    print("OPEN_TV_PREFLIGHT", len(items), "verified compiler inputs; no retries", flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("dest", type=Path)
    stage(args.parse_args().dest)
