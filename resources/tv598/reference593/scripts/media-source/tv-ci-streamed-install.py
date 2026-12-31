"""Bounded status of an owned test APK's ordinary ADB streamed install."""
import re

READY="STREAM_ACKNOWLEDGED"
BANNER="Performing Streamed Install"
KNOWN=frozenset((
    "INSTALL_FAILED_ALREADY_EXISTS","INSTALL_FAILED_INVALID_APK","INSTALL_FAILED_TEST_ONLY",
    "INSTALL_FAILED_NO_MATCHING_ABIS","INSTALL_FAILED_OLDER_SDK","INSTALL_FAILED_MISSING_SHARED_LIBRARY",
    "INSTALL_FAILED_INSUFFICIENT_STORAGE","INSTALL_FAILED_UPDATE_INCOMPATIBLE",
    "INSTALL_PARSE_FAILED_BAD_MANIFEST","INSTALL_PARSE_FAILED_NO_CERTIFICATES",
    "INSTALL_FAILED_VERIFICATION_FAILURE","INSTALL_FAILED_VERIFICATION_TIMEOUT",
))

def status(res):
    code,out=getattr(res,"returncode",None),getattr(res,"stdout",None)
    # The standard runner combines stderr into stdout. Raw output can contain
    # an APK path, so decisions are finite and raw messages never returned.
    if type(code) is not int or type(out) is not str or len(out)>8192:
        return "RESPONSE_INVALID"
    if code!=0:
        errors=set(re.findall(r'(?<![A-Z0-9_])INSTALL_(?:PARSE_)?FAILED_[A-Z0-9_]{1,60}\b',out))
        if len(errors)==1 and errors<=KNOWN:return next(iter(errors))
        return "ADB_REJECTED"
    lines=out.replace("\r\n","\n").rstrip("\n").split("\n")
    if lines in (["Success"],[BANNER,"Success"]):return READY
    return "ACK_UNRECOGNIZED"
