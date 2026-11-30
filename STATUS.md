# Evidence status

| Area | Status |
|---|---|
| M0–M1 configuration, profile revisions, drafts, exchange and recovery | Implemented; cross-platform tests; full GUI/migrations/provenance open |
| M2 capture, tracking, archive and observation launcher | Implemented prototype; mock/synthetic/encoded replay tests; real hardware/GUI NOT_RUN |
| M3.1 offline time and ICRS/AltAz | Prototype; final IERS-B coverage only; independent accuracy NOT_ESTABLISHED |
| M3.2 ideal/restricted distorted optical models and fixed-attitude intrinsics | Implemented prototype; synthetic tests |
| M3.3 manual and RANSAC attitude fit, withheld diagnostics, bounded triangle hypotheses | Prototype; no VALID calibration; all-sky solving NOT_IMPLEMENTED |
| M4 local declared-provenance catalog, point sources, predicted/associated diagnostic overlay | Prototype; actual catalog licensing and real-sky identification NOT_ESTABLISHED |
| Real meteor classification and shower association | NOT_IMPLEMENTED |
| Real hardware, GUI smoke, long duration, performance, independent scientific validation | NOT_RUN / NOT_ESTABLISHED |

CI evidence: baseline 098f4fc run 46368218750 12/12 (85 tests per combined job); c8f4d80 run 46368670185 12/12; 7d197cb run 46368876874 12/12. Subsequent changes require their own CI. Latest PR description records checked run IDs.

M4 follow-up: Gaia DR3 local import and proper-motion prototype, offline IERS-A opt-in and built-in solar-system predictions added; CI pending. No real Gaia export or rights clearance.
