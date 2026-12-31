# Build an isolated Windows test server from the same locked public Xray graph.
# Never replace the Android product core, publish a binary or change dependencies.
$ErrorActionPreference='Stop'
$source=Join-Path $env:GITHUB_WORKSPACE 'tv/overrides/native-bridge'
$work=Join-Path $env:RUNNER_TEMP 'mumu-network-fixture'
New-Item -ItemType Directory -Path $work | Out-Null
Copy-Item (Join-Path $source 'go.mod'),(Join-Path $source 'go.sum') $work
$env:GOENV='off';$env:GOWORK='off';$env:GOFLAGS='';$env:GOTOOLCHAIN='go1.27.5'
$env:GOMODCACHE=Join-Path $work 'modcache';$env:GOCACHE=Join-Path $work 'gocache'
$env:GOPROXY='https://proxy.golang.org';$env:GOSUMDB='sum.golang.org';$env:GOVCS='*:off'
$env:GOPRIVATE='';$env:GONOPROXY='';$env:GONOSUMDB='';$env:GOINSECURE=''
Remove-Item Env:GOROOT -ErrorAction SilentlyContinue
Push-Location $work
try {
 $root=(& go env GOROOT);if ($LASTEXITCODE -ne 0) { throw 'FIXTURE_GO_TOOLCHAIN_UNAVAILABLE' }
 $go=Join-Path $root 'bin/go.exe';$env:GOTOOLCHAIN='local'
 if ((& $go version) -ne 'go version go1.27.5 windows/amd64') { throw 'FIXTURE_GO_VERSION' }
 $pinned=@(Get-Content go.sum | ForEach-Object { $p=$_ -split ' ';if ($p[1] -notmatch '/go[.]mod$') { $p[0]+'@'+$p[1] } })
 & $go mod download @pinned;if ($LASTEXITCODE -ne 0) { throw 'FIXTURE_MODULE_DOWNLOAD' }
 & $go list -mod=readonly -m -json all | Set-Content -Encoding utf8 fixture-modules.json
 if ($LASTEXITCODE -ne 0) { throw 'FIXTURE_LOCKED_GRAPH_INTAKE' }
 $env:GOPROXY='off'
 & $go mod verify;if ($LASTEXITCODE -ne 0) { throw 'FIXTURE_MODULE_VERIFICATION' }
 foreach ($name in @('go.mod','go.sum')) { if ((Get-FileHash $name).Hash -ne (Get-FileHash (Join-Path $source $name)).Hash) { throw 'FIXTURE_DEPENDENCY_GRAPH_CHANGED' } }
 & $go build -mod=readonly -buildvcs=false -trimpath -o xray-fixture.exe github.com/xtls/xray-core/main
 if ($LASTEXITCODE -ne 0) { throw 'FIXTURE_BUILD_FAILED' }
 $meta=@{ state='OWN_TEMPORARY_SERVER_NOT_ANDROID_CORE'; toolchain=(& $go version); source='github.com/xtls/xray-core'; lockedVersion='v1.260327.1-0.20261109052709-676eaf66f8f0'; sha256=(Get-FileHash xray-fixture.exe -Algorithm SHA256).Hash.ToLower(); modules=(& $go version -m xray-fixture.exe) }
 $meta | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 INPUT.json
 $env:TV598_MUMU_FIXTURE=(Join-Path $work 'xray-fixture.exe')
 ('TV598_MUMU_FIXTURE='+$env:TV598_MUMU_FIXTURE) | Out-File -FilePath $env:GITHUB_ENV -Encoding utf8 -Append
} finally { Pop-Location }
