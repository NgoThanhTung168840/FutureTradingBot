param(
    [string]$WorkerRoot = "$env:ProgramData\FutureTradingBotWorker",
    [string]$PermitRoot = "$env:ProgramData\FutureTradingBotPermit"
)

$ErrorActionPreference = "Stop"
if($WorkerRoot -like "$(Get-Location)*" -or $PermitRoot -like "$(Get-Location)*") {
    throw "Worker and permit roots must be outside the repository"
}
New-Item -ItemType Directory -Force -Path $WorkerRoot,$PermitRoot | Out-Null
# Operator runs this script in an elevated PowerShell.  ACL changes are explicit
# and must be reviewed for the chosen service account before execution.
$account = "$env:USERDOMAIN\$env:USERNAME"
icacls $PermitRoot /inheritance:r /grant:r "${account}:(OI)(CI)(R,W)" | Out-Null
Write-Output "Provisioned external worker/permit directories. Review ACL and service account before placing a permit."
