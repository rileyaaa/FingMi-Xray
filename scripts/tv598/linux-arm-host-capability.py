#!/usr/bin/env python3
"""Read standard disposable ARM runner capability; no guest or host changes."""
import fcntl,json,os,platform,shutil,stat,sys
from pathlib import Path
report={'state':'HOST_CAPABILITY_ONLY_NOT_ANDROID_ACCEPTANCE','scope':'Standard GitHub-hosted Linux ARM runner only. No paid larger runner, package/image download, sysctl/security/module change, guest or private device access.','machine':platform.machine(),'kernel':platform.release(),'cpu_count':os.cpu_count(),'tools':{name:bool(shutil.which(name)) for name in ('qemu-system-aarch64','qemu-aarch64','adb','emulator')},'kvm':{}}
assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','NOT_DISPOSABLE_STANDARD_RUNNER'
assert report['machine'] in ('aarch64','arm64'),'NOT_ARM_HOST'
for line in Path('/proc/meminfo').read_text().splitlines():
 if line.startswith('MemTotal:'):report['memory_total_kib']=int(line.split()[1])
p=Path('/dev/kvm');report['kvm']['exists']=p.exists()
if p.exists():
 report['kvm']['character_device']=stat.S_ISCHR(p.stat().st_mode)
 fd=vm=None
 try:
  fd=os.open(p,os.O_RDWR|os.O_CLOEXEC);report['kvm']['api_version']=fcntl.ioctl(fd,0xAE00,0)
  if report['kvm']['api_version']==12:
   vm=fcntl.ioctl(fd,0xAE01,0);report['kvm']['empty_vm_created']=vm>=0
 except OSError as e:report['kvm']['error_errno']=e.errno
 finally:
  if vm is not None:os.close(vm)
  if fd is not None:os.close(fd)
report['kvm']['usable_for_empty_vm']=report['kvm'].get('empty_vm_created',False)
report['sources']=['https://blog.github.com/changelog/2026-01-29-arm64-standard-runners-are-now-available-in-private-repositories/','https://source.android.com/docs/devices/cuttlefish/get-started']
Path(sys.argv[1]).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
