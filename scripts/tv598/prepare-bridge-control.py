#!/usr/bin/env python3
"""Separate same-source x86_64/ARM startup control, never a TV build input."""
from pathlib import Path
import hashlib,json,subprocess,sys

reference,target=map(Path,sys.argv[1:])
subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('prepare-current-bridge.py')),str(reference),str(target)],check=True)
recipe=target/'scripts/xray-android-repro'
def replace(name,before,after):
    path=recipe/name;text=path.read_text();assert text.count(before)==1,(name,before)
    path.write_text(text.replace(before,after))
replace('replay.sh','for target in arm arm64; do','for target in arm arm64 amd64; do')
replace('replay.sh','-target=android/arm,android/arm64 ','-target=android/arm,android/arm64,android/amd64 ')
replace('check-tv.sh','for abi in armeabi-v7a arm64-v8a; do','for abi in armeabi-v7a arm64-v8a x86_64; do')
replace('check-tv.sh','if [[ $abi == arm64-v8a ]]; then arch=AArch64; else arch=ARM; fi',
        'if [[ $abi == arm64-v8a ]]; then arch=AArch64; elif [[ $abi == x86_64 ]]; then arch="Advanced Micro Devices X86-64"; else arch=ARM; fi')
p=target/'TV598_BRIDGE_SOURCE.json';record=json.loads(p.read_text())
record.update(state='THREE_ABI_DIAGNOSTIC_CONTROL_NOT_TV_INPUT_OR_ARM_EQUIVALENCE',
              change='Only add android/amd64 to the same source and locked Go 1.27.5 graph; no Go runtime patches or dependency downgrade.',
              recipe_files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(recipe.iterdir())})
p.write_text(json.dumps(record,indent=2)+'\n')
print('TV598_THREE_ABI_CONTROL_STAGED_NOT_PRODUCT')
