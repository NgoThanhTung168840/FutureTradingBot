param(
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit",
    [string]$RuntimeRoot = "$env:ProgramData\FutureTradingBotRuntime",
    [string]$PermitFile,
    [string]$ExecutableFile,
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
    $cred = Get-Credential -Message 'Enter art_demo_worker credentials only for this ACL probe'
    $outFile = Join-Path ([IO.Path]::GetTempPath()) ("art_acl_probe_" + [guid]::NewGuid() + '.json')
    $args = "-NoProfile -File `"$PSCommandPath`" -WorkerRoot `"$WorkerRoot`" -PermitRoot `"$PermitRoot`" -RuntimeRoot `"$RuntimeRoot`" -PermitFile `"$PermitFile`" -ExecutableFile `"$ExecutableFile`" -ChildProbe"
    $p = Start-Process powershell.exe -Credential $cred -ArgumentList $args -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $outFile
    if($p.ExitCode -ne 0){ throw "Worker ACL probe failed" }
    $probe = Get-Content -LiteralPath $outFile -Raw | ConvertFrom-Json
    Remove-Item -LiteralPath $outFile -Force
    $expected = @('worker','permit','existing_permit','existing_executable')
    foreach($key in $expected) { if($probe.PSObject.Properties.Name -contains $key -and $probe.$key -ne 'WRITE_DENIED'){ throw "ACL FAIL: $key=$($probe.$key)" } }
    if($probe.runtime -ne 'WRITE_ALLOWED'){ throw "ACL FAIL: runtime=$($probe.runtime)" }
    Write-Output 'PASS: effective worker write checks passed'
}
Write-Output 'ACL inheritance audit:'
foreach($path in @($WorkerRoot,$PermitRoot,$RuntimeRoot)){ icacls $path | Out-String | Write-Output }
Write-Output 'Effective-access probe complete. Expected worker: worker=WRITE_DENIED, permit=WRITE_DENIED, runtime=WRITE_ALLOWED.'
Write-Output 'Administrators/SYSTEM remain recovery principals; an elevated administrator can bypass ACLs.'
