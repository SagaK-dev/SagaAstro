# Development plan — evidence gates

Baseline e0b6c12, run 46267805750: 9/9 jobs successful, 32 tests per video job.
Real hardware and scientific validation remain unestablished.

| Stage | Deliverable | Acceptance gate |
|---|---|---|
| M0 | Settings and preliminary GUI | Cross-platform CI and GUI smoke |
| M1 | Complete setup, recovery, discovery, provenance | Migration, corruption, device and privacy tests |
| M2.1 | Local capture, pixel extraction | Mock/synthetic and real replay |
| M2.2 | Bounded producer, backpressure, drop accounting | Overflow, exception, stop and memory tests |
| M2.3 | Conservative tracks and IDs | Unique, ambiguous, gap and limit tests |
| M2.4 | Pre/post frame archive with hashes | Exact windows, truncation, integrity and no overwrite |
| M2.5 | Profile snapshot and effective parameters | Edits do not change historical snapshot |
| M2.6 | GUI integration, separate writer, reconnect, real replay | Camera, labeled recordings, fault and GUI tests |
| M3.1 | Time and coordinate transforms | Independent references, uncertainty and IERS provenance |
| M3.2 | Optical projection models | Roundtrip and independent geometric tests |
| M3.3 | Plate solving and residuals | Real sky images, withheld-star validation |
| M4 | Catalog search and observed matching | Versioned licensed data and prediction/match distinction |
| M5 | False positives and shower association | Real labeled data, precision/recall/F1 and false positives/hour |
| M6 | Desktop release and benchmarks | Hardware FPS/latency, soak, packaging and security tests |

No stage is complete solely because implementation exists. Keep draft until
acceptance gates are met. No automatic deletion or external data transfer.

## Next acceptance gates
M2.6 archive/reconnect/clock diagnostics implemented; real camera, integrated GUI, full disk limits and real replay still open. M3.1 offline final-IERS coordinate calculation and M3.2 ideal projections are early slices only; independent reference and real calibration tests are required before release. M3.3 must bind valid calibrated solutions to profile revision, camera generation and verified source time.

M3.3 preliminary manual alignment fits fixed-intrinsics attitude with separate withheld correspondences. Next: lens distortion and intrinsic fit, catalog extraction/matching, real sky-image fixtures, provenance binding and validity gate. No VALID solution is generated yet.

## M3.2–M4 implementation slice
Restricted distortion, known-attitude intrinsic fitting, source extraction, local catalog import/prediction, prior-guided mutual matches, robust training fit, withheld diagnostics and small-subset triangle hypotheses implemented. Next gate: real licensed catalog, current-date IERS quality handling, joint fit with measured optics, independent references and real images, robust all-sky index, session generation binding and calibrated overlay. Continue M4 solar-system/shower catalogs only with provenance and independent comparisons.

## M4–M5 slice
- M4: local Gaia export and approximate motion, opt-in bundled IERS-A, solar-system prediction implemented. Full all-sky index, actual licensed data, joint fit, astrometric comparison and calibrated live overlay still open.
- M5: common-frame great-circle diagnostics, circular shower activity/drift, user-supplied apparent radiant comparison, session track context, manual review, event metrics. Automatic false-positive classification and apparent radiant corrections remain open.
- Next: provenance-pinned real catalog and real image/replay fixtures; evaluate independent ephemerides, build indexed all-sky solver, bind calibrated session geometry/exposure and apparent radiant, implement conservative classification with reviewed data. Then M6 GUI/history/benchmarks/package and real hardware acceptance.

## M3/M5/M6 follow-up
Bounded KD-tree neighbor triangle index, unordered PCA endpoints and descriptive track features implemented. Index is limited and not a complete blind all-sky solve. M6 history scan/inspection, exact-source replay, virtual-display GUI smoke and synthetic detector benchmark added. Next: joint fit, real catalog/replay fixtures and independent comparison, integrated live UI, robust physical classification, actual resource monitoring and long-duration hardware performance, packaging and dependency/license audit. Keep scientific gates explicit.

