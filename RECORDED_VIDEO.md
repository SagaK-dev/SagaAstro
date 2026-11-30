# Recorded video analysis (experimental)

Desktop: choose a saved profile, set start frame (zero-based) and exclusive
end frame (blank = until decoder returns no image), optionally enable Video
preview, then Analyze video. Headless is the desktop default for recorded
input. Choose a new session directory. The camera launcher remains preview-on.
No upload or network access. Original video stays unchanged.

CLI:
    python -m sagaastro.video_input recording.MOV
    python -m sagaastro.observe --file recording.MOV --session run-001 --start-frame 0 --end-frame 1800 --archive-policy deferred --progress
    python -m sagaastro.verify run-001
    python -m sagaastro.video_report run-001 events.csv
    python -m sagaastro.video_report run-001 events.json --format json
    python -m sagaastro.history reanalyze run-001 recording.MOV run-002 --min-delta 25

Frame range [start,end) counts successful decoded frames in backend order.
No random seeking: preceding frames are decoded and skipped. Background
history starts at requested start, not earlier; warmup affects candidates near
the beginning. Source frame index is separate from session-local analysis
index. Recorded producer uses backpressure, not live queue drop policy.
--max-frames is an additional count limit. Reanalysis preserves saved requested
range and count limit by default, not necessarily the same prefix if the
original was stopped by a user. Reanalysis overrides are explicit.

Video suffix allowlist: mp4, mov, avi, mkv, webm, m4v, mts, m2ts, mpg, mpeg,
wmv, mxf, 3gp. This is not a universal codec guarantee. OpenCV/backend must
actually decode. The optional inspector reads the first frame only. Width,
height, FPS, frame count and nominal duration are backend-reported unverified.
Media position is not an exposure timestamp or verified presentation timestamp;
VFR, rotation metadata, high bit depth and HDR behavior are backend dependent.
Decoded uint8 pixels only; no sensor RAW, original audio preservation, or
original compressed event clip generation. Do not infer UTC from video names.

--progress creates a best-effort local progress.json, updated about every
0.5 s and at phase boundaries. Counts estimated from backend frame count are
marked unverified. Stop observation creates stop.request for cooperative stop
at a frame boundary or while waiting for the queue. Initial source hashing,
a blocked codec/driver, or writer finalization cannot be immediately stopped.
A progress record is not a success receipt; inspect summary and verify.
EOF cannot be distinguished from decode failure by this backend. A finite
requested range can report REQUESTED_COUNT_PROCESSED or REQUESTED_COUNT_NOT_REACHED.
For whole-file processing, EOF_OR_DECODE_FAILURE_UNRESOLVED is explicit.
An empty/short session may be structurally consistent, but is not a complete
video analysis. Endpoint hashes do not prove immutability during the run.

CSV/JSON candidate event index is written outside the original session
without overwriting. It includes source frame index, backend media ms,
saved evidence interval, and track IDs at the trigger. History viewer can
export CSV. JSON also records analysis/source hashes and range. Missing
values are unknown, not zero. Suppressed triggers are reported in JSON;
CSV contains only archived event rows. Events are candidates, not confirmed
meteors. No real sky/meteor accuracy claim.

CI includes generated MJPG AVI fixtures on three operating systems and
an Ubuntu FFmpeg-generated codec matrix; consult actual job logs for verified
combinations. No test with the user's actual recordings yet.

## Batch processing
    python -m sagaastro.video_batch one.mp4 two.mov three.avi --output batch-001 --archive-policy deferred

At most 100 explicit files, sequentially processed into numbered independent
sessions. Shared optional frame range and profile snapshot; each session
has its own PNG byte cap (not an overall batch disk budget). Missing or
unreadable files are recorded and later inputs continue. Existing output
directories are refused. batch-plan.json and incremental batch-results.jsonl
remain even if interrupted; batch-summary.json is written after normal return.
No automatic source discovery or deletion. A batch successful structural
processing count is not proof of full decode. A short requested range or
failed item yields CLI exit code 2. Single recorded observe likewise exits 2
for a short requested range or failed endpoint hash while preserving summary.

## Annotated diagnostic export
`python -m sagaastro.video_overlay recording.avi session output --start-frame 8 --end-frame 13` redecodes the exact source (SHA-256 before/after) sequentially, draws stored detection and track candidates, and exports a new MJPEG AVI with explicit frame-index mapping JSONL. Range must be inside processed frames; max 3600 output frames, source end <=100000, <=8.29 MP even dimensions and 1 GiB output. FPS is nominal backend or explicit --fps; CFR only, no audio or source PTS reproduction. Re-decode verifies output count/shape; source decoded pixel identity not established. Report exists only on success; partial output directory may remain on error. Source/session not changed. Scientific validity not established.

`--event event-ID` selects the saved source-frame range of a specific event from `video_report` (mutually exclusive with start/end). This redecodes and annotates the contiguous source range, not an original sensor evidence copy; event termination/trigger provenance retained. `python -m sagaastro.video_overlay source.avi session output --verify` checks source/log binding, output hashes, event range and exact frame mapping against analysis rows. This is byte consistency, not authenticity, and verify does not repeat output decoding.

## Exact presentation timestamp input (opt-in)
Install `.[pts]`; `python -m sagaastro.observe --file recording.mp4 --session result --decoder pyav`. Single video stream, sequential decode; software BGR24, restricted 8-bit formats, no rotation application, no HDR calibration. Each frame stores integer PTS and rational time base; media_position_ms is a nonnegative convenience conversion (negative PTS remains in rational record). Missing timestamps are null. Exact consecutive intervals are summarized as uniform/variable/missing or nonmonotonic; this does not establish exposure cadence or absolute UTC. OpenCV default unchanged. Batch and history preserve decoder choice. Dedicated synthetic VFR H264 fixture checks decoded PTS against ffprobe. No VFR export yet.

## Variable-timing annotated export (restricted)
`python -m sagaastro.video_vfr source.mp4 session output --start-frame 3 --end-frame 10` uses the PyAV source decoder and stored exact PTS; all selected timestamps must be present, strictly increasing and exactly representable after rebasing to zero on a 1 ms grid. No rounding or fallback. FFV1 Matroska, 2–3600 frames, 1 GiB cap, no audio, last frame duration unverified. Decodes output to verify all PTS and dimensions; --verify repeats output decoding and source/log/map hashes. Source PTS may be finer than 1 ms (e.g. some 29.97 fps files); such ranges are rejected. Existing CFR export now uses the recorded decoder and checks source PTS when available. Event CSV/JSON include trigger rational PTS.

Desktop: Recorded decoder combobox selects OpenCV/PyAV; camera remains OpenCV. Export annotated video opens a local range/event export window with CFR AVI or VFR MKV, optional CFR FPS, and post-export consistency check. Worker runs off Tk thread. PTS evidence metadata is cross-checked against exact analysis rows; old CFR event reports without the optional PTS field remain readable.
