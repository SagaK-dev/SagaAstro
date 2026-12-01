# SagaAstro

Local-first astronomical observation and meteor-candidate analysis software.

## M0/M1: configuration foundation (draft)
Python 3.11+; configuration and CLI use only the standard library.
On Windows, Python's standard installer normally includes Tkinter.

```sh
python -m sagaastro
python -m sagaastro --db ./observations.sqlite3
python -m unittest discover -s tests -v
```

The GUI provides a preliminary eight-section setup and editable profiles. Unknown
values are left blank. A profile can be saved without a known camera or site.
Setup drafts can be saved and resumed. Local profile JSON export/import, revision restore,
and non-overwriting SQLite backup/recovery are available. Environment inventory reports
only detected data. The program does not yet identify astronomical objects.
Do not interpret readiness labels as a verified calibration or observation.

Configuration is saved locally using SQLite transactions and append-only revisions.
No external API calls, camera permissions, or automatic deletion are performed.
See DEVELOPMENT_PLAN.md, REQUIREMENTS.md, ARCHITECTURE.md and STATUS.md.

Recover a backup without overwriting the original: `python -m sagaastro.recover BACKUP NEW_DB`.

Hardware and scientific validation: NOT_RUN / NOT_ESTABLISHED.

## Experimental local video (M2 prototype)
```sh
python -m pip install -r requirements-video.txt
python -m sagaastro.video --probe 0 1
python -m sagaastro.video --file sample.mp4 --preview --output candidates.jsonl
python -m sagaastro.video --camera 0 --preview
```
Only explicitly selected local files or camera indices are accepted. The video
CLI does not yet apply observation profiles or perform temporal track linking.
Positive transient components are not confirmed meteors. Source exposure
timestamps, dropped frames and absolute astronomical coordinates are unknown.
The detector accepts decoded uint8 grayscale/BGR frames only. The CLI records
host arrival time and backend media position separately. It is a synchronous
prototype, not a real-time performance guarantee. Output is new JSONL, not
raw clips. Dependency ranges are provisional; lockfiles and license audit pending.

## Observation sessions (experimental)

`python -m sagaastro.observe --file sample.mp4 --session session-001`

See OBSERVATION.md for limits, local archive, tracking and profile snapshots.

Select a saved profile in the settings window and choose Observe camera or
Analyze video to launch a local preview subprocess. This launcher is experimental.
Verify a completed archive with `python -m sagaastro.verify session-001`.

## Offline sky calculation (experimental)

`python -m pip install -r requirements-astro.txt`

`python -m sagaastro.sky --utc 2020-01-01T00:00:00Z --longitude 138 --latitude 35 --height 10 --icrs 100 20`

Coordinates above are a synthetic example, not user settings. Final bundled IERS-B only; dates outside coverage are rejected. No link to measured frames or calibrated overlay yet. Ideal camera projections are provided separately. See CALIBRATION.md.

Manual attitude diagnostic: `python -m sagaastro.align correspondences.json alignment.json` (known star directions supplied by caller; see CALIBRATION.md). Not blind plate solving.

## Local stellar image diagnostic

See PLATE_DIAGNOSTIC.md for local catalog import, source extraction, matching,
RANSAC residuals and optional diagnostic overlay. No real catalog bundled;
no validated calibration or blind all-sky solver.

## Solar-system and meteor diagnostics (experimental)
`python -m sagaastro.sky --utc 2020-03-20T04:00:00Z --longitude 0 --latitude 0 --height 0 --bodies sun moon mars`

For local Gaia DR3 export query example: `python -m sagaastro.gaia --example-query`.
Create a manifest with the actual export query; use `sagaastro.plate --gaia-dr3`.
No actual Gaia data is bundled. `--allow-iers-prediction` is opt-in, not
proof of synchronized acquisition. See METEOR_DIAGNOSTIC.md for track
diagnostics, local shower activity, manual review and evaluation.

## Observation history and replay

Select Observation history in the desktop window, or use the CLI:
`python -m sagaastro.history scan OBSERVATION_PARENT`
`python -m sagaastro.history inspect SESSION`
`python -m sagaastro.history reanalyze SESSION ORIGINAL_VIDEO NEW_SESSION --min-delta 25`

Replay requires a matching original recorded video and a consistent completed
session. It never substitutes incomplete archived clips for the original video.
The derived session has separate analysis overrides and provenance.
`python -m sagaastro.benchmark --width 1920 --height 1080 --frames 12 --output benchmark.json`
measures synthetic detector processing only. See USER_MANUAL.md and BENCHMARK.md.

## Experimental package and performance comparison
Install from source locally: `python -m pip install '.[full]'` (Tk is an OS/Python dependency). This is an alpha wheel, not a signed native installer; not a public release. `python -m sagaastro.perf_compare` compares reference/optimized detectors with exact record checking; `python -m sagaastro.pipeline_benchmark --width 1920 --height 1080 --frames 60` measures synthetic recorded input with archive verification, excluding GUI and real camera timing.

Opt-in `--archive-policy deferred --ring-mb 32` avoids idle PNG encodes. Raw ring memory and pre-roll availability differ from eager mode. `python -m sagaastro.archive_compare` checks same-source evidence equivalence; `python -m sagaastro.paced_replay --width 1920 --height 1080 --fps 30 --seconds 10` exercises synthetic paced live queue accounting. Install optional `.[monitor]` for RSS samples. No hardware benchmark claim.

Experimental joint attitude/focal/center fitting: `python -m sagaastro.joint_fit input.json output.json` (known correspondences and initial rotation; fixed distortion). See CALIBRATION.md. No scientific calibration claim.