## P0 performance gate
Prioritize exact detector speedup after baseline 9.954 FPS. Preserve original reference engine for regressions; compare all history lengths and exact full detection records, report stage timings and memory. Do not infer full camera performance from detector benchmark. Next full-pipeline replay/soak and package smoke, then remaining calibration and data gates.

M6 packaging slice: internal setuptools wheel and cross-platform isolated import/CLI smoke, no native installer, public publishing, signing, or rights clearance. Recorded synthetic pipeline benchmark added; use measured bottleneck to prioritize storage, then real camera soak and scientific acceptance.

P0 deferred archive: reduce idle encoding with a bounded decoded ring, compare sparse/dense replay, preserve explicit pre-roll availability and disk budget. Keep eager default until real workload and equivalence gates are established. Next stress/soak and resource telemetry.

P0 acceptance: paired same-source archive equivalence and short repeated stress added; require identical semantic outputs when both rings have sufficient capacity. Real continuous camera soak, paced backlog and memory trend remain open.

Paced synthetic 10-second CI and optional bounded process telemetry added. No real-time camera, actual sensor latency or leak proof. Next: longer hardware soak, native integrated UI, calibration and classification gates, dependency and release audit.

P0: measure FIFO residence, bounded parallel trigger/pre-roll batches, compare explicit queue/encoder policies against serial. No automatic defaults change. Manual 10-minute synthetic soak definition added; do not claim execution before evidence. Next: improve sustained load if needed, independent optics and integrated GUI.

Added capture-owned read-only sharing, persistent bounded encoder pool, opportunistic post-roll batches, OpenCV thread-limit experiment, branch-path-triggered 600-second synthetic soak and local joint rotation/focal/center prototype with fixed distortion. No automatic promotion. Next: validate CI and soak, actual hardware, calibrated live overlay, distortion-inclusive joint fitting and independent real catalogs/images.

## Recorded input priority
Extend existing local replay to sequential frame ranges and source frame provenance, desktop headless/preview options, progress/cooperative stop, event CSV/JSON export and generated encoded codec matrix. Next: actual user video acceptance (including VFR/HDR/orientation), independent timestamp/PTS quality, batch selection and annotated playback/clip export, calibrated time-bound overlay. Scientific/hardware gates remain unchanged.

Recorded input review adds explicit sequential multi-file batch and range completion accounting; user source samples, native GUI acceptance, VFR/PTS/HDR validation, timestamp-bound astronomy and annotated video output remain open.

Still-photo priority: separate pixel-only analysis from temporal detection, support bounded RGB/gray photos and 16-bit grayscale, metadata/time provenance, local overlay, optional catalog diagnostic, GUI and batch. Next: real photo acceptance, RAW/HEIC/FITS/large image support, astrometric calibration, annotated video export and verified VFR timestamps.

Photo extension: bounded FITS primary 2D reader with explicit BSCALE/BZERO mapping, optional HEIF pixel-only decode, same-raster catalog regression, photo GUI smoke. Next actual user stills, RAW/large frame handling, independent calibrated geometry and timing, real photo detection evaluation, video PTS/export. No release or hardware gate promotion.

Large-photo opt-in (48 MP source/16 MP analysis cap), explicit pixel-center mapping, no resized astrometry. Next WCS diagnostic, RAW support, photo registration and real-image tests.

Restricted TAN FITS header-derived coordinates, withheld landmark similarity registration and signed overlap-masked pair difference added. Next automatic landmark association, realistic photometric normalization, real user imagery, RAW and video PTS/export. No independent accuracy or motion claims.

Native tiled extraction opt-in; preserve pixel scale, report local threshold and incomplete boundary handling. Next cross-tile component stitching, independent real imagery and similarity association improvements.

