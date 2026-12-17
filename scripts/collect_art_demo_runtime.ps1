param(
    [string]$Journal = "data/art_demo/phase2_6a_preflight.sqlite3",
    [string]$Output = "data/art_demo/diagnostics/latest_runtime_report.json",
    [int]$IntervalSeconds = 20
)

$ErrorActionPreference = "Stop"
$started = Get-Date
$root = (Get-Location).Path
if([IO.Path]::IsPathRooted($Journal)){ $journalPath=[IO.Path]::GetFullPath($Journal) } else { $journalPath=[IO.Path]::GetFullPath((Join-Path $root $Journal)) }
if([IO.Path]::IsPathRooted($Output)){ $outputPath=[IO.Path]::GetFullPath($Output) } else { $outputPath=[IO.Path]::GetFullPath((Join-Path $root $Output)) }
$python = Join-Path $root ".venv\Scripts\python.exe"

function Get-RunnerEvidence {
    try {
        $items = @(Get-CimInstance Win32_Process -ErrorAction Stop |
            Where-Object { $_.Name -match '^python(\.exe)?$' -and $_.CommandLine -match '-m\s+bottrading\.art_demo\b.*\brun\s*$' })
        $processes = @($items | ForEach-Object {
            $p = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
            [ordered]@{ pid=$_.ProcessId; start_time=if($p){$p.StartTime.ToUniversalTime().ToString('o')}else{$null}; command='redacted_art_demo_runner' }
        })
        return [ordered]@{ available=$true; processes=$processes }
    } catch {
        # Restricted PowerShell hosts may deny CIM.  Do not infer a runner from
        # an unrelated process; report process visibility as unavailable.
        return [ordered]@{ available=$false; processes=@() }
    }
}

function Read-Journal {
    if (!(Test-Path -LiteralPath $journalPath)) { return [ordered]@{ exists=$false } }
    $reader = Join-Path $root "scripts\read_art_demo_journal.py"
    $raw = & $python $reader $journalPath 2>$null
    if($LASTEXITCODE -ne 0 -or !$raw){ return [ordered]@{ exists=$true; read_only=$true; error='python_reader_failed' } }
    try { return ($raw -join "`n") | ConvertFrom-Json }
    catch { return [ordered]@{ exists=$true; read_only=$true; error='invalid_reader_json' } }
}

$snapshots = @()
for($i=0; $i -lt 4; $i++) {
    $proc = Get-RunnerEvidence
    $j = Read-Journal
    $snapshots += [ordered]@{ observed_at=(Get-Date).ToUniversalTime().ToString('o'); runner_processes=$proc; journal=$j }
    if($i -lt 3){ Start-Sleep -Seconds $IntervalSeconds }
}

