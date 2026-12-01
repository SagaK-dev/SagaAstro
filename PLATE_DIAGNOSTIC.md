# Local plate diagnostic (experimental)

Install both requirements-astro.txt and requirements-video.txt. No external
catalog is bundled. Use a licensed local CSV with header:
id,ra_deg,dec_deg,magnitude
and a JSON manifest with name, version, source_url, license, frame ("ICRS"),
epoch ("J2000.0"), and sha256 (of exact CSV bytes). Catalog proper motion,
distance, aberration beyond the Astropy transform, extinction and obstruction
are not modeled separately. Declared license is not a verified right.

Supply a model JSON containing camera and orientation objects:
  {"camera":{"focal_px":180,"cx":100,"cy":100,"projection":"pinhole","max_theta_deg":60},
   "orientation":{"azimuth_deg":120,"altitude_deg":40,"roll_deg":10}}
These are arbitrary synthetic examples, not measured parameters.

Use explicit observer location/elevation in a saved profile and caller-supplied UTC:
  python -m sagaastro.plate --image sky.png --catalog stars.csv --manifest manifest.json --model model.json --db profiles.sqlite3 --profile UUID --utc 2020-01-01T00:00:00Z --output diagnostic.json --overlay diagnostic.png

Files must be new. If report publication fails after overlay publication, the
overlay may remain; absence of the report means incomplete diagnostic.
This is a single-image prior-guided prototype. It projects predictions,
extracts positive point-source candidates and makes only mutual unique pixel
gate associations; saturated candidates are excluded. It splits by stable
catalog ID before fitting, runs deterministic bounded RANSAC on training
matches, and refits inliers; withheld matches are not used in the fit but
are still derived from the same prior and unverified catalog/image.
Residual gate pass is not confirmed identity or a VALID calibration.
The overlay marks prior predictions, source centroids and tentative IDs, not
a calibrated overlay. No source image is altered. An optional triangle_seed
library function searches a small caller-selected direction subset using
invariant angular sides; ambiguity and search-budget exhaustion fail closed.
It is not integrated into the prior-guided CLI or a full all-sky index.

Reports record image/model/catalog/manifest hashes, exact profile ID/revision
and config digest, caller UTC, IERS provenance, residuals and candidate status.
Context comparison is a diagnostic compatibility check, not authentication.
Camera generation is unknown for standalone images. No real sky data, absolute
exposure uncertainty, independent astrometric reference, robust full-field
joint optical fit, or scientifically validated calibration is available.
