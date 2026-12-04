# Reproduce ART Phase 1

This guide reproduces the **archived SOL/DOGE/AVAX experiment**. The current user-specified AIA/EVAA/FIGHT windows are documented in [art_phase1_targeted_run.md](art_phase1_targeted_run.md); use that guide for the current empirical scope. Historical results remain intact for comparison.

From the repository root, install `python -m pip install -e .` and `python -m pip install pytest`. The replay uses only the Python standard library. The data root is `data/phase2_2/normalized/aggTrades/{SOLUSDT,DOGEUSDT,AVAXUSDT}` with each UTC day from 2026-10-01 through 2026-11-04 present exactly once as CSV.GZ or Parquet.

```powershell
python -m pytest -q
python -m bottrading.art_synthetic
python -m bottrading.art --synthetic-only
python -m bottrading.art --root data/phase2_2 --out results/art_phase1
python -m bottrading.art_report
```

The full run emits `summary.json` with per-config daily marks and resource timing, `monte_carlo.json`, a flat `results.csv`, equity/drawdown SVGs and `docs/reports/art_phase1_feasibility.md`. The default is the complete 3-coin, 35-day, 3-D, 4-version, 4-cost, 2-latency grid. No sampling is applied. `--symbols` may restrict a resource benchmark, but such a partial run must not replace the full result. An unpriced latency fill marks that configuration invalid in `invalid.partial.jsonl` and `summary.json`; it is not silently dropped from the denominator. A missing partition raises an error. `results.partial.jsonl` is an append-only checkpoint for resuming a long replay.

The empirical interval is exploratory and has been viewed in earlier studies. This command does not read the old untouched holdout. Price-unit PnL is for one coin unit; compare `net_bps_initial` within a coin rather than raw price-unit PnL across coins. Cost and fill are proxies, not executable order results.
