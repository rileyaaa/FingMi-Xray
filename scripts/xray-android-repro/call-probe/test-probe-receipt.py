"""Host protocol controls: no Android, no raw instrumentation output or addresses."""
from pathlib import Path
import runpy
from types import SimpleNamespace

R=runpy.run_path(str(Path(__file__).with_name("probe-receipt.py")))
CLASSIFY=R["classify"]
FIT=lambda phase:f"INSTRUMENTATION_STATUS: phase={phase}\nINSTRUMENTATION_STATUS_CODE: 1\n"
END='INSTRUMENTATION_RESULT: result=VERIFIED\nINSTRUMENTATION_CODE: -1\n'
CRASH='INSTRUMENTATION_RESULT: shortMsg=Process crashed.\nINSTRUMENTATION_CODE: 0\n'
count=0
for mode,sequence in R["MODES"].items():
    transcript=''.join(map(FIT,sequence))
    variants=[(transcript+END,0,"VERIFIED",sequence[-1]),
              (transcript+END,1,"COMMAND_FAILED",sequence[-1]),
              (transcript+END+CRASH,0,"PROTOCOL_REFUSED",sequence[-1]),
              (transcript.replace("STATUS_CODE: 1","STATUS_CODE: 0",1)+END,0,"PROTOCOL_REFUSED","NOT_RUN"),
              (transcript+"onError: commandError=false provider withheld\n",0,"COMMAND_FAILED","NOT_RUN")]
    for i in range(1,len(sequence)):
        part=''.join(map(FIT,sequence[:i]))
        variants.extend([(part+END,0,"PROTOCOL_REFUSED",sequence[i-1]),(part+CRASH,0,"PROCESS_CRASH",sequence[i-1])])
    for raw,rc,verdict,phase in variants:
        result=CLASSIFY(mode,SimpleNamespace(returncode=rc,stdout=raw))
        assert result==(verdict,phase),(mode,result,verdict,phase)
        count+=1
print(f"BRIDGE_WIRE_ORDER {count}/{count}; only finite phase boundary is reported")
