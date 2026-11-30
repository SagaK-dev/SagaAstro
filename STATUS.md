# Evidence status

| Area | Status |
|---|---|
| Requirements traceability / proposed architecture | Draft |
| Typed config / local SQLite profiles | Implemented, verification pending |
| Eight-step preliminary editor | Implemented, GUI smoke test NOT_RUN |
| Local runtime inventory | Implemented; GPU and Windows RAM unknown |
| Camera discovery | Explicit limited-index OpenCV probe prototype; real devices NOT_RUN |
| Validated draft save/resume, JSON exchange, backup and non-destructive recovery | Implemented; new CI pending |
| Full schema migrations / per-field provenance | NOT_IMPLEMENTED |
| Local file / camera capture and per-frame positive transient extraction | Experimental CLI, mocked/synthetic tests added; CI pending |
| M2.2–5 bounded producer, heuristic tracks, PNG evidence and partial profile application | Implemented; run 46268624089 passed all 9 jobs; review fixes and verifier CI pending |
| Desktop observation launcher (separate process/preview) | Implemented; GUI smoke NOT_RUN |
| Bounded archive worker, opt-in reconnect, host timing diagnostics | Implemented; CI pending; real camera NOT_RUN |
| Integrated rendering, full profile application | NOT_IMPLEMENTED |
| Offline time/ICRS/AltAz calculation and ideal camera projections | Prototype; CI pending; independent accuracy NOT_ESTABLISHED |
| Known-correspondence attitude fit and withheld residual diagnostic | Prototype; CI pending; calibration NOT_ESTABLISHED |
| Blind plate solving, distortion, calibrated overlay, catalogs, classification, shower inference | NOT_IMPLEMENTED |
| Scientific validity | NOT_ESTABLISHED |
| Real hardware / throughput / latency | NOT_RUN |
| Automated tests | Baseline 0c7ae96 run 46268908985 passed 9/9; latest CI pending |

No scientific or hardware performance claim is supported by M0.