## Recorded video workflow
Use Analyze video in the desktop window, with zero-based start/end frame, optional preview, progress and cooperative stop. CLI: `python -m sagaastro.video_input recording.MOV`; `python -m sagaastro.observe --file recording.MOV --session session-001 --start-frame 0 --end-frame 1800 --archive-policy deferred --progress`; `python -m sagaastro.video_report session-001 events.csv`. See RECORDED_VIDEO.md for supported suffixes, actual decoder dependencies, timestamp limitations and reanalysis.

Multiple recorded inputs (explicit paths, independent output sessions): `python -m sagaastro.video_batch one.mp4 two.mov --output batch-001 --archive-policy deferred`. See RECORDED_VIDEO.md. No full-file decode completion claim when EOF/decode failure cannot be distinguished.

## Still photos
Install `python -m pip install '.[photo]'` or `.[full]`. Choose Analyze photo in the desktop app or run `python -m sagaastro.photo sky.jpg photo-result`. Outputs point/linear feature candidates, annotated PNG and provenance report. Optional prior-guided stellar diagnostic requires local catalog, model, site profile and explicit UTC. `python -m sagaastro.photo_batch a.jpg b.png --output photo-batch`. See PHOTO.md.

Astronomy FITS photo support: `python -m sagaastro.photo image.fits result --black 1000 --white 8000` with `.[full]`. Single primary 2-D uncompressed FITS, explicit physical-value stretch; WCS not interpreted.

Optional smartphone HEIC/HEIF pixel-only support: install `.[heif]`. Decoder orientation is unverified, so catalog fitting is disabled for HEIF. No camera RAW support yet.

Large photo opt-in: `python -m sagaastro.photo sky.jpg result --analysis-max-pixels 16000000`. FITS restricted TAN header coordinates and known-landmark photo pair difference (`python -m sagaastro.photo_registration reference.png moving.png landmarks.json result`) are diagnostic only. See PHOTO.md.

Native photo tiles: `python -m sagaastro.photo sky.jpg result --tile-size 1024`. Experimental rotated/scaled pair alignment: add `--auto-method similarity` to `photo_registration --auto`. Aligned grayscale stack: `python -m sagaastro.photo_stack a.png b.png --output stack`. See PHOTO.md for limitations.

Optional camera RAW: install `.[raw]` and analyze Bayer DNG/RAW as binned grayscale. Photo apparent radiant geometry: `python -m sagaastro.photo_radiants source.fits result radiants.json comparison.json`. Annotated recorded video: `python -m sagaastro.video_overlay recording.avi session output`. See PHOTO.md and RECORDED_VIDEO.md; diagnostic only.

Named sky photo predictions: add `--labels labels.json --bodies moon mars` to an explicit local catalog/model/profile/UTC photo analysis. `Local catalog` in desktop or `python -m sagaastro.catalog_manage stars.csv manifest.json --labels labels.json --query name` validates and searches local data. No confirmed celestial identity, official constellation dataset, or rights verification. See PHOTO.md.

Opt-in Integrated dashboard in desktop shows a latest-only candidate preview and host pipeline telemetry; red preview optional. CLI `--progress --dashboard [--night-preview]`. Retains one local lossy diagnostic JPEG (possibly a non-event); not evidence. See OBSERVATION.md.

Dashboard fixed-prior sky prediction: `--progress --dashboard --sky-config sky.json` or select Fixed sky config in desktop. Explicit local model, catalog, profile site and time policy required; see OBSERVATION.md. No fitted calibration or identified celestial objects.

Use `python -m sagaastro.live_sky_check sky.json --db profiles.sqlite3 --profile PROFILE_ID` for hypothetical recorded PTS-zero preflight; add `--camera --utc <explicit UTC>` for hypothetical live preflight. Dashboard Predicted objects lists names and source pixels (not observed identity).

Experimental post-session candidate morphology: `python -m sagaastro.candidate_classification SESSION OUTPUT.json` (see CLASSIFICATION.md). No physical identity or validated accuracy; source timing restrictions apply.

Classification review: use history Classify tracks or CLI; `sagaastro.classification_evaluation` measures agreement on explicitly complete caller-reviewed existing tracks, not detection recall. See CLASSIFICATION.md.

**P0 (user priority): specified-target search across multiple photographs.** `python -m sagaastro.target_search search.json output` for catalog stars, solar-system bodies and local TLE satellite geometric candidates. See TARGET_SEARCH.md. No confirmed identity.

Desktop primary workflow: Search targets in multiple photos (P0) -> Build configuration -> add photos and specify UTC/model/exposure -> select target IDs/body/TLE -> save new config -> search and inspect annotations. See TARGET_SEARCH.md. Requires local catalog and models; not blind plate solving.

Target search model `orientation:null` opts into orientation-free known-intrinsics attitude inference from catalog stars; no invented prior, unresolved photos abstain. See TARGET_SEARCH.md.

P0 photo discovery (development): enumerate visible catalog star/constellation candidates and sampled moving-body/TLE predictions using rough UTC window, site and direction hint. Select entries for overlays. See DISCOVERY.md.

Photo discovery desktop: choose multiple photos, approximate date/time interval and direction, site, local reference files. Filter and select candidate constellations/stars/solar bodies/local TLE satellites; clear or export chosen overlays. HYG/Western local importer available. See DISCOVERY.md.

P0 algorithm batch: `python -m sagaastro.discovery_batch discovery.json output [--verify]` (per-photo rough UTC/direction and optional exact exposure). See DISCOVERY.md for schema and limits.
