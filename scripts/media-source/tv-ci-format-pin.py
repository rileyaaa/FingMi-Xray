"""Pinned ordinary grayscale format-control asset, never user media."""
import base64
import hashlib
import json
from pathlib import Path

PACK=(36788,"81cd478cb95ef3b4e66a7df4923239ed6df012efc6266e8dc3fe9f325b959d2e")
CASES={
    "AV1":(10731,"27a431baf6149ad28df6aa92f1f77d48f2062c959e267df73d450fda6d326bdd"),
    "H264":(16654,"76c8677936fb2065b68946bb03000706a1e43c343a5a031afe5dda8be2f3e41f"),
}

def take(ok):
    if not ok:raise ValueError("FORMAT_PIN_UNWITNESSED")

def unique(pairs):
    entries=dict(pairs)
    take(len(entries)==len(pairs))
    return entries

def load(folder,kind):
    take(kind in CASES)
    path=Path(folder)/"ordinary-av1-neutral-control.json"
    take(path.is_file() and not path.is_symlink())
    with path.open("rb") as handle:raw=handle.read(PACK[0]+1)
    take((len(raw),hashlib.sha256(raw).hexdigest())==PACK)
    info=json.loads(raw.decode("ascii"),object_pairs_hook=unique)
    take(set(info)=={"schema","ms","phase_at","cases"} and
         (info["schema"],info["ms"],info["phase_at"])==(1,36000,18000) and set(info["cases"])==set(CASES))
    row=info["cases"][kind]
    take(set(row)=={"size","sha256","payload"} and (row["size"],row["sha256"])==CASES[kind])
    raw=base64.b64decode(row["payload"].encode("ascii"),validate=True)
    take(raw.startswith(bytes.fromhex("1a45dfa3")) and (len(raw),hashlib.sha256(raw).hexdigest())==CASES[kind])
    return raw
