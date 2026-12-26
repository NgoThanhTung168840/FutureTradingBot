param(
    [string]$Repository = "C:\Users\LENOVO\Documents\Project\BotTradingFuture",
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit",
    [string]$RuntimeRoot = "$env:ProgramData\FutureTradingBotRuntime",
    [string]$ServiceAccount = "$env:USERDOMAIN\art_demo_worker"
)

$ErrorActionPreference = 'Stop'
function Fail([string]$message){ throw "DEPLOYMENT_FAIL: $message" }

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if(!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){ Fail 'elevated PowerShell is required' }
if(!(Test-Path "$Repository\scripts\art_execution_host.py")){ Fail 'execution host artifact missing' }
$user = Get-LocalUser -Name ($ServiceAccount.Split('\')[-1]) -ErrorAction SilentlyContinue
if(!$user -or !$user.Enabled){ Fail 'worker account missing or disabled' }
$admins = Get-LocalGroupMember -Group 'Administrators' -ErrorAction Stop | ForEach-Object { $_.Name }
if($admins -contains $ServiceAccount -or $admins -contains ($ServiceAccount.Split('\')[-1])){ Fail 'worker account is an administrator' }
if($ServiceAccount -eq "$env:USERDOMAIN\$env:USERNAME"){ Fail 'worker account equals interactive account' }

# Deploy a reviewed immutable copy; no repository path is used at runtime.
$artifact = Join-Path $WorkerRoot 'artifact'
New-Item -ItemType Directory -Force -Path $artifact,(Join-Path $artifact 'scripts'),(Join-Path $artifact 'src'),$RuntimeRoot,$PermitRoot | Out-Null
Copy-Item "$Repository\scripts\art_execution_host.py" (Join-Path $artifact 'scripts') -Force
Copy-Item "$Repository\src\bottrading" (Join-Path $artifact 'src') -Recurse -Force
$runner = Join-Path $artifact 'scripts\run_host_selftest.cmd'
@'
@echo off
set PYTHONPATH=%~dp0..\src
python "%~dp0art_execution_host.py" --protected-root "%ProgramData%\FutureTradingBotRuntime" --self-test
'@
 | Set-Content -LiteralPath $runner -Encoding ASCII

# Non-secret fixtures only; these are never trading permits or credentials.
$fixturePermit = Join-Path $PermitRoot 'acl-fixture-permit.json'
$fixtureExe = Join-Path $artifact 'scripts\art_execution_host.py'
if(!(Test-Path $fixturePermit)){ '{"fixture":true,"not_a_trading_permit":true}' | Set-Content $fixturePermit -Encoding UTF8 }

& "$Repository\scripts\provision_art_worker.ps1" -WorkerRoot $WorkerRoot -PermitRoot $PermitRoot -RuntimeRoot $RuntimeRoot -ServiceAccount $ServiceAccount
if($LASTEXITCODE -ne 0){ Fail 'ACL provisioning failed' }

& "$Repository\scripts\verify_art_worker_acl.ps1" -WorkerRoot $WorkerRoot -PermitRoot $PermitRoot -RuntimeRoot $RuntimeRoot -PermitFile $fixturePermit -ExecutableFile $fixtureExe -RunAsWorker
if($LASTEXITCODE -ne 0){ Fail 'effective ACL verification failed' }

$out = Join-Path $RuntimeRoot 'deployment_selftest.json'
$cred = Get-Credential -Message 'Enter art_demo_worker password for no-order self-test only'
$p = Start-Process powershell.exe -Credential $cred -ArgumentList "-NoProfile -File `"$runner`"" -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $out
if($p.ExitCode -ne 0){ Fail 'worker no-order self-test failed' }
$text = Get-Content $out -Raw
$result = $text | ConvertFrom-Json
if($result.passed -ne $true -or $result.orders_sent -ne 0 -or $result.network_calls -ne 0){ Fail 'self-test evidence failed' }

$hash = (Get-FileHash -LiteralPath "$artifact\scripts\art_execution_host.py" -Algorithm SHA256).Hash
$report = [ordered]@{ generated_at=(Get-Date).ToUniversalTime().ToString('o'); service_account=$ServiceAccount; artifact_sha256=$hash; acl='verified_by_effective_probe'; worker_self_test='PASS_NO_ORDER'; orders_sent=0; next_step='signed Demo preflight and independent permit; not performed by this script' }
$report | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $RuntimeRoot 'deployment_report.json') -Encoding UTF8
Write-Output 'DEPLOYMENT_PASS_NO_ORDER: artifact, ACL boundaries and worker self-test verified.'
