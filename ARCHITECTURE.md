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
