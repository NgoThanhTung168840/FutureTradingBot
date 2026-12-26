param(
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit",
    [string]$RuntimeRoot = "$env:ProgramData\FutureTradingBotRuntime",
    [string]$PermitFile,
    [string]$ExecutableFile,
    [string]$ProbeScript = $PSCommandPath,
    [switch]$VerifyCurrentIdentity,
    [switch]$RunAsWorker,
    [switch]$ChildProbe
)

$ErrorActionPreference = "Stop"
if($ChildProbe) {
    $checks = @{}
    foreach($pair in @(@($WorkerRoot,'worker'),@($PermitRoot,'permit'),@($RuntimeRoot,'runtime'))) {
        $probe = Join-Path $pair[0] ".acl_probe"
        try { Set-Content -LiteralPath $probe -Value 'probe'; Remove-Item -LiteralPath $probe -Force; $checks[$pair[1]]='WRITE_ALLOWED' }
        catch { $checks[$pair[1]]='WRITE_DENIED' }
    }
    foreach($item in @(@($PermitFile,'existing_permit'),@($ExecutableFile,'existing_executable'))) {
        if($item[0] -and (Test-Path -LiteralPath $item[0])) {
            try { $f=[IO.File]::Open($item[0],[IO.FileMode]::Open,[IO.FileAccess]::Write,[IO.FileShare]::Read); $f.Dispose(); $checks[$item[1]]='WRITE_ALLOWED' }
            catch { $checks[$item[1]]='WRITE_DENIED' }
        }
    }
    $checks | ConvertTo-Json -Compress; exit 0
}

foreach($path in @($WorkerRoot,$PermitRoot,$RuntimeRoot)) {
    if(!(Test-Path -LiteralPath $path)){ throw "Missing directory: $path" }
    Write-Output "ACL: $path"
    icacls $path
}
if($RunAsWorker) {
    if(!$PermitFile -or !$ExecutableFile){ throw 'RunAsWorker requires existing -PermitFile and -ExecutableFile paths' }
    if(!(Test-Path -LiteralPath $PermitFile -PathType Leaf)){ throw "PermitFile does not exist: $PermitFile" }
    if(!(Test-Path -LiteralPath $ExecutableFile -PathType Leaf)){ throw "ExecutableFile does not exist: $ExecutableFile" }
    $cred = Get-Credential -Message 'Enter art_demo_worker credentials only for this ACL probe'
    $outFile = Join-Path $RuntimeRoot ("art_acl_probe_" + [guid]::NewGuid() + '.json')
    $errFile = Join-Path $RuntimeRoot ("art_acl_probe_" + [guid]::NewGuid() + '.err')
    $args = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$ProbeScript`" -WorkerRoot `"$WorkerRoot`" -PermitRoot `"$PermitRoot`" -RuntimeRoot `"$RuntimeRoot`" -PermitFile `"$PermitFile`" -ExecutableFile `"$ExecutableFile`" -ChildProbe"
    $p = Start-Process powershell.exe -Credential $cred -ArgumentList $args -WorkingDirectory 'C:\Windows\System32' -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $outFile -RedirectStandardError $errFile
    if($p.ExitCode -ne 0){
        $stderr = if(Test-Path $errFile){ (Get-Content $errFile -Raw) } else { 'stderr_unavailable' }
        $stderr = ($stderr -replace '(?i)(password|secret|api[_-]?key|token|listenKey)\s*[:=].*','[REDACTED]')
        throw "Worker ACL probe failed (exit=$($p.ExitCode); stderr=$stderr)"
    }
    $probe = Get-Content -LiteralPath $outFile -Raw | ConvertFrom-Json
    Remove-Item -LiteralPath $outFile -Force
    $expected = @('worker','permit','runtime','existing_permit','existing_executable')
    foreach($key in $expected) {
        if(!($probe.PSObject.Properties.Name -contains $key) -or $null -eq $probe.$key){ throw "ACL FAIL: missing field $key" }
    }
    foreach($key in @('worker','permit','existing_permit','existing_executable')) { if($probe.$key -ne 'WRITE_DENIED'){ throw "ACL FAIL: $key=$($probe.$key)" } }
    if($probe.runtime -ne 'WRITE_ALLOWED'){ throw "ACL FAIL: runtime=$($probe.runtime)" }
    Write-Output 'PASS: effective worker write checks passed'
}
if($VerifyCurrentIdentity) {
    if(!$PermitFile -or !$ExecutableFile){ throw 'VerifyCurrentIdentity requires PermitFile and ExecutableFile' }
    foreach($path in @($PermitFile,$ExecutableFile)) {
        try { $f=[IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::Write,[IO.FileShare]::Read); $f.Dispose(); throw "CURRENT_IDENTITY_WRITE_ALLOWED: $path" }
        catch [UnauthorizedAccessException] { }
    }
    Write-Output 'PASS: current unelevated identity cannot write protected files'
}
Write-Output 'ACL inheritance audit:'
foreach($path in @($WorkerRoot,$PermitRoot,$RuntimeRoot)){ icacls $path | Out-String | Write-Output }
Write-Output 'Effective-access probe complete. Expected worker: worker=WRITE_DENIED, permit=WRITE_DENIED, runtime=WRITE_ALLOWED.'
Write-Output 'Administrators/SYSTEM remain recovery principals; an elevated administrator can bypass ACLs.'
