# Approved official MuMu project-CI installation. Only the reviewed first Install now button may be clicked.
param([switch]$Install)
$ErrorActionPreference = 'Stop'
$directory = Join-Path $env:RUNNER_TEMP 'mumu-observation'
New-Item -ItemType Directory -Path $directory | Out-Null
$installer = Join-Path $env:RUNNER_TEMP 'mumu-official-bootstrap.exe'
$entry = 'https://api.mumuplayer.com/api/dl/win?channel=gw-win-download'
Invoke-WebRequest -Uri $entry -OutFile $installer -MaximumRedirection 5
$hash = (Get-FileHash -Algorithm SHA256 $installer).Hash.ToLowerInvariant()
if ($hash -ne 'ddc58f4c6e51f90cdb789d2efdc73538709f895b783f6b2099272c48ce71794f' -or (Get-Item $installer).Length -ne 6302104) { throw 'OFFICIAL_BOOTSTRAP_BYTES_CHANGED' }
$signature = Get-AuthenticodeSignature $installer
$version = (Get-Item $installer).VersionInfo
$report = @{
  state = 'OFFICIAL_INSTALLER_UI_OBSERVATION_NOT_INSTALLED_OR_COMPATIBLE'
  sha256 = $hash
  bytes = (Get-Item $installer).Length
  source = $entry
  signatureStatus = [string]$signature.Status
  signer = $signature.SignerCertificate.Subject
  signerThumbprint = $signature.SignerCertificate.Thumbprint
  company = $version.CompanyName
  fileVersion = $version.FileVersion
  productVersion = $version.ProductVersion
  userInteractive = [Environment]::UserInteractive
  scope = 'User authorized official MuMu terms/privacy for this project temporary cloud CI only. No personal account, payment, personal node, image/translator redistribution, disabling security or Freestyle. This probe observes the first setup screen without clicking anything.'
  observations = @()
}
$report | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 (Join-Path $directory 'installer-observation.json')
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch '(?i)NetEase|网易') { throw 'OFFICIAL_VENDOR_SIGNATURE_NOT_VERIFIED' }
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Drawing,System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class MuMuObservedWindow {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);
}
'@
function ReviewedScreenHash($bitmap) {
  $bytes = [byte[]]::new(540*340*3)
  $offset = 0
  for ($y=60; $y -lt 400; $y++) {
    for ($x=50; $x -lt 590; $x++) {
      $pixel = $bitmap.GetPixel($x,$y)
      $bytes[$offset++]=$pixel.R; $bytes[$offset++]=$pixel.G; $bytes[$offset++]=$pixel.B
    }
  }
  return [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
}
$report.installRequested = [bool]$Install
$report.installClicked = $false
$report.state = $(if ($Install) { 'APPROVED_OFFICIAL_INSTALLATION_OBSERVATION_NOT_EMULATOR_ACCEPTANCE' } else { $report.state })
$report.scope = 'Authorized temporary official MuMu CI only. Click only the exact visually reviewed initial Install now screen once. Never click further account, payment, terms, security or optional prompts. Record subsequent windows for review; no image or translation library redistribution.'
function SecuritySnapshot {
  $value=@{}
  try {
    $guard=Get-CimInstance -Namespace 'root\Microsoft\Windows\DeviceGuard' -ClassName Win32_DeviceGuard
    $value.vbs=$guard.VirtualizationBasedSecurityStatus
    $value.running=@($guard.SecurityServicesRunning)
    $value.configured=@($guard.SecurityServicesConfigured)
  } catch { $value.guard='QUERY_UNAVAILABLE' }
  try {
    $defender=Get-MpComputerStatus
    $value.antivirus=$defender.AntivirusEnabled
    $value.realtime=$defender.RealTimeProtectionEnabled
    $value.mode=$defender.AMRunningMode
    $value.serviceEnabled=$defender.AMServiceEnabled
    $value.tamperProtected=$defender.IsTamperProtected
    $value.engineVersion=$defender.AMEngineVersion
    $value.productVersion=$defender.AMProductVersion
    $value.signaturesUpdated=[string]$defender.AntivirusSignatureLastUpdated
    $value.sampleUtc=[DateTime]::UtcNow.ToString('o')
  } catch { $value.defender='QUERY_UNAVAILABLE' }
  return $value
}
$report.securityBefore=SecuritySnapshot
$started = [DateTime]::Now
$process = Start-Process -FilePath $installer -PassThru
$owned = [System.Collections.Generic.HashSet[int]]::new()
[void]$owned.Add($process.Id)
try {
  for ($sample=0; $sample -lt $(if ($Install) { 18 } else { 3 }); $sample++) {
    Start-Sleep -Seconds $(if ($sample -lt 2) { 12 } else { 20 })
    $processes = @(Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CreationDate)
    for ($round=0; $round -lt 6; $round++) {
      foreach ($item in $processes) {
        if ($item.CreationDate -ge $started.AddSeconds(-1) -and ($owned.Contains([int]$item.ParentProcessId) -or $item.Name -match '(?i)^(mumu|nemu)')) { [void]$owned.Add([int]$item.ProcessId) }
      }
    }
    $observation = @{ sample=$sample; elapsedSeconds=([DateTime]::Now-$started).TotalSeconds; processes=@(); windows=@() }
    foreach ($item in $processes) {
      if ($owned.Contains([int]$item.ProcessId)) { $observation.processes += @{ id=$item.ProcessId; parent=$item.ParentProcessId; name=$item.Name } }
    }
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $windows = $root.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.Condition]::TrueCondition)
    foreach ($window in $windows) {
      try {
        $current = $window.Current
        if (-not $owned.Contains($current.ProcessId)) { continue }
        $bounds = $current.BoundingRectangle
        $row = @{ name=$current.Name; class=$current.ClassName; process=$current.ProcessId; bounds=@($bounds.X,$bounds.Y,$bounds.Width,$bounds.Height); controls=@() }
        $nodes = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
        for ($i=0; $i -lt [Math]::Min($nodes.Count,160); $i++) {
          $node=$nodes.Item($i).Current; $text=$node.Name
          if ($text.Length -gt 500) { $text=$text.Substring(0,500) }
          $row.controls += @{ name=$text; id=$node.AutomationId; class=$node.ClassName; type=$node.ControlType.ProgrammaticName; enabled=$node.IsEnabled; offscreen=$node.IsOffscreen; bounds=@($node.BoundingRectangle.X,$node.BoundingRectangle.Y,$node.BoundingRectangle.Width,$node.BoundingRectangle.Height) }
        }
        if ($bounds.Width -gt 200 -and $bounds.Height -gt 100 -and $bounds.Width -le 4096 -and $bounds.Height -le 2160 -and $bounds.X -ge 0 -and $bounds.Y -ge 0) {
          $file='setup-'+$sample+'-'+$current.ProcessId+'.png'
          $bitmap=[System.Drawing.Bitmap]::new([int]$bounds.Width,[int]$bounds.Height)
          $graphics=[System.Drawing.Graphics]::FromImage($bitmap)
          try {
            $graphics.CopyFromScreen([int]$bounds.X,[int]$bounds.Y,0,0,$bitmap.Size)
            $bitmap.Save((Join-Path $directory $file),[System.Drawing.Imaging.ImageFormat]::Png)
            $row.screenshot=$file
            if ($Install -and -not $report.installClicked -and $sample -ge 1 -and $current.Name -eq 'MuMuPlayer' -and $current.ClassName -eq 'PageTab' -and $bounds.Width -eq 640 -and $bounds.Height -eq 440) {
              $row.reviewedScreenHash = ReviewedScreenHash $bitmap
              if ($row.reviewedScreenHash -eq 'd73bc9d1885376620b2980c7de679bf0ce6d5c786a47ec98c24b05b97b86965d') {
                $handle = [IntPtr]$current.NativeWindowHandle
                [void][MuMuObservedWindow]::SetForegroundWindow($handle)
                Start-Sleep -Milliseconds 500
                $graphics.CopyFromScreen([int]$bounds.X,[int]$bounds.Y,0,0,$bitmap.Size)
                if ([MuMuObservedWindow]::GetForegroundWindow() -eq $handle -and (ReviewedScreenHash $bitmap) -eq $row.reviewedScreenHash) {
                  # Center of Install now, visually reviewed in run 52899042359.
                  [void][MuMuObservedWindow]::SetCursorPos([int]$bounds.X+320,[int]$bounds.Y+281)
                  [MuMuObservedWindow]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
                  [MuMuObservedWindow]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
                  $report.installClicked = $true
                  $report.clickedSample = $sample
                  $report.clickedControl = 'Install now on byte-identical reviewed 640x440 initial screen'
                }
              }
            }
          } finally { $graphics.Dispose();$bitmap.Dispose() }
        }
        $observation.windows += $row
      } catch { $observation.windowObservationException=$_.Exception.GetType().FullName }
    }
    $report.observations += $observation
    $report | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 (Join-Path $directory 'installer-observation.json')
    if ($Install -and $sample -ge 10 -and @($observation.windows | Where-Object { $_.class -eq 'ShellWindow' -and @($_.controls | Where-Object { $_.name -eq 'nemudisplay' }).Count -gt 0 }).Count -gt 0) { break }
  }
  $report.securityAfterInstall=SecuritySnapshot
  foreach ($flag in @('antivirus','realtime')) {
    if ($report.securityBefore[$flag] -eq $true -and $report.securityAfterInstall[$flag] -eq $false) { throw 'INSTALLER_SECURITY_CHANGE_OBSERVED_TEST_STOPPED' }
  }
  if ($report.securityBefore.vbs -eq 2 -and $report.securityAfterInstall.vbs -ne 2) { throw 'INSTALLER_VBS_CHANGE_OBSERVED_TEST_STOPPED' }
  if ($Install -and $report.installClicked) {
    & (Join-Path $PSScriptRoot 'mumu-runtime-observe.ps1')
    if ($env:TV598_MUMU_TARGET_ANDROID -eq '12') {
      & (Join-Path $PSScriptRoot 'mumu-android12.ps1')
      $report.securityAfterEngine=SecuritySnapshot
      foreach ($flag in @('antivirus','realtime')) {
        if ($report.securityBefore[$flag] -eq $true -and $report.securityAfterEngine[$flag] -eq $false) { throw 'ENGINE_SECURITY_CHANGE_OBSERVED_TEST_STOPPED' }
      }
      if ($report.securityBefore.vbs -eq 2 -and $report.securityAfterEngine.vbs -ne 2) { throw 'ENGINE_VBS_CHANGE_OBSERVED_TEST_STOPPED' }
    }
    if ($env:TV598_MUMU_CONTROL_ROOT -and $env:TV598_MUMU_ADB -and $env:TV598_MUMU_SERIAL) {
      & python -I -B -X utf8 (Join-Path $PSScriptRoot 'android-mumu-native-input.py') $env:TV598_MUMU_CONTROL_ROOT $env:TV598_MUMU_PAIR_ROOT $env:TV598_MUMU_REFERENCE (Join-Path $directory 'native-input-results')
      if ($LASTEXITCODE -ne 0) { throw 'MUMU_COMPARISON_DRIVER_INCOMPLETE' }
    }
  }
  $report.installedProducts = @()
  foreach ($registryPath in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*')) {
    foreach ($product in @(Get-ItemProperty $registryPath -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match '(?i)mumu|nemu' })) {
      $report.installedProducts += @{ name=$product.DisplayName; version=$product.DisplayVersion; publisher=$product.Publisher; location=$product.InstallLocation }
    }
  }
} finally {
  # Refresh descendants after additional official engine creation and test work.
  $remaining=@(Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CreationDate)
  for ($round=0;$round -lt 6;$round++) {
    foreach ($item in $remaining) {
      if ($item.CreationDate -ge $started.AddSeconds(-1) -and ($owned.Contains([int]$item.ParentProcessId) -or $item.Name -match '(?i)^(mumu|nemu)')) { [void]$owned.Add([int]$item.ProcessId) }
    }
  }
  # Dispose only processes spawned by this signed installer in this fresh CI job.
  foreach ($id in $owned) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue }
  $report.cleanupRequested = $true
  $report.securityAfterCleanup=SecuritySnapshot
  # Read-only evidence from this fresh CI invocation; never modify Defender,
  # exclusions, services, update policy, VBS or the existing stop-on-change guard.
  $report.defenderEvents=@()
  try {
    $events=@(Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Defender/Operational';StartTime=$started} -MaxEvents 40 -ErrorAction Stop)
    foreach ($event in $events) {
      $message=[string]$event.Message
      if ($message.Length -gt 2000) { $message=$message.Substring(0,2000) }
      $report.defenderEvents += @{ id=$event.Id; timeUtc=$event.TimeCreated.ToUniversalTime().ToString('o'); message=$message }
    }
  } catch { $report.defenderEventQuery=$_.Exception.GetType().FullName }
  $report | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 (Join-Path $directory 'installer-observation.json')
  Remove-Item $installer -ErrorAction SilentlyContinue
}
Write-Output ('MUMU_OFFICIAL_INSTALLER_OBSERVED '+$report.signatureStatus+' '+$report.observations.Count+' snapshots; not emulator acceptance')
