param(
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit",
    [Parameter(Mandatory=$true)][string]$ServiceAccount
)

$ErrorActionPreference = "Stop"
if($WorkerRoot -like "$(Get-Location)*" -or $PermitRoot -like "$(Get-Location)*") {
    throw "Worker and permit roots must be outside the repository"
}
New-Item -ItemType Directory -Force -Path $WorkerRoot,$PermitRoot | Out-Null
# Operator runs this script in an elevated PowerShell.  ACL changes are explicit
# and must be reviewed for the chosen service account before execution.
if($ServiceAccount -eq "$env:USERDOMAIN\$env:USERNAME" -or $ServiceAccount -eq $env:USERNAME){ throw "ServiceAccount must not be the interactive/Codex user" }
icacls $PermitRoot /inheritance:r /grant:r "${ServiceAccount}:(OI)(CI)(R,W)" | Out-Null
icacls $WorkerRoot /inheritance:r /grant:r "${ServiceAccount}:(OI)(CI)(RX,W)" | Out-Null
Write-Output "Provisioned external worker/permit directories for the separate service account. Verify ACL output and service identity before use."
