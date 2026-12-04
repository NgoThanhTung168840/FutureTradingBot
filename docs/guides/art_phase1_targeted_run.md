# Reproduce ART on AIA, EVAA and FIGHT

Windows are fixed and half-open. They correspond to Asia/Bangkok midnight boundaries:

| Symbol | UTC start | UTC end exclusive |
|---|---|---|
| AIAUSDT | 2026-12-02 17:00 | 2026-12-04 17:00 |
| EVAAUSDT | 2026-11-28 17:00 | 2026-12-04 17:00 |
| FIGHTUSDT | 2026-11-28 17:00 | 2026-12-04 17:00 |

The old ART outputs under `results/art_phase1/` and old datasets are untouched. Use `PYTHONPATH=src` or `python -m pip install -e .` from the repo root.

```powershell
$env:PYTHONPATH='src'
python -m bottrading.collect universe --root data/art_phase1_live
python -m bottrading.collect download --start 2026-12-02 --end 2026-12-03 --symbols AIAUSDT --kind aggTrades --root data/art_phase1_live/AIAUSDT --workers 3
python -m bottrading.collect download --start 2026-11-28 --end 2026-12-03 --symbols EVAAUSDT --kind aggTrades --root data/art_phase1_live/EVAAUSDT --workers 1
python -m bottrading.collect download --start 2026-11-28 --end 2026-12-03 --symbols FIGHTUSDT --kind aggTrades --root data/art_phase1_live/FIGHTUSDT --workers 3
```

These commands require public Binance HTTPS access. The collector verifies archive SHA-256, saves raw and normalized files, and appends manifest records. Run `python -m bottrading.audit --root data/art_phase1_live/AIAUSDT` (and each other symbol) to inspect duplicate, trade-ID gap and timestamp findings. The audit exits nonzero even for underlying trade-ID gaps; investigate its JSON rather than deleting those rows.

At the time of the initial run, the official UTC 2026-12-04 daily ZIPs were not published. `art_live_data` uses the official public aggTrades API to capture exactly `[2026-12-04 00:00, 2026-12-04 17:00)` per symbol, paginates by aggregate ID, checks sequence and timestamp order, and records the first event at or beyond 17:00. It fails closed if the end boundary cannot be reached. API rate limits can make high-volume symbols impractical; wait for the verified daily archive instead. Once the December 4 archive is published, download it with the existing collector for the affected symbol using `--start 2026-12-04 --end 2026-12-04` and the same root. The runner accepts a verified complete archive for that day and stops at the first event at/after 17:00. Do not silently substitute a partial API file.

```powershell
python -m bottrading.art_live_data AIAUSDT
python -m bottrading.art_live_data EVAAUSDT
python -m bottrading.art_live_data FIGHTUSDT
python -m pytest -q
python -m bottrading.art_targeted
python -m bottrading.art_targeted_report
```

The runner only emits PnL for symbols whose every partition passes coverage checks. It records other symbols as blockers in `results/art_phase1_targeted/summary.json`. `results.csv` has one row per valid configuration; hourly and Bangkok-day MTM marks are in JSON. No bar sampling is applied. The user-selected windows are exploratory and cannot be treated as an untouched holdout.
