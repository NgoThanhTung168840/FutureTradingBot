param(
    [string]$Repository = "C:\Users\LENOVO\Documents\Project\BotTradingFuture",
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit",
    [string]$RuntimeRoot = "$env:ProgramData\FutureTradingBotRuntime",
    [string]$PythonRuntimeRoot = "$env:ProgramData\FutureTradingPython",
    [string]$ServiceAccount = "$env:USERDOMAIN\art_demo_worker"
)

$ErrorActionPreference = 'Stop'
function Fail([string]$message){ throw "DEPLOYMENT_FAIL: $message" }

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if(!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){ Fail 'elevated PowerShell is required' }
if(!(Test-Path "$Repository\scripts\art_execution_host.py")){ Fail 'execution host artifact missing' }
$pythonPath = Join-Path $PythonRuntimeRoot 'python.exe'
if(!(Test-Path -LiteralPath $pythonPath)){ Fail "independent Python runtime missing: $pythonPath" }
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
Copy-Item "$Repository\scripts\verify_art_worker_acl.ps1" (Join-Path $artifact 'scripts') -Force
$runner = Join-Path $artifact 'scripts\run_host_selftest.cmd'
$cmdContent = @'
@echo off
set "PYTHONPATH=%~dp0..\src"
"__PYTHON_PATH__" "%~dp0art_execution_host.py" --protected-root "%ProgramData%\FutureTradingBotRuntime" --self-test
'@
$cmdContent = $cmdContent.Replace('__PYTHON_PATH__', $pythonPath)
Set-Content -LiteralPath $runner -Value $cmdContent -Encoding ASCII

# Non-secret fixtures only; these are never trading permits or credentials.
$fixturePermit = Join-Path $PermitRoot 'acl-fixture-permit.json'
$fixtureExe = Join-Path $artifact 'scripts\art_execution_host.py'
if(!(Test-Path $fixturePermit)){ '{"fixture":true,"not_a_trading_permit":true}' | Set-Content $fixturePermit -Encoding UTF8 }

try {
    & "$Repository\scripts\provision_art_worker.ps1" -WorkerRoot $WorkerRoot -PermitRoot $PermitRoot -RuntimeRoot $RuntimeRoot -PythonRuntimeRoot $PythonRuntimeRoot -ServiceAccount $ServiceAccount
    & (Join-Path $artifact 'scripts\verify_art_worker_acl.ps1') -WorkerRoot $WorkerRoot -PermitRoot $PermitRoot -RuntimeRoot $RuntimeRoot -PermitFile $fixturePermit -ExecutableFile $fixtureExe -ProbeScript (Join-Path $artifact 'scripts\verify_art_worker_acl.ps1') -RunAsWorker
} catch { Fail "ACL provisioning or verification failed: $($_.Exception.Message)" }

$out = Join-Path $RuntimeRoot 'deployment_selftest.json'
$cred = Get-Credential -Message 'Enter art_demo_worker password for no-order self-test only'
$err = Join-Path $RuntimeRoot 'deployment_selftest.err'
$p = Start-Process cmd.exe -Credential $cred -ArgumentList @('/d','/c',"`"$runner`"") -WorkingDirectory 'C:\Windows\System32' -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err
if($p.ExitCode -ne 0){ $stderr=if(Test-Path $err){Get-Content $err -Raw}else{'stderr_unavailable'}; $stderr=$stderr -replace '(?i)(password|secret|api[_-]?key|token|listenKey)\s*[:=].*','[REDACTED]'; throw "worker self-test process failed (exit=$($p.ExitCode); stderr=$stderr)" }
if($p.ExitCode -ne 0){ Fail 'worker no-order self-test failed' }
$text = Get-Content $out -Raw
$result = $text | ConvertFrom-Json
$required = @('passed','orders_sent','network_calls','protected_root','child_exit_code')
foreach($field in $required){ if(!($result.PSObject.Properties.Name -contains $field) -or $null -eq $result.$field){ Fail "self-test evidence missing $field" } }
if($result.passed -ne $true -or $result.orders_sent -ne 0 -or $result.network_calls -ne 0 -or $result.child_exit_code -ne 0){ Fail 'self-test evidence failed' }
if([IO.Path]::GetFullPath($result.protected_root) -ne [IO.Path]::GetFullPath($RuntimeRoot)){ Fail 'self-test used unexpected runtime root' }

$hash = (Get-FileHash -LiteralPath "$artifact\scripts\art_execution_host.py" -Algorithm SHA256).Hash
$report = [ordered]@{ generated_at=(Get-Date).ToUniversalTime().ToString('o'); service_account=$ServiceAccount; artifact_sha256=$hash; acl='verified_by_effective_probe'; worker_self_test='PASS_NO_ORDER'; orders_sent=0; next_step='signed Demo preflight and independent permit; not performed by this script' }
$report | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $RuntimeRoot 'deployment_report.json') -Encoding UTF8
Write-Output 'DEPLOYMENT_PASS_NO_ORDER: artifact, ACL boundaries and worker self-test verified.'
