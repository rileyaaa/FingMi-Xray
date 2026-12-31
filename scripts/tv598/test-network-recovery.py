#!/usr/bin/env python3
"""Current adapter against pinned inert Android callbacks; no real device/network.

The reference provides test assertions only. Its product source and old build
projection are never compiled, executed, or written by this runner.
"""
from pathlib import Path
import os,re,subprocess as sp,tempfile

ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
HERE=REF/'scripts/standby-recovery-check'
plan=re.findall(r'for v in ([0-9 ]+); do\n  for scenario in ([a-z0-9 -]+); do\n',(HERE/'replay.sh').read_text())
assert len(plan)==2 and [p[0] for p in plan]==['24 37','28 30']
production=ROOT/'tv/overrides'
files=[production/'tv-extension/src/main/java/com/fingmi593/policy'/f'{n}.java' for n in ['NetworkObservation','ScreenWake','WarmResume']]
files+=[production/'app/src/leanback/java/com/fingmi593/tv/TvNetworkRecovery.java']
fixtures=sorted((HERE/'framework-fixture').rglob('*.java'))+[HERE/'StandbyContract.java']
assert len(fixtures)==20 and all(p.is_file() and not p.is_symlink() for p in files+fixtures)
with tempfile.TemporaryDirectory(prefix='tv598-network-fixture-') as folder:
    sp.run(['javac','--release','17','-proc:none','-encoding','UTF-8','-d',folder,*map(str,files+fixtures)],check=True,timeout=40)
    cases=checks=0
    for (versions,scenarios),main in zip(plan,['StandbyContract','ForegroundLossContract']):
        for version in versions.split():
            for scenario in scenarios.split():
                args=['java','-Dfixture.sdk='+version,'-cp',folder,main,scenario]
                if main=='ForegroundLossContract':args+=['candidate']
                done=sp.run(args,text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=12)
                if done.returncode:
                    print(done.stdout[:6000]);raise SystemExit('CURRENT_NETWORK_CONTRACT_FAILED')
                found=re.findall(r'\b(?:assertions|checks)=(\d+)\b',done.stdout)
                assert len(found)==1,done.stdout[:500]
                cases+=1;checks+=int(found[0])
    print('TV598_NETWORK_RECOVERY_HOST',cases,'cases',checks,'assertions; inert framework, not Android or physical standby')