$last = $snapshots[-1].journal
$allProcesses = @($snapshots | ForEach-Object { $_.runner_processes })
$processAvailable = @($snapshots | Where-Object { $_.runner_processes.available -eq $true }).Count -eq 4
$processIds = @($snapshots | ForEach-Object { @($_.runner_processes.processes) | ForEach-Object { $_.pid } })
$samePid = ($processIds.Count -eq 4 -and (@($processIds | Select-Object -Unique).Count -eq 1))
$journalPids = @($snapshots | ForEach-Object { if($_.journal.snapshot){ $_.journal.snapshot.runner_pid } })
$pidMatchesJournal = ($journalPids.Count -eq 4 -and $processIds.Count -eq 4 -and (($processIds | ForEach-Object -Begin {$i=0} -Process { $v=($_ -eq $journalPids[$i]); $i++; $v }) -notcontains $false))
$processStarts = @($snapshots | ForEach-Object { @($_.runner_processes.processes) | ForEach-Object { $_.start_time } })
$sameProcessStart = ($processStarts.Count -eq 4 -and (@($processStarts | Select-Object -Unique).Count -eq 1) -and $processStarts[0])
$safeSnapshots = @()
$heartbeatFresh = @()
$runnerIds = @()
foreach($item in $snapshots){
    $j=$item.journal; $s=$j.snapshot
    if($s){
        $observedMs = [DateTimeOffset]::Parse($item.observed_at).ToUnixTimeMilliseconds()
        $age = if($s.runner_heartbeat_ms){ ($observedMs - [int64]$s.runner_heartbeat_ms) } else { $null }
        $heartbeatFresh += ($null -ne $age -and $age -ge 0 -and $age -le 10000)
        $runnerIds += $s.runner_id
        $safeSnapshots += ($s.state -eq 'FLAT' -and $s.operator_armed -eq $false -and $s.new_entries -eq $false -and $s.entry_eligible -eq $false -and $s.exchange_verified -eq $true -and [decimal]$s.position_qty -eq 0 -and $null -eq $s.pending_id -and [int]$s.orders -eq 0 -and [int]$j.unresolved_intents -eq 0 -and [int]$j.pending_commands -eq 0)
    } else { $safeSnapshots += $false; $heartbeatFresh += $false }
}
$sameRunnerId = ($runnerIds.Count -eq 4 -and $runnerIds -notcontains $null -and @($runnerIds | Select-Object -Unique).Count -eq 1)
$safeFailureReasons = @()
for($i=0; $i -lt $snapshots.Count; $i++) {
    $s=$snapshots[$i].journal.snapshot; $j=$snapshots[$i].journal
    if(!$s){$safeFailureReasons += "snapshot_${i}:missing_snapshot"; continue}
    if($s.state -ne 'FLAT'){$safeFailureReasons += "snapshot_${i}:state_$($s.state)"}
    if($s.operator_armed -ne $false){$safeFailureReasons += "snapshot_${i}:operator_armed"}
    if($s.new_entries -ne $false){$safeFailureReasons += "snapshot_${i}:new_entries_enabled"}
    if($s.entry_eligible -ne $false){$safeFailureReasons += "snapshot_${i}:entry_eligible"}
    if($s.exchange_verified -ne $true){$safeFailureReasons += "snapshot_${i}:exchange_unverified"}
    if([decimal]$s.position_qty -ne 0){$safeFailureReasons += "snapshot_${i}:position_exposed"}
    if($null -ne $s.pending_id){$safeFailureReasons += "snapshot_${i}:pending_id"}
    if([int]$s.orders -ne 0){$safeFailureReasons += "snapshot_${i}:orders_nonzero"}
    if([int]$j.unresolved_intents -ne 0){$safeFailureReasons += "snapshot_${i}:unresolved_intents"}
    if([int]$j.pending_commands -ne 0){$safeFailureReasons += "snapshot_${i}:pending_commands"}
}
$heartbeatProgression = $false
$hb = @($snapshots | ForEach-Object { if($_.journal.snapshot){ [int64]$_.journal.snapshot.runner_heartbeat_ms } })
if($hb.Count -eq 4){ $heartbeatProgression = (($hb[1] -gt $hb[0]) -and ($hb[2] -gt $hb[1]) -and ($hb[3] -gt $hb[2])) }
$safe = ($processAvailable -and $samePid -and $pidMatchesJournal -and $sameProcessStart -and $sameRunnerId -and $heartbeatProgression -and (@($heartbeatFresh | Where-Object {$_ -eq $false}).Count -eq 0) -and (@($safeSnapshots | Where-Object {$_ -eq $false}).Count -eq 0))
$classification = if($last.error -or !$last.exists){'NO_GO'} elseif($safe){'PASS_READ_ONLY'} else {'INCONCLUSIVE'}
$report=[ordered]@{
    generated_at=(Get-Date).ToUniversalTime().ToString('o'); host=$env:COMPUTERNAME; username_present=[bool]$env:USERNAME
    journal=(Resolve-Path -LiteralPath $journalPath -ErrorAction SilentlyContinue).Path; runner_process_evidence=$allProcesses
    snapshots=$snapshots; final_exchange_verified=$last.snapshot.exchange_verified; entry_safety=$safe
    identity_checks=[ordered]@{process_visibility_complete=$processAvailable;same_pid=$samePid;pid_matches_journal=$pidMatchesJournal;same_process_start=$sameProcessStart;same_runner_id=$sameRunnerId;heartbeat_fresh_all=$heartbeatFresh -notcontains $false;heartbeat_progression=$heartbeatProgression;safe_state_all=$safeSnapshots -notcontains $false}
    safe_state_failures=$safeFailureReasons
    unknowns=@('private user-stream execution-event integration is not inferred from heartbeat','credentials and authentication material are never collected')
    classification=$classification
}
New-Item -ItemType Directory -Force -Path (Split-Path $outputPath) | Out-Null
$report | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $outputPath -Encoding UTF8
Write-Output ("Wrote sanitized report: " + $outputPath)