Optional bounded triangle-similarity seeds added for rotation/scale; test identity, ambiguity and search budget. Translation remains default. Next real image assessment and multi-frame stacking.

Aligned reference-based grayscale mean and coverage stack, source/derived hashes and bounded candidate retention implemented. Next real images, PSF/photometric normalization, robust stacking, seam-crossing line stitching, RAW and video export/PTS.

Photo pair/stack GUI and full-raster caller-labeled feature evaluation added. Collect actual user-authorized photos with complete label review and compare reproducible source-bound reports; do not interpret feature metrics as meteor classification or independent validation.

Native sparse connected-core line stitching opt-in; no gap inference. Next robust stack normalization, actual labeled imagery and video timing/export.

Relative intensity normalization and robust stack rejection opt-in; independent photometric validity and transient-preserving evaluation remain open.

Dataset-level all-or-nothing micro aggregation with source/label/report hashes, explicit local paths and duplicate rejection. Actual reviewed dataset still required; do not infer scientific metrics from synthetic tests.

Optional RAW Bayer binning with explicit decoder raster provenance, no astrometry; validate generated DNG then actual authorized camera files. Next photo radiant comparison and recorded-video diagnostics.

Same-photo unordered endpoint apparent radiant diagnostic added. Next real images, physical apparent radiant corrections with independently sourced validation, named objects, video output/PTS, packaging. No classification promotion.

Recorded annotated CFR video export added; next event clip batch, VFR PTS preservation, physical radiant corrections, real-camera/photo acceptance and named object overlays.

Event-specific annotated export and source/log/output mapping verifier implemented. Next VFR PTS diagnostics, named solar-system overlays, actual sky and camera files, and installer readiness.

Opt-in PyAV single-stream PTS capture, exact timestamps and interval diagnostics, reanalysis/batch propagation. Next same-decoder export and verified variable-timing output; real hardware/exposure time remains unverified.

Restricted exact millisecond grid VFR export, re-decode timestamps and mapping verification; next arbitrary rational grids, GUI, real inputs and timing/geometry acceptance.

Desktop decoder selection and annotated export window, PTS evidence cross-binding, legacy CFR verification compatibility. Next named celestial object overlays, real-sky validation, HDR/rotation and physical timing, wider VFR grids and installers.

Optional named sky overlay from hash-bound local catalog labels and offline solar-system predictions; no official constellation data bundled. Next desktop controls, actual synthetic raster integration, real-sky acceptance.

Named sky desktop integration, tentative star/planet conflict rejection and synthetic integration. Next local catalog management, real labeled imagery, actual capture sky overlay, and explicit exposure timing. No official constellation dataset bundled.

Local catalog browser and bounded structural search added. Actual catalog data import, rights review and real-sky evaluation remain operator tasks; no auto-download.

Optional asynchronous latest-only diagnostic preview transport and host counters added; next desktop integration and measured display overhead, real hardware validation.

Desktop integrated dashboard opt-in and diagnostic red preview. Next paired paced replay preview overhead, responsive stop and real camera acceptance.

Dashboard resource display and paired paced transport benchmark added; actual native GUI load, real camera, long-duration soak, real astronomy data and live celestial prediction integration remain open.

Fixed-prior diagnostic sky overlay added to dashboard transport. Next desktop config selection, generated recorded-video PTS integration test and actual sky validation. No inferred exposure UTC or identity.

Desktop sky config and all-processed-frame suppression guards added; next actual local data, fixed-camera calibration validation, classification and long-duration tests.

Preflight CLI and predicted-object list reduce configuration errors; real catalog rights, physical camera geometry/clock validation, classification and long-duration hardware acceptance remain open.

Experimental offline track candidate classification; strict PTS, censoring and abstention gates; next source-bound labeled track evaluation and GUI integration. No automatic rejection of evidence.

