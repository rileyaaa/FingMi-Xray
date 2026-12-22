"""One prospective standard AOSP PNG camera, memory-only; no raw fallback."""
from pathlib import Path
from runpy import run_path
import struct
D=Path(__file__).parent
if "P" not in globals():
    P=run_path(str(D/"focus-bounded-logo-pair.py"))
if "F" not in globals():
    F=run_path(str(D/"logo-stock-admission.py"))
L=F["F"]["L"]

def pixels(raw,scope,index,g):
    if (type(raw) is not bytes or not P["display_shape"](g) or len(raw)<33 or
        len(raw)>L["MAX_PNG"] or not raw.startswith(L["PNG"]) or raw[8:16]!=b"\x00\x00\x00\rIHDR"
        or struct.unpack_from(">2I",raw,16)!=g):
        return False
    return L["qualification"](raw,scope.icons[index],index)

def camera(scope,serial,platform,*,clock,interfaces):
    # Uses the existing, already reviewed in-process capture reader. Never
    # falls back to alternate display/image paths if this mode is refused.
    F["admitted"](scope,serial,platform,interfaces())
    def only_png(g,absolute):
        if not P["display_shape"](g):raise ValueError("L06_PNG_LAYOUT_SCOPE")
        return F["capture"](scope,serial,platform,g,absolute,clock=clock,interfaces=interfaces)
    return only_png
