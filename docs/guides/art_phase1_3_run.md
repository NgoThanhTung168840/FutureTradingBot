# ART Phase 1.3 reproduction

Use Python 3.10+ from the repository root. Phase 1, 1.1 and 1.2 outputs remain in their existing directories. Phase 1.3 writes only to `results/art_phase1_3/` and `docs/reports/art_phase1_3_feasibility_gate.md`.

```powershell
$env:PYTHONPATH='src'
python -m pytest -q
python -m bottrading.art_phase1_3_evaa
python -m bottrading.art_volatility_diagnostics --out results/art_phase1_3 --symbols EVAAUSDT
python -m bottrading.art_capital_feasibility
python -m bottrading.art_phase1_3_report
```

The EVAA commands currently fail closed or report `blocked_coverage` because the UTC 2026-12-04 verified archive is missing. The full volatility command must not be replaced with a partial six-day run. Its cache fingerprint includes the selected window, code, manifest, and contents of each normalized partition. A missing day is rejected before scanning; a changed partition invalidates the cache. Phase 1.2's partial EVAA volatility JSON is left untouched.

The observed official ZIP and CHECKSUM HTTP statuses and check time are saved in `data/art_phase1_3/archive_check.json`.

When the official archive and checksum appear, collect the single UTC day into the original ART data root:

```powershell
python -m bottrading.collect download --start 2026-12-04 --end 2026-12-04 --symbols EVAAUSDT --kind aggTrades --root data/art_phase1_live/EVAAUSDT --workers 1
python -m bottrading.audit --root data/art_phase1_live/EVAAUSDT
python -m bottrading.art_phase1_3_evaa
python -m bottrading.art_volatility_diagnostics --out results/art_phase1_3 --symbols EVAAUSDT
python -m bottrading.art_capital_feasibility --symbols EVAAUSDT
python -m bottrading.art_phase1_3_report
```

Inspect the new manifest and audit JSON. The audit can report gaps in underlying trade IDs even when aggregate event IDs and timestamps are continuous; do not delete events to hide those findings. The EVAA runner checks the exact half-open `[2026-11-28T17:00Z, 2026-12-04T17:00Z)` boundary and writes no PnL unless it passes. It runs only locked V2 D=100 bps, E=200 bps, cost=13 bps and latency=1000 ms under both strict 10-second timeout and delayed next-trade proxy. The latter is not a real market fill.

The capital audit uses Phase 1.2's AIA strict and FIGHT delayed ledgers, current exchangeInfo filters, and a quantity sized at each entry signal to 101% of 5 USDT. It checks 100, 1,000 and 1,000,000 USDT initial cash without leverage at every exposed trade event and stops at first cash failure or unverifiable order-filter proxy. Binance MARKET minimum notional uses mark price, which is absent from the trade tape; a trade-price notional below 5 USDT is a flag, not proof of exchange rejection. The large capital scenario is diagnostic only. FIGHT's strict branch remains invalid and cannot be made executable by its delayed capital audit.
