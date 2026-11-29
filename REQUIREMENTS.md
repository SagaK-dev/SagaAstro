# Requirements baseline

Derived from the supplied 26-section Japanese development instructions dated
2026-11-29. This is a traceability summary, not a claim of implementation.

| Original section | Scope | Stage |
|---|---|---|
| 1–2 | Scientific local-first observation, live and recorded streams | M0–M6 |
| 3–4 | Eight-step setup, discovery, validation, skip, resume, preview | M0–M1 |
| 5–7 | Editable settings, revisions, profiles, import/export, recovery | M0–M1 |
| 8 | Dependency-aware calibration invalidation | M0–M3 |
| 9 | Capture interfaces, timing, dropped frames, bounded pipeline | M2 |
| 10–11 | UTC, coordinate transforms, optical/astrometric calibration | M3 |
| 12 | Catalog predictions vs independently observed matches | M4 |
| 13–15 | Temporal candidate extraction, features, false positives | M2, M5 |
| 16 | Radiant and uncertain shower association | M5 |
| 17 | Live GUI, overlays, night display, accessibility | M2–M6 |
| 18–19 | Ring buffer, immutable raw data, metadata and reanalysis | M2–M6 |
| 20–21 | Dependencies, data rights, offline catalogs, performance | M1–M6 |
| 22 | Tests, scientific and performance evaluation | All |
| 23–24 | Development process, documentation, packaging | All |
| 25–26 | No fabrication, no unauthorized transfer/deletion, practical execution | All |

No hardcoded observer coordinates, hardware assumptions or invented measurements.
Unknown values remain null. Pixel-only processing must be independent of
celestial-coordinate readiness. A single camera cannot establish range,
physical altitude, three-dimensional velocity or a heliocentric orbit.
Do not label an uncalibrated score as probability.
