param(
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit",
    [string]$RuntimeRoot = "$env:ProgramData\FutureTradingBotRuntime",
    [string]$PythonRuntimeRoot = "$env:ProgramData\FutureTradingPython",
    [Parameter(Mandatory=$true)][string]$ServiceAccount
)

$ErrorActionPreference = "Stop"
if($WorkerRoot -like "$(Get-Location)*" -or $PermitRoot -like "$(Get-Location)*") {
    throw "Worker and permit roots must be outside the repository"
}
New-Item -ItemType Directory -Force -Path $WorkerRoot,$PermitRoot,$RuntimeRoot,$PythonRuntimeRoot | Out-Null
# Operator runs this script in an elevated PowerShell.  ACL changes are explicit
# and must be reviewed for the chosen service account before execution.
if($ServiceAccount -eq "$env:USERDOMAIN\$env:USERNAME" -or $ServiceAccount -eq $env:USERNAME){ throw "ServiceAccount must not be the interactive/Codex user" }
foreach($path in @($WorkerRoot,$PermitRoot,$RuntimeRoot,$PythonRuntimeRoot)) {
    # Preserve recovery access explicitly; this does not remove Administrators
    # or SYSTEM and is safe to repeat.
    icacls $path /grant:r "SYSTEM:(OI)(CI)(F)" "Administrators:(OI)(CI)(F)" | Out-Null
    # Remove inherited user/group ACEs after explicit recovery grants. This is
    # intentionally limited to these dedicated external roots.
    icacls $path /inheritance:r | Out-Null
}
# Remove only the worker's prior grant, then apply least privilege per boundary.
icacls $WorkerRoot /remove:g $ServiceAccount | Out-Null
icacls $PermitRoot /remove:g $ServiceAccount | Out-Null
icacls $RuntimeRoot /remove:g $ServiceAccount | Out-Null
icacls $PythonRuntimeRoot /remove:g $ServiceAccount | Out-Null
icacls $WorkerRoot /grant "${ServiceAccount}:(OI)(CI)(RX)" | Out-Null
icacls $PermitRoot /grant "${ServiceAccount}:(OI)(CI)(R)" | Out-Null
icacls $RuntimeRoot /grant "${ServiceAccount}:(OI)(CI)(M)" | Out-Null
icacls $PythonRuntimeRoot /grant "${ServiceAccount}:(OI)(CI)(RX)" | Out-Null
Write-Output "Provisioned immutable worker, read-only permit and writable runtime boundaries. Run verify_art_worker_acl.ps1 before use."
