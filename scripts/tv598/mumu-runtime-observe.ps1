# Read only the newly installed official MuMu instance in this disposable CI VM.
$ErrorActionPreference = 'Stop'
$evidence = Join-Path $env:RUNNER_TEMP 'mumu-observation'
$receipt = @{ state='INSTALLED_RUNTIME_INSPECTION_NOT_XRAY_ACCEPTANCE'; scope='Only official installed program metadata, CLI help, own fresh ADB devices and fixed Android build properties. No account, subscription, root, security setting, image copy or app install.'; products=@(); commands=@(); android=@() }
function ObserveCommand([string]$file,[string[]]$arguments) {
  $info=[System.Diagnostics.ProcessStartInfo]::new();$info.FileName=$file;$info.UseShellExecute=$false;$info.CreateNoWindow=$true;$info.RedirectStandardOutput=$true;$info.RedirectStandardError=$true
  foreach ($argument in $arguments) { $info.ArgumentList.Add($argument) }
  $process=[System.Diagnostics.Process]::new();$process.StartInfo=$info
  try {
    [void]$process.Start();$stdout=$process.StandardOutput.ReadToEndAsync();$stderr=$process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(20000)) { $process.Kill($true);$process.WaitForExit();return @{ state='TIMEOUT'; arguments=$arguments } }
    $out=$stdout.GetAwaiter().GetResult();$err=$stderr.GetAwaiter().GetResult()
    if ($out.Length -gt 40000) { $out=$out.Substring(0,40000) };if ($err.Length -gt 4000) { $err=$err.Substring(0,4000) }
    return @{ state='RETURNED'; arguments=$arguments; exitCode=$process.ExitCode; stdout=$out; stderr=$err }
  } finally { $process.Dispose() }
}
try {
  $products=@()
  foreach ($key in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*')) {
    $products+=@(Get-ItemProperty $key -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -eq 'MuMuPlayer' -and $_.Publisher -match '(?i)netease' })
  }
  $locations=@($products.InstallLocation | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique)
  if ($locations.Count -ne 1) { throw 'OFFICIAL_INSTALL_ROOT_NOT_UNIQUE' }
  $location=$locations[0]
  $executables=@(Get-ChildItem -LiteralPath $location -Filter '*.exe' -File -Recurse -Depth 4 | Select-Object -First 300)
  $receipt.products=@($products | ForEach-Object { @{ name=$_.DisplayName; version=$_.DisplayVersion; publisher=$_.Publisher } })
  $receipt.executables=@($executables | ForEach-Object { @{ path=[IO.Path]::GetRelativePath($location,$_.FullName); size=$_.Length; version=$_.VersionInfo.FileVersion } })
  $managers=@($executables | Where-Object { $_.Name -eq 'MuMuManager.exe' })
  if ($managers.Count -eq 1) {
    $env:TV598_MUMU_MANAGER=$managers[0].FullName
    $receipt.managerHelp=ObserveCommand $managers[0].FullName @('--help')
    $receipt.managerInfo=ObserveCommand $managers[0].FullName @('info','--vmindex','all')
    $receipt.managerSubcommandHelp=@()
    foreach ($command in @('info','adb','control','setting','create','upgrade')) { $receipt.managerSubcommandHelp+=ObserveCommand $managers[0].FullName @($command,'--help') }
    $receipt.android12LaunchHelp=ObserveCommand $managers[0].FullName @('control','--version','12','launch','--help')
  }
  $adbs=@($executables | Where-Object { $_.Name -eq 'adb.exe' } | Sort-Object { if ($_.Directory.Name -eq 'nx_main') { 0 } else { 1 } }, FullName)
  $receipt.sdkAvailable=($env:ANDROID_HOME -and (Test-Path -LiteralPath $env:ANDROID_HOME))
  if ($receipt.sdkAvailable) { $receipt.sdkBuildTools=@(Get-ChildItem -LiteralPath (Join-Path $env:ANDROID_HOME 'build-tools') -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name) }
  if ($adbs.Count -eq 0) { $receipt.adbState='NO_INCLUDED_ADB_FOUND';return }
  $adb=$adbs[0].FullName;$receipt.adbRelativePath=[IO.Path]::GetRelativePath($location,$adb)
  # Tool existence is independent of the default15 guest booting. Android12
  # provisioning may use the official main UI without testing that guest.
  $env:TV598_MUMU_ADB=$adb
  $receipt.commands+=ObserveCommand $adb @('version')
  $devices=ObserveCommand $adb @('devices');$receipt.commands+=$devices
  # A fresh ADB daemon can first list an otherwise booting guest as offline.
  for ($attempt=0; $attempt -lt 18 -and $devices.stdout -notmatch '(?m)^(emulator-[0-9]+|127[.]0[.]0[.]1:[0-9]+)\s+device\r?$'; $attempt++) {
    Start-Sleep -Seconds 5
    $devices=ObserveCommand $adb @('devices')
  }
  $receipt.commands+=$devices
  $receipt.readyWaitAttempts=$attempt
  if ($devices.exitCode -ne 0) { throw 'INCLUDED_ADB_FAILED' }
  $serials=@()
  foreach ($line in ($devices.stdout -split "`r?`n")) {
    if ($line -match '^(emulator-[0-9]+|127[.]0[.]0[.]1:[0-9]+)\s+device$') { $serials+=$Matches[1] }
  }
  if ($serials.Count -ne 1) { $receipt.adbState='NO_UNIQUE_READY_OWN_DEVICE';return }
  $serial=$serials[0];$receipt.adbState='ONE_READY_OWN_DEVICE'
  $env:TV598_MUMU_ADB=$adb;$env:TV598_MUMU_SERIAL=$serial
  foreach ($property in @('sys.boot_completed','ro.build.version.sdk','ro.build.version.release','ro.product.cpu.abi','ro.product.cpu.abilist','ro.dalvik.vm.native.bridge','ro.build.fingerprint','ro.build.version.incremental')) {
    $value=ObserveCommand $adb @('-s',$serial,'shell','getprop',$property)
    $receipt.android+=@{ property=$property; value=$value.stdout.Trim(); exitCode=$value.exitCode }
  }
  $receipt.machine=ObserveCommand $adb @('-s',$serial,'shell','uname','-m')
} catch { $receipt.exception=$_.Exception.GetType().FullName;$receipt.failure=$(if ($_.Exception.Message -match '^[A-Z_]+$') { $_.Exception.Message } else { 'INSPECTION_EXCEPTION' }) }
finally { $receipt | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 (Join-Path $evidence 'runtime-observation.json') }
