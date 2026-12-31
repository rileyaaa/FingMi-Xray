"""Format only module-relative PCs and bounded native tombstone labels for our test process."""
import re

PACKAGE = "com.fongmi.android.tv"
MAX_LOG = 256 * 1024
# Android logcat -v threadtime output; do not interpret arbitrary main-buffer messages.
LOG_LINE = re.compile(r"[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}\s+[0-9]+\s+[0-9]+\s+F DEBUG\s*:\s?(.*)")
BEGIN = "*** *** *** *** *** *** *** *** *** *** *** *** *** *** *** ***"
PID = re.compile(r"pid: ([1-9][0-9]{0,9}), tid: [1-9][0-9]{0,9}, name: [^>\r\n]{1,80} >>> ([A-Za-z0-9_.:]{1,120}) <<<")
SIGNAL = re.compile(r"signal (4|6|7|11|31) \((SIGILL|SIGABRT|SIGBUS|SIGSEGV|SIGSYS)\), code -?[0-9]{1,4} \(([A-Z0-9_]{1,24})\), fault addr (0x[a-fA-F0-9]{1,16}|-+)(?:\s.*)?")
ABI = re.compile(r"ABI: '(arm64|arm|x86_64|x86)'")
FRAME = re.compile(r"#[0-9]{2}\s+pc\s+([a-fA-F0-9]{8}|[a-fA-F0-9]{16})\s+([A-Za-z0-9_+.!/=@~%-]{1,512})(?:\s.*)?")
BUILDID = re.compile(r"\(BuildId: ([a-fA-F0-9]{16}|[a-fA-F0-9]{32}|[a-fA-F0-9]{40})\)\s*$")
MODULES = {"libgojni.so": "GO", "libndk_translation.so": "TRANSLATOR", "libnativebridge.so": "NATIVE_BRIDGE",
           "libc.so": "LIBC", "linker": "LINKER", "linker64": "LINKER64", "libart.so": "ART",
           "libandroid_runtime.so": "ANDROID", "liblog.so": "LOG"}
SIGNALS = {"4":"SIGILL", "6":"SIGABRT", "7":"SIGBUS", "11":"SIGSEGV", "31":"SIGSYS"}
CODES = frozenset({"ILL_ILLOPC", "ILL_ILLOPN", "ILL_ILLADR", "ILL_ILLTRP", "ILL_PRVOPC", "ILL_PRVREG",
                  "SEGV_MAPERR", "SEGV_ACCERR", "SEGV_MTEAERR", "SEGV_MTESERR", "BUS_ADRALN",
                  "BUS_ADRERR", "BUS_OBJERR", "SI_TKILL", "SI_USER", "SI_KERNEL", "SYS_SECCOMP"})
FIXED_FUNCTIONS = {"runtime.vdsoFindVersion":"GO_VDSO_VERSION", "runtime.rt0_go":"GO_STARTUP",
                   "runtime.abort":"GO_ABORT", "JNI_OnLoad":"JNI_ONLOAD",
                   "_cgo_wait_runtime_init_done":"CGO_WAIT_RUNTIME", "_rt0_arm64_linux_lib":"GO_SHARED_CTOR",
                   "_rt0_arm_linux_lib":"GO_SHARED_CTOR"}
FUNC = re.compile(r"\(([A-Za-z0-9_.$/]{1,96})(?:\+[0-9]{1,9})?\)")


def classify(text, expected_pid, *, core=False, fresh_private_probe=False, draft=False):
    """Drop provenance values, paths, registers, addresses and messages; accept one exact scoped record."""
    if type(text) is not str or len(text)>MAX_LOG or (not fresh_private_probe and
            (type(expected_pid) is not str or not re.fullmatch(r"[1-9][0-9]{0,9}",expected_pid))):
        return ()
    chunks=[]
    for line in text.splitlines():
        if len(line)>1024:continue
        m=LOG_LINE.fullmatch(line)
        if m is None:continue
        message=m[1].strip()
        if message==BEGIN:
            chunks.append([])
        elif chunks:
            chunks[-1].append(message)
    if draft and core:return ()
    name=PACKAGE+(":fingmi_xray" if core else ":fingmi_draft" if draft else "")
    owned=[]
    for group in chunks:
        headers=[m.groups() for x in group if (m:=PID.fullmatch(x))]
        owner=(len(headers)==1 and headers[0][1]==name and
               (fresh_private_probe or headers[0][0]==expected_pid))
        if owner:owned.append(group)
    if len(owned)!=1:return ()
    (record,)=owned
    signals=[m.groups() for x in record if (m:=SIGNAL.fullmatch(x))]
    if len(signals)!=1 or SIGNALS[signals[0][0]]!=signals[0][1]:return ()
    _,signal,code,fault=signals[0]
    abi=[m[1] for x in record if (m:=ABI.fullmatch(x))]
    out=[f"NATIVE_OWNED {signal} {code if code in CODES else 'CODE_OTHER'}"]
    if fault.startswith("0x") and int(fault,16)<4096:out.append("NATIVE_FAULT_NULL_PAGE")
    if len(abi)==1:out.append("NATIVE_TOMBSTONE_ABI "+abi[0].upper())
    frames=[(x,m) for x in record if (m:=FRAME.fullmatch(x))]
    for i,(line,m) in enumerate(frames[:8]):
        pc,path=m.groups()
        value=int(pc,16)
        component=MODULES.get(re.split(r"[/!]",path)[-1])
        # Never print registers or unbounded absolute pseudo-PCs. Real exact
        # module vaddrs in this build are small; unresolved rows stay unlabeled.
        if component is None or value>=1<<30:continue
        build=BUILDID.search(line)
        funcs=[FIXED_FUNCTIONS[part] for part in FUNC.findall(line) if part in FIXED_FUNCTIONS]
        out.append(f"NATIVE_FRAME {i:02d} {component} pc={value:08x} id="+(build[1].lower() if build else "UNAVAILABLE")+
                   (" mark="+funcs[0] if len(funcs)==1 else ""))
    return tuple(out)

def new_draft_crash(before, after):
    """Only newly appended crash records in a private disposable app test."""
    if not all(type(x) is str and len(x)<=MAX_LOG for x in (before,after)):return ()
    if not after.startswith(before):return ()  # rotation or ambiguous boundary
    return classify(after[len(before):],None,draft=True,fresh_private_probe=True)