Classification evaluation and history export added; next independently labeled real observations, false positives per reviewed hour and calibrated operating thresholds. No automatic rejection or confirmed identity.

Evidence-linked review template and archive coverage added. Independent real human labels and real-camera exposure timing are still required before operational use.

## Current highest priority (user change)
P0: multiple-photo specified-target search, including stars, solar-system bodies and artificial satellites. Other enhancements are subordinate. Implemented bounded offline prior-guided search, per-photo midpoint/exposure, local TLE SGP4 and conservative point/line association. Next full synthetic/independent coordinate regressions, desktop workflow, real photo acceptance, automatic plate solving and historical TLE provenance. Do not mark goal complete without actual labeled observations.

P0 target search GUI, repeatable verification and synthetic/historical orbit tests added. Remaining P0 actual independent photo data and convenient typed configuration editor, real exposure/timing uncertainty and automatic per-photo plate solving. No goal completion claim until actual data acceptance.

P0 typed desktop config editor and local multi-photo selection added. Dedicated target-search smoke succeeded on prior commit; newest CI pending. Next P0 convenient per-image blind plate solving, real catalog subset import, historical TLE selection and actual independently reviewed photo acceptance. Other features remain subordinate.

P0 orientation-free known-intrinsics search integrated with bounded triangle hypotheses and source-withheld residual gate. Next convenient model creation, rejection regressions, real catalog and actual photos. Unknown focal length and fully blind scale solve remain open.

P0 model builder with explicit intrinsics and per-photo alignment diagnostics added. Next catalog setup and independent actual photo testing, plus scale estimation where possible.

P0 strengthen orientation-free validation with changing raster orientation and false-hypothesis rejection. Actual catalog coverage and real photo acceptance remain required.

User priority expanded: rough date/time/direction camera-photo discovery, candidate constellation/star/body/satellite list and selection-driven overlay. First bounded engine implemented; next desktop workflow and actual reference data imports; no all-sky/time completeness claim.

P0 discovery GUI and local HYG/Western importer implemented. Next measured scale/time search coverage, real catalog integration and independent actual camera photo acceptance.

P0 algorithm only: optimize seed search, distinguish sampled motion coincidence from exact-time candidate, explicit abstention. Continuous scale search and satellite temporal coverage remain open; actual data acceptance not yet established.

P0 default continuous centered-pinhole focal proposal integrated. Remaining arbitrary distortion, dense actual sky catalog coverage, actual camera imagery and satellite window/trail uncertainty. UI deferred.

P0 short-window satellite temporal sampling and explicit fixed-camera exposure trail association added. Broader than 120 s still coarse; real camera tests, independent labeled sky, catalog completeness and orbit timing uncertainty remain blockers. UI deferred.

Non-GUI per-photo discovery batch and verification added for real-data acceptance work. Review gate: no scientific completion until independent photo set, historical TLE provenance, calibration uncertainty, missed events and false candidate metrics. UI deferred.

P0 independent labeled discovery evaluation infrastructure implemented. Next actual reference-catalog stress and independent actual camera data; metrics not invented.

P0 actual catalog coordinate stress measurement added; inspect results and fix bottlenecks before independent photo acceptance.

P0 real-coordinate dense-catalog failure reproduced and corrected for two synthetic fields. Require pinned fixture regression in CI. Next diversify independent real camera photos and actual moving-body/satellite cases, review missed 50deg star, lens distortion, wide date windows. UI unchanged.

P0 local radial recovery integrated conservatively; next broaden real-coordinate synthetic stress to varied fields, distorted images, actual photo labels, and inspect failures. No UI changes.

Measure diversity and resolve specific failures; actual photo acceptance remains P0.

Diversity revealed narrow unknown-FOV ambiguity and negative radial unknown-FOV failure. Refine accepted fixed models without discarding existing verified associations; next bounded competing focal hypotheses with separate withheld validation, unknown radial proposal and real photos.
