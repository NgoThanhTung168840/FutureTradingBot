param(
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit",
    [string]$RuntimeRoot = "$env:ProgramData\FutureTradingBotRuntime",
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
    $checks | ConvertTo-Json -Compress; exit 0
}

foreach($path in @($WorkerRoot,$PermitRoot,$RuntimeRoot)) {
    if(!(Test-Path -LiteralPath $path)){ throw "Missing directory: $path" }
    Write-Output "ACL: $path"
    icacls $path
}
if($RunAsWorker) {
    $cred = Get-Credential -Message 'Enter art_demo_worker credentials only for this ACL probe'
    $args = "-NoProfile -File `"$PSCommandPath`" -WorkerRoot `"$WorkerRoot`" -PermitRoot `"$PermitRoot`" -RuntimeRoot `"$RuntimeRoot`" -ChildProbe"
    $p = Start-Process powershell.exe -Credential $cred -ArgumentList $args -Wait -PassThru -WindowStyle Hidden
    if($p.ExitCode -ne 0){ throw "Worker ACL probe failed" }
}
Write-Output 'Effective-access probe complete. Expected worker: worker=WRITE_DENIED, permit=WRITE_DENIED, runtime=WRITE_ALLOWED.'
Write-Output 'Administrators/SYSTEM remain recovery principals; an elevated administrator can bypass ACLs.'
