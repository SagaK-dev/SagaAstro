# Development plan

Stages are gated by evidence, not dates. M0 is currently a draft.

| Stage | Scope | Acceptance gate |
|---|---|---|
| M0 | Requirements, architecture, typed nullable config, profile revisions, preliminary setup | Unit CI green; GUI smoke tests; documented unknowns |
| M1 | Complete wizard, draft resume, device/environment discovery, provenance, backup/import/export/migration | Invalid/corrupt inputs, rollback, recovery and profile switching tests |
| M2 | Live/recorded capture, bounded queues, timestamp quality, basic pixel candidates and event storage | Synthetic fixtures, disconnect/drop tests and real recorded replay |
| M3 | Optical models, WCS/plate solving, UTC and coordinate transforms | Independent reference cases, real sky images, residual/uncertainty report |
| M4 | Versioned local catalogs, search, overlay, identification | Prediction vs observed-match tests; catalog rights/source review |
| M5 | Track features, classification and shower radiant association | Labeled real data; precision/recall/F1, false positives per hour, uncertainty |
| M6 | Full GUI, history/reanalysis, security, benchmarks and package | Real device runs, 1080p/30 FPS and latency measured, packaging smoke tests |

M0 does not establish any scientific result. Use NOT_RUN for missing tests and
NOT_ESTABLISHED for unsupported conclusions. A real observation requires
traceable input, timing, calibration and analysis configuration.
