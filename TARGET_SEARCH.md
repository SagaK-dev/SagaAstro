# P0: multiple-photo specified-target search
Install python -m pip install ".[astro,photo,satellite]". Run python -m sagaastro.target_search search.json output-directory. Add --verify to re-run and compare the report and PNG hashes (same software/data environment required). No network or download. Output is a separate new folder.

Configuration (all paths relative to the config file's directory, no traversal):
{
 "format_version":1,
 "site":{"latitude_deg":35,"longitude_deg":138,"height_m":0},
 "catalog":"stars.csv","manifest":"manifest.json","labels":null,
 "gaia":false,"allow_prediction":false,"gate_px":5,
 "targets":[{"kind":"STAR","id":"catalog-id-or-unique-display-name"},{"kind":"BODY","id":"mars"},{"kind":"SATELLITE","name":"name","line1":"complete 69-character TLE line 1","line2":"complete 69-character TLE line 2","source":"declared origin"}],
 "photos":[{"file":"a.png","model":"model-a.json","utc_mid":"2020-01-01T00:00:00Z","exposure_s":0.1,"black":null,"white":null},{"file":"b.png","model":"model-b.json","utc_mid":"2020-01-01T00:00:10Z","exposure_s":0.1,"black":null,"white":null}]
}
All values are examples, not actual observation settings. 2–16 unique photos in strictly increasing UTC, 1–16 selected targets, catalog <=10000 stars. Per-image optical model is same format as PHOTO.md; it must describe the decoded raster. UTC means exposure midpoint, not automatically trusted EXIF. Explicit exposure length required for satellite candidate matching (<=30s). 16-bit stretch uses black/white; ordinary 8-bit images use null. FITS native array and ordinary unrotated encoded raster only; HEIF/RAW astrometry excluded pending verification. No blind plate solve. Alignment requires the existing withheld residual gate using reference stars other than requested stars; predictions still shown if alignment fails, no candidate. Local catalog completeness, timestamps, physical camera model and independence unverified.

Satellite uses local strict checksum numeric NORAD TLE, SGP4 WGS72, TEME->geocentric ITRS->observer-subtracted topocentric ITRS->AltAz, bundled EOP policy. Reject absolute epoch offset >7 days (provisional bound, not guaranteed accuracy). No illumination, light time, orbit uncertainty, visibility or brightness claim. Reference: https://docs.astropy.org/en/stable/coordinates/satellites.html and https://pypi.org/project/sgp4/. No TLE rights verification.
Point match: unique unsaturated candidate in pixel gate, no nearby predicted reference star or competing selected target. Long satellite exposure: five sampled positions, all must be in raster above horizon, near straight, predicted span >=15px, unordered detected line endpoints within pixel gate; no edge-touching or competing selected target. Partial trails and curved paths unresolved. Sampling does not guarantee path between samples; no object confirmation. No non-detection claim. Report aggregates repeated geometric candidates only, not track identity. No real-sky validation yet.
