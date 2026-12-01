# Architecture (proposed)

M0 uses Python standard library, Tkinter and SQLite. Python is selected because
no previous code exists and future astronomy/image-processing libraries can be
integrated without a language boundary. It is not a performance guarantee.

M0: GUI -> typed config validation -> transactional profile store -> immutable
configuration revisions. No network or camera operations. Numeric values
entered through the editor are user-supplied, not verified measurements.

Future modules (not implemented):
- Capture adapters -> bounded frame queues; UTC acquisition vs arrival time,
  monotonic time, frame IDs, drops and timing uncertainty.
- Processing -> background model -> candidate extraction -> temporal linking
  -> feature extraction -> classification. Detection is separate from classification.
- Calibration -> optical model, astrometric solution, residuals, validity and uncertainty.
- Astronomy -> pinned catalog/ephemeris data, coordinate transforms, predictions
  separated from detected/matched objects.
- Persistence -> raw clips and immutable metadata, checksums, analysis revisions.
- UI -> async capture/control, overlays and explicit readiness state.
- Reanalysis reads recorded data and creates a separate immutable analysis record.

Camera/lens/site changes currently conservatively invalidate calibration if it
exists; fine-grained geometric/photometric invalidation remains future work.

## Experimental M2 slice
LocalCapture opens a user-selected camera index or regular video file and releases
the backend on context exit. Frame arrival UTC and monotonic clock are distinct
from unverified media position; exposure UTC is always unknown. A synchronous CLI
feeds decoded 8-bit frames to a median background / MAD threshold / connected
component extractor. It writes diagnostic JSONL or previews candidates locally.
No track identity, sky geometry, calibrated probability, or event completeness
is claimed. Queues, profile linkage, buffering, reconnect, and performance control
remain future work.
