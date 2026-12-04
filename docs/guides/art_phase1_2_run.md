# ART Phase 1.2 reproduction

For byte-for-byte Phase 1.2 reproduction, use commit `68df040`. From Phase 1.3 onward, the volatility runner requires fingerprinted cache entries and rejects the legacy Phase 1.2 cache in place; use a new `--out` directory for any new diagnostic run. Published Phase 1.2 outputs remain unchanged.

Run from the repository root with Python 3.10+ and `PYTHONPATH=src`. Phase 1/1.1 source data remain under `data/art_phase1_live/`; their prior JSON/CSV outputs are not overwritten. The new outputs are under `results/art_phase1_2/`.

```powershell
$env:PYTHONPATH='src'
python -m pytest -q
python -m bottrading.art_volatility_diagnostics
python -m bottrading.art_execution_diagnostics
python -m bottrading.art_primary_ledger
python -m bottrading.art_phase1_2_report
```

The execution diagnostic fixes V2 at D=100 bps, E=200 bps and cost=13 bps. It computes latency 0/100/250/500/1000/2000 ms with the strict 10-second timeout and with the delayed first-trade price proxy. This is a targeted sensitivity, not another E/D search. The old ART full-grid 0/1000 ms results are kept in `results/art_phase1_targeted/`.

Output fingerprints include code, manifest and API metadata for each symbol. A mismatched saved diagnostic is rejected. The Phase 1.1 replay checkpoint now requires a matching fingerprint file; a legacy checkpoint without one must be moved aside before a new replay. Moving it does not alter the published Phase 1.1 summary.

EVAA requires the official UTC 2026-12-04 daily archive. Check whether it is published, then use the existing collector with `--start 2026-12-04 --end 2026-12-04 --symbols EVAAUSDT --kind aggTrades --root data/art_phase1_live/EVAAUSDT --workers 1`; verify manifest and audit before running `art_targeted` again. Keep the original `[2026-11-28T17:00Z, 2026-12-04T17:00Z)` window. The volatility diagnostic currently labels its EVAA profile incomplete until this partition is added.

The optional bookDepth probe is `data/art_phase1_2_microstructure/AIAUSDT-bookDepth-2026-12-03.zip` with its official `.CHECKSUM` file. The ZIP is local and ignored by Git. It is a sparse depth-by-percentage archive and cannot supply historical BBO fills.
