"""Strict result query for the optional synthetic Xray binding witness."""
from typing import NamedTuple

COMMON = ("RESOLVE_ENTER", "RESOLVE_RETURN", "SEQ_ENTER", "SEQ_RETURN", "INIT_ENTER", "INIT_RETURN")
MODES = {"INIT": COMMON, "VERSION": (*COMMON,"VERSION_ENTER","VERSION_RETURN"),
         "CHECK": (*COMMON,"CHECK_ENTER","CHECK_RETURN"),
         "TRUST": (*COMMON,"TRUST_ENTER","TRUST_RETURN_NOT_REQUIRED")}
ALLOWED = ("REFUSED","BINDING_UNAVAILABLE","LINKAGE_ERROR","TARGET_EXCEPTION")
CRASH = ("RESULT: shortMsg=Process crashed.", "CODE: 0")

class Evidence(NamedTuple):
    result: str
    boundary: str


def classify(mode, result):
    if mode not in MODES or type(result.stdout) is not str or len(result.stdout)>16*1024:
        return Evidence("PROTOCOL_REFUSED","NOT_RUN")
    lines=[x.removesuffix("\r") for x in result.stdout.split("\n")]
    if any(x.startswith("onError: commandError=") for x in lines):
        return Evidence("COMMAND_FAILED","NOT_RUN")
    raw=tuple(x.removeprefix("INSTRUMENTATION_") for x in lines if x.startswith("INSTRUMENTATION_"))
    phases=[]
    for expected in MODES[mode]:
        if raw[:2]!=("STATUS: phase="+expected, "STATUS_CODE: 1"):break
        phases.append(expected)
        raw=raw[2:]
    last=phases[-1] if phases else "NOT_RUN"
    if raw==CRASH:
        return Evidence("PROCESS_CRASH",last)
    if result.returncode != 0:
        return Evidence("COMMAND_FAILED",last)
    if raw==("RESULT: result=VERIFIED", "CODE: -1") and tuple(phases)==MODES[mode]:
        return Evidence("VERIFIED",last)
    for refused in ALLOWED:
        if raw==("RESULT: result="+refused, "CODE: 0"):
            return Evidence(refused,last)
    return Evidence("PROTOCOL_REFUSED",last)
