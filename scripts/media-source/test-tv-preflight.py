"""Replay the actual preflight without opening a network connection."""
from io import BytesIO
import os
from pathlib import Path
import runpy
import sys
import tempfile
from unittest.mock import patch
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
preflight = runpy.run_path(str(HERE / "tv-preflight.py"))
stage, require = preflight["stage"], preflight["require"]
items = preflight["plan"]()
sources = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
require(sources, "Provide one or more flat directories containing the locked input files")
paths = [next((root / name for root in sources if (root / name).is_file()), None)
         for _, name, _, _ in items]
require(all(paths), "Incomplete preflight fixtures")


# Untrusted headers must never be copied verbatim into the job log.
WHEN = "Mon, 14 Dec 2026 20:15:00 GMT"
BACKOFFS = {
    "429": (429, None, "unspecified"),
    "wait": (429, "120", "120s"),
    "date": (503, WHEN, WHEN),
    "invalid": (429, "later fixture-value", "unrecognized"),
    "impossible": (429, "Mon, 31 Feb 2026 20:15:00 GMT", "unrecognized"),
    "backoff": (200, "60", "60s"),
}


class Offline:
    def __init__(self, scenario):
        self.scenario = scenario
        self.seen = 0

    def open(self, url, timeout):
        index = self.seen
        self.seen += 1
        require(timeout == 90 and url == items[index][2], "Changed request order or URL")
        mode = self.scenario if index == 1 else "normal"
        status, hint, _ = BACKOFFS.get(mode, (404 if mode == "404" else 200, None, None))
        headers = {} if hint is None else {"Retry-After": hint}
        if status != 200:
            raise HTTPError(url, status, "test", headers, None)
        result = BytesIO(b"damaged" if mode == "damaged" else paths[index].read_bytes())
        result.geturl = lambda: "https://fixture.invalid" if mode == "redirect" else url
        result.status = 200
        result.headers = headers
        return result


with tempfile.TemporaryDirectory() as root:
    root = Path(root)
    out = root / "inputs"
    failures = {"404": "HTTP 404", "damaged": "SHA-256", "redirect": "response", "limited": "backoff"}
    failures.update({mode: "response" if status == 200 else f"HTTP {status}"
                     for mode, (status, _, _) in BACKOFFS.items()})
    for mode, reason in failures.items():
        fixture = Offline(mode)
        with patch.dict(stage.__globals__, build_opener=lambda _: fixture), patch.dict(
                os.environ, FINGMI_CENTRAL_LIMIT="1" if mode == "limited" else ""):
            try:
                stage(out)
            except ValueError as error:
                require(reason in str(error) and (mode == "limited" or items[1][1] in str(error)),
                        "Missing file or failure detail")
                if mode in BACKOFFS:
                    expected = BACKOFFS[mode][2]
                    require(str(error).endswith(f"; Retry-After={expected}; no retry")
                            and "fixture-value" not in str(error), "Missing or unsafe backoff receipt")
            else:
                raise AssertionError("Unverified inputs accepted")
            require(fixture.seen == (0 if mode == "limited" else 2) and not list(root.iterdir()),
                    "Retried, skipped or exposed a partial classpath")
    fixture = Offline("normal")
    with patch.dict(stage.__globals__, build_opener=lambda _: fixture), patch.dict(
            os.environ, FINGMI_CENTRAL_LIMIT=""):
        stage(out)
        require(fixture.seen == len(items) and sorted(p.name for p in out.iterdir()) ==
                sorted(row[1] for row in items), "Not exactly one copy per input")
    # Drive the same consumer that failed after the native build. A subsequent
    # edit to the staged file must still be rejected by its own hash check.
    consume = preflight["TV"]["app_inputs"]
    dest = root / "classes"
    dest.mkdir()
    require(len(consume(out, dest, set())) == 10, "DLNA compiler closure")
    bad = out / items[0][1]
    bad.write_bytes(b"changed")
    try:
        consume(out, dest, set())
    except ValueError as error:
        require("Wrong SHA-256" in str(error) and bad.name in str(error), "Inconsistent second check")
    else:
        raise AssertionError("Changed input accepted")
    total = len(failures) + 1
    print(f"TV_PREFLIGHT_OFFLINE 122/122 single fetch, DLNA recheck, {total}/{total} failures stopped")
