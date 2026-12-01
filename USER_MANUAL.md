# Experimental desktop workflow

Python 3.11 or newer, Tk, optional OpenCV/NumPy/Astropy/SciPy dependencies.
Install requirements-video.txt and requirements-astro.txt as needed.
Run python -m sagaastro, select/create profile, set known values and save.
Blank fields are unknown. Use Observe camera or Analyze video to launch
a separate preview window. Q/Esc stops preview; wait for the summary.
The settings window can open Observation history and scan a chosen local
parent directory without recursion. Select a row and Verify selected to
check the archive and view event IDs. A summary alone is not proof of
integrity. The history window does not modify files.

For reanalysis, use sagaastro.history reanalyze with the original recorded
file. Select a new output directory outside the old session. Source SHA-256
must agree with both recorded endpoint hashes. A threshold override is stored
as a derived configuration, not a replacement of a stored profile revision.
The output does not prove the source stayed immutable between hash checks.
Live-camera sessions cannot be replayed from partial PNG clips.

See OBSERVATION.md, PLATE_DIAGNOSTIC.md and METEOR_DIAGNOSTIC.md. No real
calibration or automatic meteor/shower identity is established.
Do not share observation files inadvertently: site coordinates may be present.

Before launching observation, the desktop archive controls select eager/deferred and ring MiB (1–512). Defaults are unchanged. Deferred stores uncompressed decoded images in RAM; the limit may shorten pre-roll. Optional Resource samples writes resources.json after a successful session; install `.[monitor]` for process RSS. CPU core equivalents are not a GPU measure; no sensor latency or leak certification.

Desktop queue settings: capture 1–32, archive 1–16, PNG workers 1–4 (eager requires 1). Defaults 4/2/1. Larger buffers may increase latency and RSS; do not assume zero frame loss. Session summaries record the selected policy. Verifier checks evidence frame membership and queue accounting where present, not scientific authentication.

For saved video, set start frame (default 0), end exclusive (blank = all available), optional Video preview, and Analyze video. The desktop shows processed count and approximate backend total where known. Stop observation finalizes cooperatively; it cannot interrupt blocked decoding or initial hashing. History can export recorded event CSV with source-frame and unverified media positions. See RECORDED_VIDEO.md.
