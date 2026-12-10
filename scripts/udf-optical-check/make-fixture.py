# SPDX-License-Identifier: GPL-3.0-only
"""Generate harmless optical directory fixtures: no movie, encrypted data, or network."""
from io import BytesIO
from pathlib import Path
import sys
import random
import time


def main():
    wheel, output = sys.argv[1:]
    sys.path.insert(0, wheel)
    # Pin all generated descriptor timestamps so two builds are byte-identical.
    time.time = lambda: 1_700_000_000.0
    random.seed(593)  # Test fixture IDs only, never used for a credential.
    import pycdlib

    def file(iso, content, iso_path, udf_path):
        iso.add_fp(BytesIO(content), len(content), iso_path=iso_path, udf_path=udf_path)

    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=3, vol_ident="FINGMI_UDF_FIXTURE", udf="2.60")
    iso.add_directory("/BDMV", udf_path="/BDMV")
    iso.add_directory("/BDMV/STREAM", udf_path="/BDMV/STREAM")
    iso.add_directory("/VIDEO_TS", udf_path="/VIDEO_TS")
    file(iso, b"unprotected Blu-ray marker\n", "/BDMV/INDEX.BDM;1", "/BDMV/index.bdmv")
    file(iso, bytes((i * 131 + (i >> 5)) & 255 for i in range(38009)),
         "/BDMV/STREAM/CLIP.M2T;1", "/BDMV/STREAM/00001.m2ts")
    file(iso, b"unprotected DVD marker\n", "/VIDEO_TS/VIDEO_TS.IFO;1", "/VIDEO_TS/VIDEO_TS.IFO")
    iso.write(str(Path(output)))
    iso.close()


if __name__ == "__main__":
    main()
