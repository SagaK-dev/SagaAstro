# M5 single-station diagnostic, not confirmed meteor identification

Prerequisites: requirements-video.txt and requirements-astro.txt.
Use a completed observation session from the current software (analysis rows
include image_shape and generation). Run sagaastro.verify first.

Track diagnostic:
    python -m sagaastro.track_analysis session-001 1 track-model.json track-001.json

Model envelope: camera (DistortedCamera fields), orientation (Orientation
fields), profile_id, profile_revision, config_sha256 (canonical digest_json
of session profile config), generation, image_shape, camera_motion
("FIXED_ASSUMED"), apparent_radiants (array, may be empty).
Each apparent radiant is {id,azimuth_deg,altitude_deg,frame} with frame
"COMMON_LOCAL_ENU_DIAGNOSTIC". Caller must ensure same local reference
and relevant observation time; this is not verified. Do not insert
geocentric catalog RA/Dec directly. No automatic apparent correction.
Moving/tracking profiles, mismatched context, missing shape, incomplete
sessions, ambiguous closure and gaps fail closed. Older sessions without
image_shape cannot be used for this diagnostic.

The track is a series of component centroids, not streak endpoints.
Three or more directions are required. Fit a plane through the origin using
SVD and calculate cross-track residuals, projected angular span and motion
order. Gates are provisional, not scientific performance guarantees.
The model and timing are unverified: no angular speed, range, physical
height, 3D velocity or orbit. Backend media interval is not exposure time.

Local shower activity:
    python -m sagaastro.showers --catalog showers.csv --manifest showers.json --solar-longitude 2 --output active.json

CSV header:
id,name,start_solar_deg,end_solar_deg,reference_solar_deg,ra_deg,dec_deg,ra_drift_deg_per_solar_deg,dec_drift_deg_per_solar_deg
Manifest: name,version,source_url,license,frame,solar_frame,sha256.
Frame must be GEOCENTRIC_EQUATORIAL_J2000_BEFORE_EARTH_GRAVITY and
solar_frame GEOCENTRIC_MEAN_ECLIPTIC_J2000. Drift is per degree of solar
longitude; per-day source values must not be copied into these fields.
Unknown drift stays unknown. Intervals across 0/360 are supported.
No actual MDC data included. Activity is not membership, and geocentric
radiants require apparent-radiant modeling (including zenith attraction).

Manual review, separate immutable file:
    python -m sagaastro.review track-001.json review-001.json --label UNKNOWN --reviewer local-reviewer
User annotations are unverified and never change original detection.

Event-level metrics:
    python -m sagaastro.evaluation labels.json metrics.json

Input JSON keys: dataset_id, timebase, label_source, truth, predictions,
reviewed_intervals. Last three are lists of [start,end] in seconds on the
same explicit timebase. Use fully reviewed intervals including negative
examples. Each eligible truth/prediction pair must exceed interval IoU gate;
maximum cardinality one-to-one assignment avoids double-counting. Reports
precision, recall, F1 and false positives per reviewed hour. Empty
denominators produce null. Labels are not authenticated; synthetic tests
are not a real performance estimate.

All outputs must be new files. No automatic classification model, real
meteor data, independent scientific validation or confirmed shower membership.

Additional diagnostic features: unordered PCA-axis endpoints (when linearity >=0.8), centroid path straightness, median pixel step/length/linearity, brightness-difference range and missing indices. No temporal order of individual streak endpoints, calibrated photometry, probabilities or automatic physical classification inferred.
