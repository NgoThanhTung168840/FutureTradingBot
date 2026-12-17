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
            Where-Object { $_.Name -match '^python(\.exe)?$' -and $_.CommandLine -match 'bottrading\.art_demo' })
        return @($items | ForEach-Object {
            $p = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
            [ordered]@{ pid=$_.ProcessId; start_time=if($p){$p.StartTime.ToUniversalTime().ToString('o')}else{$null}; command='redacted_art_demo_runner' }
        })
    } catch {
        # Restricted PowerShell hosts may deny CIM.  Do not infer a runner from
        # an unrelated process; report process visibility as unavailable.
        return @()
    }
}

function Read-Journal {
    if (!(Test-Path -LiteralPath $journalPath)) { return [ordered]@{ exists=$false } }
    $code = @'
import json, sqlite3, sys, time
p=sys.argv[1]
out={'exists':True,'read_only':True}
try:
 c=sqlite3.connect('file:'+p+'?mode=ro', uri=True)
 tables={r[0] for r in c.execute("select name from sqlite_master where type='table'")}
 if 'state' in tables:
  state=dict(c.execute('select key,value from state'))
  import json as j
  snap=j.loads(state.get('runtime_snapshot','{}')) if state.get('runtime_snapshot') else {}
  out['snapshot']={k:snap.get(k) for k in ('state','operator_armed','new_entries','entry_eligible','position_qty','position_side','pending_id','orders','exchange_verified','runner_pid','runner_heartbeat_ms','last_valid_market_age_ms')}
  out['snapshot']['journal_state']=state.get('state')
 if 'intents' in tables: out['unresolved_intents']=c.execute("select count(*) from intents where status not in ('FILLED','CANCELED','EXPIRED_AFTER_FLAT_VERIFIED')").fetchone()[0]
 if 'commands' in tables: out['pending_commands']=c.execute("select count(*) from commands where status not in ('DONE','REJECTED')").fetchone()[0]
 if 'events' in tables:
  rows=c.execute("select kind,payload,ts_ms from events where ts_ms >= ? order by ts_ms desc limit 100",(int(time.time()*1000)-120000,)).fetchall()
  kinds={}
  for k,p,t in rows: kinds[k]=kinds.get(k,0)+1
  out['recent_event_counts']=kinds
  out['stream_health_events']=[{'ts_ms':t,'payload':p} for k,p,t in rows if k=='stream_health'][-10:]
  out['error_events']=[{'kind':k,'ts_ms':t} for k,p,t in rows if 'error' in k or 'failure' in k][-20:]
 c.close()
except Exception as e: out={'exists':True,'read_only':True,'error':type(e).__name__}
print(json.dumps(out,separators=(',',':')))
'@
    & $python -c $code $journalPath
}

$snapshots = @()
for($i=0; $i -lt 4; $i++) {
    $proc = @(Get-RunnerEvidence)
    $j = Read-Journal | ConvertFrom-Json
    $snapshots += [ordered]@{ observed_at=(Get-Date).ToUniversalTime().ToString('o'); runner_processes=$proc; journal=$j }
    if($i -lt 3){ Start-Sleep -Seconds $IntervalSeconds }
}

$allProcesses = @($snapshots | ForEach-Object { $_.runner_processes })
$last = $snapshots[-1].journal
$pidEvidence = @($allProcesses | ForEach-Object { $_.pid })
$safe = $false
if($last -and $last.snapshot){
    $s=$last.snapshot
    $safe = ($s.state -eq 'FLAT' -and $s.operator_armed -eq $false -and $s.new_entries -eq $false -and $s.entry_eligible -eq $false -and [int]$s.orders -eq 0 -and [int]$last.unresolved_intents -eq 0 -and [int]$last.pending_commands -eq 0)
}
$classification = if($safe -and $pidEvidence.Count -gt 0){'PASS_READ_ONLY'} elseif($last.error -or !$last.exists){'NO_GO'} else {'INCONCLUSIVE'}
$report=[ordered]@{
    generated_at=(Get-Date).ToUniversalTime().ToString('o'); host=$env:COMPUTERNAME; username_present=[bool]$env:USERNAME
    journal=(Resolve-Path -LiteralPath $journalPath -ErrorAction SilentlyContinue).Path; runner_process_evidence=$allProcesses
    snapshots=$snapshots; final_exchange_verified=$last.snapshot.exchange_verified; entry_safety=$safe
    unknowns=@('private user-stream execution-event integration is not inferred from heartbeat','credentials and authentication material are never collected')
    classification=$classification
}
New-Item -ItemType Directory -Force -Path (Split-Path $outputPath) | Out-Null
$report | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $outputPath -Encoding UTF8
Write-Output ("Wrote sanitized report: " + $outputPath)
