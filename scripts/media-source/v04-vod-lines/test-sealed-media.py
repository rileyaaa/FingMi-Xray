"""Authenticated synthetic V04 fixture input, independent of FFmpeg/ADB/network."""
import os
from pathlib import Path
import runpy
import shutil
import tempfile

here=Path(__file__).resolve().parent
C=runpy.run_path(str(here/"line-catalog.py"))
fixed=here/"sealed"
assets=C["sealed_media"]()
assert tuple(assets)==C["GOOD"] and sum(map(len,assets.values()))==994490
for ix,variant in enumerate(("bad-byte","missing","extra","sym-file","directory-alias","hard-link","fifo","wrong-size","swapped")):
    with tempfile.TemporaryDirectory(prefix="v04-local-seal-") as td:
        root=Path(td).resolve(); sample=root/"media"; shutil.copytree(fixed,sample)
        first,second=tuple(sample/name for name,*_ in C["SEALED"][:2])
        input_dir=sample
        if variant=="missing":first.unlink()
        if variant=="extra":(sample/"irrelevant.bin").write_bytes(b"synthetic")
        if variant=="sym-file":first.unlink(); first.symlink_to(fixed/first.name)
        if variant=="directory-alias":input_dir=root/"alias"; input_dir.symlink_to(sample,target_is_directory=True)
        if variant=="hard-link":os.link(first,root/first.name)
        if variant=="fifo":first.unlink(); os.mkfifo(first)
        if variant=="bad-byte":
            data=bytearray(first.read_bytes());data[-1]^=1;first.write_bytes(data)
        if variant=="wrong-size":first.write_bytes(first.read_bytes()+b"\0")
        if variant=="swapped":
            a,b=first.read_bytes(),second.read_bytes();first.write_bytes(b);second.write_bytes(a)
        try:C["sealed_media"](input_dir)
        except C["NotWitnessed"] as err:
            code=("V04_SEALED_DIGEST","V04_SEALED_FILE_SET","V04_SEALED_FILE_SET","V04_SEALED_FILE_TYPE",
                  "V04_SEALED_DIRECTORY","V04_SEALED_FILE_TYPE","V04_SEALED_FILE_TYPE","V04_SEALED_FILE_TYPE","V04_SEALED_FILE_TYPE")[ix]
            assert str(err)==code,(variant,str(err))
        else:raise AssertionError(variant)
print("V04_AUTHORED_MEDIA_SEAL 10/10; three clean exact checkout clips, 9 rejected mutations; no tools/network/Android")
