# Experimental observation sessions

Install requirements-video.txt. Run:

    python -m sagaastro.observe --file sample.mp4 --session session-001
    python -m sagaastro.observe --camera 0 --session session-002 --preview
    python -m sagaastro.observe --file sample.mp4 --session session-003 --db profiles.sqlite3 --profile UUID

New directory only. Contains session.json (including precise site coordinates if
entered), analysis.jsonl, events/*/manifest.json and decoded unannotated PNGs,
summary.json. Missing summary or manifest denotes incomplete output. No source
file is deleted. Git SHA, sensor exposure UTC, device loss and science validity
are not established. Do not commit or share session data inadvertently.

Capture producer uses bounded frame count and per-frame byte limit. Recorded
input backpressures; live input drops newest and counts queue losses. Driver
calls may block; timeout is not guaranteed termination. Analysis, PNG encoding,
archive writes and preview share consumer thread. No separate writer yet.
A frame gap/shape change resets background and active tracks. Mutual unique
centroid matches only; ambiguity closes affected identities. Single-frame
components remain candidates. Trigger is any positive component; groups can
contain multiple tracks. Ring and session limits count encoded PNG bytes, not
whole-process RAM or all disk bytes. Pre/post counts are processed frames, not
seconds. Output is decoded imagery, not sensor RAW or original bitstream.

Profile application: background_threshold (floor 1), targets.meteors,
storage.raw_video. Other fields snapshotted but not applied. CLI selects camera
and output path explicitly. No automatic reconnect, network or camera settings.

Read-only check: `python -m sagaastro.verify session-001`. Verifies internal
PNG hashes/lengths, frame log termination and counts, manifest paths and archive
counts. This is not signature authentication, complete scientific provenance,
or a security sandbox. New sessions record source endpoint SHA-256; matching
endpoints do not prove no temporary modification. The profile storage.max_mb
caps PNG payload only. Trigger evidence gets priority over pre-roll when budget
is low. Total disk, log growth, and separate writer remain open requirements.

The settings GUI now launches an explicit local observation subprocess with the
selected exact profile revision. Preview is a separate OpenCV window, stopped
with Q/Esc; settings remain editable and affect future sessions only. Full GUI
smoke, integrated rendering, automatic reconnect and writer isolation remain
unverified/not implemented. Generated MJPG AVI replay exercises actual codec
I/O when available; this is still synthetic, not real meteor footage.

M2.6: PNG encoding and event writes are owned by a bounded archive worker; archive backpressure blocks analysis rather than silently dropping evidence. Capture can still drop live frames; logging and preview remain on the consumer. Opt-in --reconnect-attempts N (0 by default) reopens after OSError, with finite total retry budget, new generation and global indices. This is not a guarantee against a blocked driver or a different physical device at the same index. Time-quality diagnostics compare wall/monotonic intervals; exposure UTC and sync error remain unknown.

Optional --png-compression 0..9 selects lossless PNG compression; default remains backend default. Stored policy is replayed where available. Summary includes cumulative worker read/queue wait/encode/record/submit-wait and consumer detector/tracking/log wall times. These overlap across threads and are not camera latency. Compression trades disk consumption against encoding speed; byte caps still apply and can truncate events.

Opt-in `--archive-policy deferred --ring-mb 32` keeps decoded pixels in a bounded ring and encodes only pre/trigger/post evidence. Default eager unchanged. Raw ring budget measures image bytes, not PNG bytes; byte pressure may shorten pre-roll, and ring_byte_evictions records this. PNG disk budget remains unchanged. `written_frames` is historical name for accepted archive inputs, not number of PNG files; `encoded_frames` counts actual encoding calls including unsuccessful disk-budget selection and repeated pre-roll. No sensor RAW claim.

CLI `--resource-monitor` and desktop checkbox write bounded local resources.json on successful completion. Sampling does not transmit data; samples include elapsed/process CPU, optional RSS and free disk. Summary retains final sample and sampled extrema even when detailed sample limit is reached. GPU remains unknown. Resources report is outside the existing PNG integrity verifier scope.

Opt-in deferred `--encode-workers 2..4` compresses trigger and pre-roll in bounded batches. Single ordered manifest writer reserves trigger bytes first; no change to pixel encoding. Up to workers-1 extra speculative calls at disk boundary. Post-roll remains serial. `--capture-queue 1..32` and `--archive-queue 1..16` are frame-count caps; increasing them increases possible memory and host latency. Queue metrics include exact high-water, put/get counts and fixed residence-time histogram (archive includes finish sentinel). Not sensor timing. Defaults unchanged.

Capture copies backend pixels once, marks owned storage read-only, and internal observation shares it with archive; public archive submit still copies by default. Preview draws on a separate copy. Deferred pool is reused for the session and closed by the archive worker. Already queued active post-roll frames can be encoded in bounded ordered batches (no intentional wait to fill). At most workers frames temporarily held outside FIFO; speculative encodes can occur near disk limits. Copy bytes and max in-flight batch recorded. No total memory bound or zero-copy hardware claim.

Recorded source range/provenance, progress and export: see RECORDED_VIDEO.md. Source frame numbers are sequential decoded indices, not sensor sequence numbers. No automatic seek, exposure time or whole-file EOF assertion. The progress sidecar and user stop marker are outside the integrity check.

## Latest-only dashboard preview
Opt-in `--progress --dashboard` creates a single atomically replaced latest-preview.json (JPEG and matching telemetry; <=1 MiB packet, <=960x540, at most four updates/s plus final flush). Dedicated worker holds at most one pending and one in-flight capture-owned read-only frame; overwritten preview requests are not capture or archive drops. No default change, no change to detector or archive images. Preview is lossy, diagnostic, not evidence; may include a non-event image and remains locally in the session. Optional `--night-preview` dims red channel only in preview. Host counters are asynchronous snapshots, not sensor losses or exposure latency. Summary includes preview counters and worker completion; preview errors are reported separately and do not invalidate analysis. No real camera performance verified.

Desktop Integrated dashboard checkbox opts in to latest JPEG retention; dim red optional, original OpenCV preview remains available when dashboard disabled. Dashboard window displays matching frame/candidate/track counts, host average processing FPS, capture/archive queue depth, host drops, event PNG bytes and disk free, timing status and host age. Stale warning after 2 s without a new frame. Cooperative stop via existing stop.request; closing only the dashboard does not stop capture. Root remains guarded during active child; final summary overrides phase after exit. Pillow required for display. GUI smoke uses an actual recorded child process under Xvfb; not a native or physical camera test.

Optional psutil samples child process RSS when available (unknown otherwise). Preview worker counters are final only when the worker stops. Dashboard reopening follows the active session's launch policy, not a changed checkbox. Stop requests are cooperative after session creation; a blocking camera driver or initial source hash may delay stop. Red mode changes preview pixels only, not the full Tk theme.

## Opt-in fixed-prior live sky predictions
`--progress --dashboard --sky-config sky.json` loads local catalog/model/optional labels and explicit site from the selected profile. Config contains format_version=1, fixed_geometry_acknowledged=true, width_px,height_px, catalog,manifest,model,labels (relative paths or null for labels), gaia, bodies (list of supported names), allow_prediction, time_basis, anchor_utc. Camera uses HOST_ARRIVAL_UTC_NOT_EXPOSURE with null anchor; recorded requires PyAV and CALLER_UTC_AT_PTS_ZERO_NOT_EXPOSURE with timezone-aware anchor. PTS converted once to microsecond-rounded UTC; no exposure UTC inferred. Fixed prior model only, no association or fitted calibration. Compute offline on preview worker, reuse for <=2 s of frame time; missing timestamp, reversed time, changed geometry/generation, or unavailable local EOP suppress predictions. Geometry or backward time requires restart. No network, no modification of detection or archive. Snapshot contains source hashes and declared provenance; latest preview has source-raster coordinates of up to 120 visible predictions, time basis and calculation UTC; not an all-frame astronomy log.

The desktop Fixed sky config field selects this local JSON (clear to disable), requiring the integrated dashboard and astronomy dependencies. Example configuration for recorded input: `{"format_version":1,"fixed_geometry_acknowledged":true,"width_px":1280,"height_px":720,"catalog":"stars.csv","manifest":"manifest.json","model":"model.json","labels":"labels.json","gaia":false,"bodies":["moon","mars"],"allow_prediction":false,"time_basis":"CALLER_UTC_AT_PTS_ZERO_NOT_EXPOSURE","anchor_utc":"2020-01-01T00:00:00Z"}`. The values are placeholders, not calibrated settings. All processed frames undergo cheap geometry/time checks before preview replacement. Repeated recorded PTS and backward time latch suppression for the rest of the session; unprocessed/dropped frames cannot be checked. Preview metadata refers to the displayed frame, not newer unseen frames. No full-frame celestial identity assertion.

Preflight without opening a camera or creating an observation: `python -m sagaastro.live_sky_check sky.json --db profiles.sqlite3 --profile PROFILE_ID --camera --utc 2020-01-01T00:00:00Z` for hypothetical live UTC, or omit --camera/--utc for recorded PTS zero. For a specific recorded timestamp add `--pts 5 --time-base-num 1 --time-base-den 10`. Exit 0 = offline prediction available, 2 = suppressed, 1 = invalid configuration. Does not measure actual camera geometry or clock. Dashboard Predicted objects opens a separate Unicode-capable read-only table of up to 120 predicted names/IDs and source pixel coordinates tied to the latest preview. Suppressed predictions clear the table. No observed identity implied.
