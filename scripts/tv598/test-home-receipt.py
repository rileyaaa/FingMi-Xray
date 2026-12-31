#!/usr/bin/env python3
"""Actual current Android adapter with inert foreground/network/clock callbacks."""
from pathlib import Path
import os,subprocess,tempfile
R=Path(__file__).resolve().parents[2];ref=Path(os.environ.get('TV598_REFERENCE',R/'test-reference')).resolve()
assert subprocess.check_output(['git','-C',str(ref),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
files=sorted((ref/'scripts/standby-recovery-check/framework-fixture').rglob('*.java'))
files+=[R/'tv/overrides/tv-extension/src/main/java/com/fingmi593/policy'/(name+'.java')for name in ('NetworkObservation','ScreenWake','WarmResume')]
source=R/'tv/overrides/app/src/leanback/java/com/fingmi593/tv/TvNetworkRecovery.java';actual=source.read_text()
scenarios=('wait-success','retry','stale-success','timeout','paused','new-network','finishing','foreign-owner')
with tempfile.TemporaryDirectory(prefix='tv598-home-receipt-')as folder:
 root=Path(folder);h=root/'HomeReceiptContract.java';h.write_text((R/'scripts/tv598/HomeReceiptContract.java.in').read_text())
 def compile(p,out):subprocess.run(['javac','--release','21','-proc:none','-d',str(out),*map(str,files),str(p),str(h)],check=True,timeout=40)
 def run(out,sdk,scenario):return subprocess.run(['java','-Dfixture.sdk='+str(sdk),'-cp',str(out),'HomeReceiptContract',scenario],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
 out=root/'classes';compile(source,out)
 for sdk in (24,30,37):
  for scenario in scenarios:
   good=run(out,sdk,scenario);print(good.stdout,end='');assert good.returncode==0
 print('TV598_HOME_ASYNC_RECEIPT 24_SCENARIOS_INERT_FRAMEWORK_NOT_ANDROID_OR_HTTP')
 for name,before,after,scenario in [
  ('early-success','try { homeRefresh.run(done); }','try { homeRefresh.run(done); done.accept(true); }','timeout'),
  ('late-callback','if (homeAttempt != operation) return;','if (false) return;','stale-success'),
  ('missing-deadline','MAIN.postDelayed(homeTimeout, 35_000);','/* removed deadline */','timeout')]:
  assert actual.count(before)==1
  p=root/name/'TvNetworkRecovery.java';p.parent.mkdir();p.write_text(actual.replace(before,after));compile(p,p.parent/'classes')
  bad=run(p.parent/'classes',30,scenario);assert bad.returncode!=0 and 'AssertionError'in bad.stdout,(name,bad.stdout)
  print('TV598_HOME_RECEIPT_MUTATION_REJECTED',name)
