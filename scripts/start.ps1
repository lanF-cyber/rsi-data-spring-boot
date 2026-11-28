#requires -Version 7.4
[CmdletBinding()]
param([switch]$Stop)
$ErrorActionPreference = 'Stop'
$back = (Get-Item "$PSScriptRoot/..").FullName
$run = Join-Path $back '.rsi'
$state = "$run/services.json"
if ($Stop) {
    if (!(Test-Path -LiteralPath $state)) { Write-Host 'No recorded services.'; return }
    foreach ($entry in @(Get-Content -Raw -LiteralPath $state | ConvertFrom-Json)) {
        $process = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
        if ($process -and $process.StartTime.ToUniversalTime().Ticks -eq [long]$entry.started) {
            $process.Kill($true)
            $process.WaitForExit(15000) | Out-Null
        }
    }
    Write-Host 'Stopped the services from this checkout.'
    return
}
$config = Get-Content -Raw -LiteralPath "$run/setup.json" | ConvertFrom-Json
$front = $config.frontend
if (!(Test-Path "$front/.next/BUILD_ID")) { throw 'Build the frontend with scripts/prepare.ps1 first.' }
$tools = Join-Path $config.cache 'tools'
$logs = "$run/logs"
$null = New-Item -ItemType Directory -Force -Path $logs
foreach ($port in 3000,30845,3216) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { throw "Port $port is occupied" }
}
$javaArgs = @('-Dfile.encoding=UTF-8', ('"-Dloader.path=' + "$tools/h2-1.4.199.jar" + '"'),
    '-cp', 'core-starter/target/core-starter-1.0.0-executable.jar', 'org.springframework.boot.loader.PropertiesLauncher',
    '--spring.profiles.active=dev', '--server.address=127.0.0.1', '--server.port=30845',
    '--eureka.client.enabled=false', '--spring.cloud.discovery.enabled=false',
    '--spring.datasource.driver-class-name=org.h2.Driver', '--spring.datasource.url=jdbc:h2:mem:rsi;MODE=MySQL;DB_CLOSE_DELAY=-1',
    '--spring.datasource.username=sa', ('--spring.datasource.password=' + [guid]::NewGuid().ToString('N')),
    '"--spring.datasource.druid.validation-query=SELECT 1"', '--spring.h2.console.enabled=false')
$env:PYTHONUTF8 = '1'
$env:NEXT_TELEMETRY_DISABLED = '1'
$started = [Collections.Generic.List[Diagnostics.Process]]::new()
try {
    $workerArgs = @('-B','-u','harness/worker.py','--database-root',('"' + $config.databaseRoot + '"'))
    $started.Add((Start-Process (Get-Command python.exe).Source -ArgumentList $workerArgs -WorkingDirectory $back -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logs/worker.log" -RedirectStandardError "$logs/worker.err.log"))
    $started.Add((Start-Process "$tools/jdk8/bin/java.exe" -ArgumentList $javaArgs -WorkingDirectory $back -Environment @{OPENAI_API_KEY=$null} -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logs/spring.log" -RedirectStandardError "$logs/spring.err.log"))
    $started.Add((Start-Process (Get-Command node.exe).Source -ArgumentList @('node_modules/next/dist/bin/next','start','--hostname','127.0.0.1','--port','3000') -WorkingDirectory $front -Environment @{OPENAI_API_KEY=$null} -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logs/next.log" -RedirectStandardError "$logs/next.err.log"))
    $ready = $false
    for ($i=0; $i -lt 100; $i++) {
        if ($started.Where({$_.HasExited}).Count) { throw "A service exited. See $logs" }
        try {
            $api = Invoke-RestMethod 'http://127.0.0.1:30845/v2/api-docs' -TimeoutSec 2
            if ($api.info.title -and (Get-NetTCPConnection -State Listen -LocalPort 3216 -ErrorAction SilentlyContinue)) {
                $page = Invoke-WebRequest 'http://127.0.0.1:3000/harness/cases' -TimeoutSec 45
                $ready = $page.StatusCode -eq 200
            }
        } catch { $ready = $false }
        if ($ready) { break }
        Start-Sleep -Seconds 1
    }
    if (!$ready) { throw "Startup timed out. See $logs" }
    @($started | ForEach-Object { @{id=$_.Id; started=$_.StartTime.ToUniversalTime().Ticks.ToString()} }) |
        ConvertTo-Json | Set-Content -Encoding utf8NoBOM -LiteralPath $state
    Write-Host 'http://127.0.0.1:3000/harness/cases'
    Write-Host 'http://127.0.0.1:3000/harness/studies'
    Write-Host 'http://127.0.0.1:3000/harness'
    Write-Host 'http://127.0.0.1:3000/harness/versions'
    Write-Host 'http://127.0.0.1:3000/harness/scope'
} catch {
    foreach ($process in $started) { if (!$process.HasExited) { $process.Kill($true) } }
    throw
}
