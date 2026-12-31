# Use only the actual official CLI syntax observed in run52904398429.
$ErrorActionPreference='Stop'
$evidence=Join-Path $env:RUNNER_TEMP 'mumu-observation'
$receipt=@{ state='ANDROID12_PROVISIONING_NOT_ACCEPTANCE'; commands=@(); observations=@(); scope='Use the fresh default15 guest only to bootstrap official12 setup, stop it once the12 GUI download is active, and run product tests only in12. No security change, image export, optional trial, account or private node. Further dialogs are observed, never blindly accepted.' }
$manager=$env:TV598_MUMU_MANAGER;$adb=$env:TV598_MUMU_ADB
$env:TV598_MUMU_SERIAL=''
function EngineCommand([string]$file,[string[]]$arguments) {
  $info=[System.Diagnostics.ProcessStartInfo]::new();$info.FileName=$file;$info.UseShellExecute=$false;$info.CreateNoWindow=$true;$info.RedirectStandardOutput=$true;$info.RedirectStandardError=$true
  foreach ($argument in $arguments) { $info.ArgumentList.Add($argument) }
  $process=[System.Diagnostics.Process]::new();$process.StartInfo=$info
  try {
    [void]$process.Start();$stdout=$process.StandardOutput.ReadToEndAsync();$stderr=$process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(60000)) { $process.Kill($true);$process.WaitForExit();return @{ state='TIMEOUT'; arguments=$arguments } }
    $body=$stdout.GetAwaiter().GetResult();$errorText=$stderr.GetAwaiter().GetResult()
    if ($body.Length -gt 50000) { $body=$body.Substring(0,50000) };if ($errorText.Length -gt 2000) { $errorText=$errorText.Substring(0,2000) }
    return @{ state='RETURNED'; arguments=$arguments; exitCode=$process.ExitCode; stdout=$body; stderr=$errorText }
  } finally { $process.Dispose() }
}
function EngineWindows([int]$sample) {
  $rows=@()
  $windows=[System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.Condition]::TrueCondition)
  foreach ($window in $windows) {
    try {
      $c=$window.Current;$owner=Get-Process -Id $c.ProcessId -ErrorAction Stop
      if ($owner.ProcessName -notmatch '^(MuMu|nemu)' -or $owner.StartTime -lt $started) { continue }
      $b=$c.BoundingRectangle;$row=@{ name=$c.Name; class=$c.ClassName; process=$owner.ProcessName; controls=@(); bounds=@($b.X,$b.Y,$b.Width,$b.Height) }
      $nodes=$window.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
      for ($i=0;$i -lt [Math]::Min($nodes.Count,130);$i++) {
        $n=$nodes.Item($i).Current;if ($n.Name) { $row.controls+=@{ name=$n.Name.Substring(0,[Math]::Min($n.Name.Length,400)); id=$n.AutomationId; type=$n.ControlType.ProgrammaticName; enabled=$n.IsEnabled; bounds=@($n.BoundingRectangle.X,$n.BoundingRectangle.Y,$n.BoundingRectangle.Width,$n.BoundingRectangle.Height) } }
      }
      if ($b.Width -gt 200 -and $b.Height -gt 100 -and $b.Width -le 4096 -and $b.Height -le 2160 -and $b.X -ge 0 -and $b.Y -ge 0) {
        $bitmap=[System.Drawing.Bitmap]::new([int]$b.Width,[int]$b.Height);$graphics=[System.Drawing.Graphics]::FromImage($bitmap)
        try { $graphics.CopyFromScreen([int]$b.X,[int]$b.Y,0,0,$bitmap.Size);$name='android12-'+$sample+'-'+$c.ProcessId+'.png';$bitmap.Save((Join-Path $evidence $name),[System.Drawing.Imaging.ImageFormat]::Png);$row.screenshot=$name }
        finally { $graphics.Dispose();$bitmap.Dispose() }
      }
      $rows+=$row
    } catch { }
  }
  return $rows
}
# The exact Premium Close control and the visible New button were observed in
# run52905527634. Dismiss only the optional offer; opening New does not select
# an engine, accept further terms, start a trial or create an account.
function EngineObservedButton([string]$name,[string]$id) {
  $tops=[System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.Condition]::TrueCondition)
  $found=@()
  foreach ($top in $tops) {
    $c=$top.Current;$process=Get-Process -Id $c.ProcessId -ErrorAction SilentlyContinue
    if (-not $process -or $process.ProcessName -ne 'MuMuNxMain' -or $process.StartTime -lt $started -or $c.ClassName -ne 'NxMainWindow') { continue }
    $nodes=$top.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
    foreach ($element in $nodes) {
      $v=$element.Current
      if ($v.Name -eq $name -and (-not $id -or $v.AutomationId -eq $id) -and $v.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $v.IsEnabled -and -not $v.IsOffscreen) { $found+=@{ top=$top; element=$element } }
    }
  }
  if ($found.Count -ne 1) { return $false }
  $target=$found[0];$handle=[IntPtr]$target.top.Current.NativeWindowHandle
  [void][MuMuObservedWindow]::SetForegroundWindow($handle);Start-Sleep -Milliseconds 300
  if ([MuMuObservedWindow]::GetForegroundWindow() -ne $handle) { return $false }
  $b=$target.element.Current.BoundingRectangle
  if ($b.Width -lt 8 -or $b.Height -lt 8 -or $b.X -lt 0 -or $b.Y -lt 0) { return $false }
  [void][MuMuObservedWindow]::SetCursorPos([int]($b.X+$b.Width/2),[int]($b.Y+$b.Height/2))
  [MuMuObservedWindow]::mouse_event(2,0,0,0,[UIntPtr]::Zero);[MuMuObservedWindow]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
  $receipt.uiActions+=@{ name=$name; id=$id; scope='exact observed button on own fresh official main window' };Start-Sleep -Seconds 2
  return $true
}
function EngineReviewedNewButton {
  $tops=[System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.Condition]::TrueCondition)
  foreach ($top in $tops) {
    $c=$top.Current;$owner=Get-Process -Id $c.ProcessId -ErrorAction SilentlyContinue
    if (-not $owner -or $owner.ProcessName -ne 'MuMuNxMain' -or $owner.StartTime -lt $started -or $c.ClassName -ne 'NxMainWindow') { continue }
    $b=$c.BoundingRectangle
    if ($b.Width -ne 860 -or $b.Height -ne 580 -or $b.X -lt 0 -or $b.Y -lt 0) { continue }
    $handle=[IntPtr]$c.NativeWindowHandle;[void][MuMuObservedWindow]::SetForegroundWindow($handle);Start-Sleep -Milliseconds 400
    if ([MuMuObservedWindow]::GetForegroundWindow() -ne $handle) { continue }
    $bitmap=[System.Drawing.Bitmap]::new(860,580);$graphics=[System.Drawing.Graphics]::FromImage($bitmap)
    try {
      $graphics.CopyFromScreen([int]$b.X,[int]$b.Y,0,0,$bitmap.Size)
      $bytes=[byte[]]::new(376*61*3);$offset=0
      for ($y=49;$y -lt 110;$y++) { for ($x=72;$x -lt 448;$x++) { $p=$bitmap.GetPixel($x,$y);$bytes[$offset++]=$p.R;$bytes[$offset++]=$p.G;$bytes[$offset++]=$p.B } }
      $hash=[Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
      if ($hash -ne '6171b98994aad8907edbdb4dc847b15609c440623c3f57cb078f510efb962a8f') { continue }
      [void][MuMuObservedWindow]::SetCursorPos([int]$b.X+148,[int]$b.Y+80)
      [MuMuObservedWindow]::mouse_event(2,0,0,0,[UIntPtr]::Zero);[MuMuObservedWindow]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
      $receipt.uiActions+=@{ name='New'; scope='Exact visually reviewed toolbar RGB hash from run52906880021; no accessible New control exposed'; sha256=$hash }
      Start-Sleep -Seconds 2;return $true
    } finally { $graphics.Dispose();$bitmap.Dispose() }
  }
  return $false
}
# The unselected Android12 choice was visually reviewed in both runs
# 52907676967 and 52911124231. Select only that exact modal, then observe.
# Selection is not permission to click Create, accept terms or start a trial.
# Windows2022 run52929242318 differed only in two title/frame rows. The
# entire control-content rectangle is byte-identical to the already reviewed
# Windows2025 initial screen; selected12/Create content was separately viewed.
# Keep all process, dialog, exact geometry, foreground and exact RGB checks.
function EngineReviewedCreateModalControl([string]$expectedHash,[int]$localX,[int]$localY,[string]$name) {
  $tops=[System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.Condition]::TrueCondition)
  foreach ($top in $tops) {
    $c=$top.Current;$owner=Get-Process -Id $c.ProcessId -ErrorAction SilentlyContinue
    if (-not $owner -or $owner.ProcessName -ne 'MuMuNxMain' -or $owner.StartTime -lt $started -or $c.ClassName -ne 'NxMainWindow') { continue }
    $b=$c.BoundingRectangle
    if ($b.Width -ne 860 -or $b.Height -ne 580 -or $b.X -lt 0 -or $b.Y -lt 0) { continue }
    $dialogs=$top.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::AutomationIdProperty,'newPlayerDialog'))
    if ($dialogs.Count -ne 1 -or -not $dialogs.Item(0).Current.IsEnabled -or $dialogs.Item(0).Current.IsOffscreen) { continue }
    $db=$dialogs.Item(0).Current.BoundingRectangle
    if ($db.X -ne $b.X+90 -or $db.Y -ne $b.Y+130 -or $db.Width -ne 680 -or $db.Height -ne 319) { continue }
    $handle=[IntPtr]$c.NativeWindowHandle;[void][MuMuObservedWindow]::SetForegroundWindow($handle);Start-Sleep -Milliseconds 400
    if ([MuMuObservedWindow]::GetForegroundWindow() -ne $handle) { continue }
    $bitmap=[System.Drawing.Bitmap]::new(860,580);$graphics=[System.Drawing.Graphics]::FromImage($bitmap)
    try {
      $graphics.CopyFromScreen([int]$b.X,[int]$b.Y,0,0,$bitmap.Size)
      $bytes=[byte[]]::new(660*275*3);$offset=0
      for ($y=165;$y -lt 440;$y++) { for ($x=100;$x -lt 760;$x++) { $p=$bitmap.GetPixel($x,$y);$bytes[$offset++]=$p.R;$bytes[$offset++]=$p.G;$bytes[$offset++]=$p.B } }
      $hash=[Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
      if ($hash -ne $expectedHash) { continue }
      [void][MuMuObservedWindow]::SetCursorPos(([int]$b.X+$localX),([int]$b.Y+$localY))
      [MuMuObservedWindow]::mouse_event(2,0,0,0,[UIntPtr]::Zero);[MuMuObservedWindow]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
      $receipt.uiActions+=@{ name=$name; scope='Exact reviewed modal content RGB x100..759,y165..439; all choices/Create retained, only OS title border excluded. Original process/dialog/geometry/foreground guards unchanged. Never accept unreviewed prompts.'; sha256=$hash }
      Start-Sleep -Seconds 3;return $true
    } finally { $graphics.Dispose();$bitmap.Dispose() }
  }
  return $false
}
function EngineCreationUI {
  $receipt.uiActions=@();$receipt.beforeCreationUI=@(EngineWindows 200)
  $receipt.premiumDismissed=EngineObservedButton 'Close' 'membershipMarketingDialog.membershipMarketingCloseBtn'
  $receipt.afterOfferClose=@(EngineWindows 201)
  $receipt.newDialogOpened=EngineObservedButton 'New' ''
  if (-not $receipt.newDialogOpened) { $receipt.newDialogOpened=EngineReviewedNewButton }
  $receipt.creationDialog=@(EngineWindows 202)
  $engineHelp=EngineCommand $manager @('main','engine','--help');$receipt.commands+=$engineHelp
  foreach ($subcommand in @('install','download','info','list','add')) {
    if ($engineHelp.stdout -match ('(?m)^\s+'+$subcommand+'\s+')) { $receipt.commands+=EngineCommand $manager @('main','engine',$subcommand,'--help') }
  }
  $receipt.android12ChoiceClicked=$(if ($receipt.newDialogOpened) { EngineReviewedCreateModalControl 'ea2a38d8a770e3f9f80a7a5154babed5992dc7251cba3af483cb2670e88d761b' 483 205 'Android12 choice' } else { $false })
  $receipt.afterAndroid12Choice=@(EngineWindows 203)
  $receipt.create12Clicked=$(if ($receipt.android12ChoiceClicked) { EngineReviewedCreateModalControl '3a07fe04f482b2a0612f2abd4137f8f7013a63c8e7db16a388e15d6ec040c479' 430 393 'Create selected Android12 device' } else { $false })
  $receipt.afterAndroid12Create=@(EngineWindows 204)
  $receipt.commands+=EngineCommand $manager @('main','engine','state','--version','12')
  $receipt.state=$(if ($receipt.create12Clicked) { 'ANDROID12_CREATE_CLICKED_NEXT_STATE_REQUIRES_REVIEW' } elseif ($receipt.android12ChoiceClicked) { 'ANDROID12_CHOICE_CLICKED_NEXT_STATE_REQUIRES_REVIEW_NOT_INSTALLED' } elseif ($receipt.newDialogOpened) { 'ANDROID12_NEW_DIALOG_OBSERVED_NOT_INSTALLED' } else { 'ANDROID12_NEW_BUTTON_NOT_EXPOSED_ENGINE_HELP_CAPTURED' })
}
try {
  if (-not $manager -or -not (Test-Path -LiteralPath $manager) -or -not $adb) { throw 'OFFICIAL_INCLUDED_TOOLS_MISSING' }
  $initial=EngineCommand $manager @('info','--vmindex','all');$receipt.commands+=$initial
  $instances=$initial.stdout | ConvertFrom-Json -AsHashtable
  if ($initial.exitCode -ne 0 -or $instances.Count -ne 1 -or -not $instances.ContainsKey('0') -or $instances['0'].android_version -ne '15.0') { throw 'UNEXPECTED_FRESH_INSTANCE_SCOPE' }
  $create=EngineCommand $manager @('create','--number','1','--version','12');$receipt.commands+=$create
  if ($create.exitCode -eq 60014) {
    # Official main engine install syntax, observed in run52907676967.
    # Install only approved version12; no extra/debug switches or new terms clicks.
    $receipt.uiActions=@();$receipt.premiumDismissed=EngineObservedButton 'Close' 'membershipMarketingDialog.membershipMarketingCloseBtn'
    $stateHelp=EngineCommand $manager @('main','engine','state','--help');$receipt.commands+=$stateHelp
    $engineInstall=EngineCommand $manager @('main','engine','install','--version','12');$receipt.commands+=$engineInstall
    if ($engineInstall.exitCode -ne 0) {
      $receipt.engineInstallFailure=$engineInstall;EngineCreationUI
      if (-not $receipt.create12Clicked) { return }
      $guiState=$receipt.commands[-1].stdout | ConvertFrom-Json -AsHashtable
      if ($guiState['return'].installing -ne $true -and $guiState['return'].installed -ne $true) { $receipt.state='ANDROID12_GUI_DOWNLOAD_NOT_ACTIVE';return }
      # Normal GUI Create starts the authorized download, unlike the failed
      # CLI install call. Retire the default15 bootstrap guest immediately;
      # do not consume its RAM or permit it to overlap a GUI auto-start of12.
      $stop=EngineCommand $manager @('control','--vmindex','0','--version','15','shutdown');$receipt.commands+=$stop
      if ($stop.exitCode -ne 0) { throw 'OWN_DEFAULT15_SHUTDOWN_FAILED' }
      $receipt.default15Stopped=$true
    }
    $downloadCompleted=$false
    for ($downloadAttempt=0;$downloadAttempt -lt 24;$downloadAttempt++) {
      Start-Sleep -Seconds 30
      $engineState=$(if ($stateHelp.exitCode -eq 0 -and $stateHelp.stdout -match '--version') { EngineCommand $manager @('main','engine','state','--version','12') } else { $null })
      $receipt.observations+=@{ downloadAttempt=$downloadAttempt; engineState=$engineState; windows=$(if ($downloadAttempt -in @(0,3,7,15,23)) { @(EngineWindows (300+$downloadAttempt)) } else { @() }) }
      $receipt | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 (Join-Path $evidence 'android12-provision.json')
      if ($engineState -and $engineState.exitCode -eq 0) {
        $engineStatus=$engineState.stdout | ConvertFrom-Json -AsHashtable
        if ($engineStatus['return'].installed -eq $true) {
          $downloadCompleted=$true
          if ($receipt.create12Clicked) {
            # The reviewed GUI already created a pending12 device. Do not
            # create another instance when its engine download completes.
            $create=@{ exitCode=0; state='GUI_CREATE_ALREADY_REQUESTED' }
          } else {
            $create=EngineCommand $manager @('create','--number','1','--version','12');$receipt.commands+=$create
            if ($create.exitCode -ne 0) { $receipt.state='ANDROID12_ENGINE_INSTALLED_CREATE_FAILED';return }
          }
          break
        }
        if ($downloadAttempt -ge 2 -and $engineStatus['return'].installing -eq $false) { $receipt.state='ANDROID12_DOWNLOAD_NOT_ACTIVE';$receipt.inactiveDownloadWindows=@(EngineWindows 330);return }
      }
    }
    if (-not $downloadCompleted) { $receipt.state='ANDROID12_ENGINE_DOWNLOAD_NOT_COMPLETED';$receipt.downloadTimeoutWindows=@(EngineWindows 340);return }
  }
  $target=$null
  for ($attempt=0;$attempt -lt 32;$attempt++) {
    Start-Sleep -Seconds 15
    $query=EngineCommand $manager @('info','--vmindex','all')
    $list=$query.stdout | ConvertFrom-Json -AsHashtable
    $receipt.observations+=@{ attempt=$attempt; info=$query; windows=$(if ($attempt -in @(0,3,7,15,23,31)) { @(EngineWindows $attempt) } else { @() }) }
    $receipt | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 (Join-Path $evidence 'android12-provision.json')
    $candidates=@($list.GetEnumerator() | Where-Object { $_.Key -match '^[1-9][0-9]*$' -and $_.Value.android_version -eq '12.0' })
    if ($candidates.Count -gt 1) { throw 'UNEXPECTED_MULTIPLE_NEW12_INSTANCES' }
    if ($candidates.Count -eq 1) { $target=[string]$candidates[0].Key;break }
    if ($create.exitCode -ne 0 -and $attempt -ge 1) { break }
  }
  if (-not $target) { if ($create.exitCode -eq 60014) { EngineCreationUI } else { $receipt.state='ANDROID12_NOT_CREATED_OBSERVE_UI_NO_ACCEPTANCE' };return }
  $receipt.targetIndex=$target
  # The official installer rejected install when the fresh15 helper was stopped.
  # Keep it only for engine setup, then stop it before launching/testing12.
  if (-not $receipt.default15Stopped) {
    $stop=EngineCommand $manager @('control','--vmindex','0','--version','15','shutdown');$receipt.commands+=$stop
    if ($stop.exitCode -ne 0) { throw 'OWN_DEFAULT15_SHUTDOWN_FAILED' }
    $receipt.default15Stopped=$true
  }
  Start-Sleep -Seconds 8
  $launch=EngineCommand $manager @('control','--vmindex',$target,'--version','12','launch');$receipt.commands+=$launch
  if ($launch.exitCode -ne 0) { $receipt.state='ANDROID12_LAUNCH_NOT_RETURNED_OK';$receipt.launchWindows=@(EngineWindows 100);return }
  $lastInfo=$null
  for ($attempt=0;$attempt -lt 32;$attempt++) {
    Start-Sleep -Seconds 15
    $query=EngineCommand $manager @('info','--vmindex',$target);$lastInfo=$query.stdout | ConvertFrom-Json -AsHashtable
    $receipt.observations+=@{ bootAttempt=$attempt; info=$query; windows=$(if ($attempt -in @(0,3,7,15,23,31)) { @(EngineWindows (100+$attempt)) } else { @() }) }
    $receipt | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 (Join-Path $evidence 'android12-provision.json')
    if ($lastInfo.is_android_started -eq $true -or ($lastInfo.ContainsKey($target) -and $lastInfo[$target].is_android_started -eq $true)) { break }
  }
  # Two independent fresh first boots left old and current ARM controls stuck
  # alive before native initialization. Use one ordinary official shutdown and
  # cold launch of this task's new12 guest; no system/translator/security edits.
  $receipt.coldRestart=@{ requested=$true; target=$target; stopped=$false; ready=$false }
  $shutdown=EngineCommand $manager @('control','--vmindex',$target,'--version','12','shutdown');$receipt.commands+=$shutdown
  if ($shutdown.exitCode -ne 0) { throw 'OWN_ANDROID12_COLD_SHUTDOWN_FAILED' }
  for ($attempt=0;$attempt -lt 24;$attempt++) {
    Start-Sleep -Seconds 5
    $query=EngineCommand $manager @('info','--vmindex',$target);$state=$query.stdout | ConvertFrom-Json -AsHashtable
    if ($state.ContainsKey($target)) { $state=$state[$target] }
    $receipt.observations+=@{ coldStopAttempt=$attempt; info=$query }
    if ($state.android_version -eq '12.0' -and $state.is_process_started -eq $false -and $state.is_android_started -eq $false) { $receipt.coldRestart.stopped=$true;break }
  }
  if (-not $receipt.coldRestart.stopped) { throw 'OWN_ANDROID12_STOP_NOT_OBSERVED' }
  $launch=EngineCommand $manager @('control','--vmindex',$target,'--version','12','launch');$receipt.commands+=$launch
  if ($launch.exitCode -ne 0) { throw 'OWN_ANDROID12_COLD_LAUNCH_FAILED' }
  for ($attempt=0;$attempt -lt 32;$attempt++) {
    Start-Sleep -Seconds 15
    $query=EngineCommand $manager @('info','--vmindex',$target);$state=$query.stdout | ConvertFrom-Json -AsHashtable
    if ($state.ContainsKey($target)) { $state=$state[$target] }
    $receipt.observations+=@{ coldBootAttempt=$attempt; info=$query }
    $receipt | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 (Join-Path $evidence 'android12-provision.json')
    if ($state.android_version -eq '12.0' -and $state.is_process_started -eq $true -and $state.is_android_started -eq $true) { $receipt.coldRestart.ready=$true;break }
  }
  if (-not $receipt.coldRestart.ready) { throw 'OWN_ANDROID12_COLD_BOOT_NOT_READY' }
  $receipt.commands+=EngineCommand $manager @('adb','--vmindex',$target,'--cmd','connect')
  Start-Sleep -Seconds 5
  $devices=EngineCommand $adb @('devices');$receipt.commands+=$devices
  $readyDevices=@()
  foreach ($line in ($devices.stdout -split "`r?`n")) {
    if ($line -match '^(emulator-[0-9]+|127[.]0[.]0[.]1:[0-9]+)\s+device$') {
      $serial=$Matches[1];$sdk=EngineCommand $adb @('-s',$serial,'shell','getprop','ro.build.version.sdk');$boot=EngineCommand $adb @('-s',$serial,'shell','getprop','sys.boot_completed')
      if ($sdk.exitCode -eq 0 -and $sdk.stdout.Trim() -in @('31','32') -and $boot.stdout.Trim() -eq '1') { $readyDevices+=@{ serial=$serial; sdk=$sdk.stdout.Trim() } }
    }
  }
  # Some vendor builds expose both aliases for one guest. Prefer its explicit local port.
  $portMatches=@($readyDevices | Where-Object { $_.serial -like '127.0.0.1:*' })
  if ($portMatches.Count -eq 1) { $readyDevices=$portMatches }
  if ($readyDevices.Count -ne 1) { $receipt.state='NO_UNIQUE_READY_ANDROID12_DEVICE';return }
  $env:TV598_MUMU_SERIAL=$readyDevices[0].serial;$receipt.selected=$readyDevices[0];$receipt.state='ANDROID12_READY_NOT_CORE_ACCEPTANCE'
} catch { $receipt.state='ANDROID12_PROVISION_EXCEPTION';$receipt.failure=$(if ($_.Exception.Message -match '^[A-Z0-9_]+$') { $_.Exception.Message } else { $_.Exception.GetType().FullName }) }
finally { $receipt | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 (Join-Path $evidence 'android12-provision.json') }
