# Microsoft Windows Hypervisor Platform API probe. This starts no guest or vCPU.
# Reference: https://learn.microsoft.com/en-us/virtualization/api/hypervisor-platform/funcs/whvgetcapability
# Reference: https://learn.microsoft.com/en-us/virtualization/api/hypervisor-platform/funcs/whvpartitionpropertydatatypes
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class WhpProbe {
  [DllImport("WinHvPlatform.dll", ExactSpelling=true)]
  public static extern int WHvGetCapability(uint code, out int value, uint size, out uint written);
  [DllImport("WinHvPlatform.dll", ExactSpelling=true)]
  public static extern int WHvCreatePartition(out IntPtr partition);
  [DllImport("WinHvPlatform.dll", ExactSpelling=true)]
  public static extern int WHvSetPartitionProperty(IntPtr partition, uint code, ref uint value, uint size);
  [DllImport("WinHvPlatform.dll", ExactSpelling=true)]
  public static extern int WHvSetupPartition(IntPtr partition);
  [DllImport("WinHvPlatform.dll", ExactSpelling=true)]
  public static extern int WHvDeletePartition(IntPtr partition);
}
'@
function HResult([int]$value) { return ('0x{0:X8}' -f ([long]$value -band 0xffffffffL)) }
$report = @{
  state = 'WHP_CAPABILITY_ONLY_NOT_MUMU_OR_ANDROID_OR_APP_PASS'
  observedUtc = [DateTime]::UtcNow.ToString('o')
  image = $env:ImageOS
  imageVersion = $env:ImageVersion
  scope = 'Query the installed Microsoft API; if advertised, create/configure/delete one empty partition. No guest memory, vCPU, guest execution, software download/install, feature/security/driver changes, personal device or Freestyle access.'
  partitionCleanup = 'NOT_CREATED'
  sources = @(
    'https://learn.microsoft.com/en-us/virtualization/api/hypervisor-platform/funcs/whvgetcapability',
    'https://learn.microsoft.com/en-us/virtualization/api/hypervisor-platform/funcs/whvpartitionpropertydatatypes',
    'https://learn.microsoft.com/en-us/virtualization/api/hypervisor-platform/funcs/whvsetuppartition'
  )
}
$partition = [IntPtr]::Zero
try {
  $present = 0
  [uint32]$written = 0
  $hr = [WhpProbe]::WHvGetCapability(0, [ref]$present, 4, [ref]$written)
  $report.capabilityHResult = HResult $hr
  $report.bytesWritten = $written
  $report.hypervisorPresent = ($hr -eq 0 -and $written -eq 4 -and $present -ne 0)
  if ($report.hypervisorPresent) {
    $hr = [WhpProbe]::WHvCreatePartition([ref]$partition)
    $report.createHResult = HResult $hr
    if ($hr -eq 0 -and $partition -ne [IntPtr]::Zero) {
      [uint32]$count = 1
      $hr = [WhpProbe]::WHvSetPartitionProperty($partition, 0x00001fff, [ref]$count, 4)
      $report.processorCountHResult = HResult $hr
      if ($hr -eq 0) {
        $hr = [WhpProbe]::WHvSetupPartition($partition)
        $report.setupHResult = HResult $hr
        $report.emptyPartitionSetupSucceeded = ($hr -eq 0)
      }
    }
  }
} catch {
  $report.probeExceptionType = $_.Exception.GetType().FullName
} finally {
  if ($partition -ne [IntPtr]::Zero) {
    try {
      $hr = [WhpProbe]::WHvDeletePartition($partition)
      $report.deleteHResult = HResult $hr
      $report.partitionCleanup = $(if ($hr -eq 0) { 'DELETED' } else { 'DELETE_FAILED' })
    } catch { $report.partitionCleanup = 'DELETE_EXCEPTION' }
  }
  $report | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 "$env:RUNNER_TEMP\windows-whp-capability.json"
  $report | ConvertTo-Json -Depth 6
}
if ($report.partitionCleanup -in @('DELETE_FAILED','DELETE_EXCEPTION')) { throw 'EMPTY_PARTITION_CLEANUP_FAILED' }
