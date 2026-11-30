# Still-photo workflow (experimental)

Install requirements-photo.txt or .[photo]. Use Analyze photo in the desktop
app, or:

    python -m sagaastro.photo sky.jpg result
    python -m sagaastro.photo sky16.tiff result16 --black 500 --white 8000
    python -m sagaastro.photo sky.jpg result --verify
    python -m sagaastro.photo_batch one.jpg two.png --output batch

Supported local single-image formats: JPEG, PNG, TIFF, BMP, WebP, RGB or
grayscale (16-bit unsigned grayscale PNG/TIFF with explicit linear conversion).
64 MiB encoded and 16 million pixels; larger photos must be prepared externally
with recorded geometry changes. Animated/multipage, alpha, palette, CMYK,
RAW and high-bit-depth RGB are not supported here. Format/mode
restrictions are deliberate. Decoder/security assumptions: trusted local files;
no sandbox; header checks do not guarantee safe decoding.

Encoded raster coordinates are not EXIF display coordinates. Orientation tag
is recorded, not automatically applied. Nonidentity TIFF orientation rejected.
EXIF selected time/exposure/lens fields are unverified; GPS and serial not
imported. No implicit local-time assumption, EXIF-derived UTC or color-profile
calibration. UTC must include offset. 16-bit conversion is a derived 8-bit
analysis image; source bytes remain unchanged, photometry not established.

Photo analysis uses point source and elongated positive residual components,
not temporal subtraction. Lines can be aircraft, satellite, star trails,
reflection, noise or meteor; no class, direction of motion, speed or shower
membership established. Bright stars and lines may be missed. Result contains
photo-report.json and overlay.png, with original SHA256 and overlay hash.
Verify checks byte consistency, not authenticity. Output folder must be new.

Optional prior-guided star identification (CLI, not GUI):
    python -m sagaastro.photo sky.jpg result --utc 2020-01-01T00:00:00Z --db profiles.sqlite3 --profile UUID --catalog stars.csv --manifest stars.json --model model.json

Site and model are explicit; geometry must match unrotated source raster.
See PLATE_DIAGNOSTIC.md. Gaia and IERS opt-in flags available. Separate
sky-overlay.png; predicted vs detected vs tentative association distinguished.
No actual scientific calibration, independent identification or accuracy.
Batch is sequential, isolated output folders, continues on failures; no
shared inferred exposure time, source deletion or overall disk cap.

## FITS astronomical images
Install .[full] (Astropy). Single uncompressed 2-D primary HDU only; BITPIX 8,16,32,-32,-64. Explicit physical black/white values required. Read stored values then apply BSCALE and BZERO according to https://docs.astropy.org/en/stable/io/fits/usage/image.html . Reject BLANK/nonfinite pixels, cubes, extensions and compressed input. No WCS interpretation or row flip; model must match NumPy row-zero array geometry. DATE-OBS/DATE-END/TIMESYS are unverified headers; no inferred UTC. No FITS photometric calibration.
    python -m sagaastro.photo exposure.fits result --black 1000 --white 8000

## Optional smartphone HEIC/HEIF
Install `python -m pip install '.[heif]'` in addition to the normal dependencies. Single primary image, 8-bit decoder output (HDR conversion enabled), 64 MiB and 16 million pixels. Decoder geometry/orientation may differ from encoded raster; astronomy matching is disabled for this format. No EXIF/GPS extraction, tone-map or HDR photometry claim; source bits are unknown. Reference https://pillow-heif.readthedocs.io/en/stable/reference/API.html . iPhone originals and multi-image/Live Photo pairs have not been validated.

## Large 8-bit photos (opt-in)
`--analysis-max-pixels 16000000` allows up to 48 million source pixels (64 MiB encoded, maximum side 20000), then downsamples with INTER_AREA. Only 8-bit grayscale/RGB common formats; FITS/HEIF resizing and large 16-bit inputs refused. Full source decode still occurs; this is not a total memory bound. All thresholds, widths, lengths and overlays remain analysis-raster units. Explicit source_xy/endpoint coordinates map pixel centers using (x+0.5)*source_width/analysis_width-0.5 (independent y scale). Small/faint features may disappear. Catalog fitting disabled when resized. Original not modified. GUI checkbox and batch CLI available.

## Restricted FITS WCS
Undistorted RA---TAN / DEC--TAN celestial headers (ICRS/FK5/FK4) are interpreted with Astropy, converted to ICRS for detected points and unordered line endpoints. FITS array zero-based coordinates are used with no vertical flip. Numerical round-trip is not an accuracy test. Unsupported or warning-producing headers return a status without coordinates; no SIP/table distortion or other projection support. WCS is supplied metadata, not an independently solved plate; coordinates remain HEADER_DERIVED_UNVERIFIED. No time/motion inference.

## Photo pairs (known landmarks)
`python -m sagaastro.photo_registration reference.png moving.png landmarks.json result` aligns the moving raster to the reference using a proper similarity transform (translation, rotation, uniform scale). JSON contains training and holdout arrays of {reference_xy:[x,y],moving_xy:[x,y]}; at least 4 and 3 nonoverlapping landmarks, respectively. Fit uses training only, rejects poor spatial coverage and withheld error. Difference removes a global additive offset and excludes nonoverlap and interpolation border. Positive/negative change PNGs, aligned grayscale, overlap mask and candidate report are stored separately. No automatic landmark matching, exposure normalization beyond offset, motion/time/classification or real-image accuracy claim.

Automatic pair matching: `python -m sagaastro.photo_registration reference.png moving.png result --auto`. Translation-only seed, up to 40 unsaturated point sources, <=256 px displacement, mutual unique within 2 px, >=9 matches; competing near-equal associations rejected. Similarity refinement and withheld residual gate reuse explicit pair fitter. Match identities themselves depend on both images; withheld residual is not independent validation. Rotation/scale large changes, sparse or repeated fields may fail. Verify pair files: `python -m sagaastro.photo_registration reference.png moving.png result --verify`. Auto-generated landmarks stored with hash. FITS WCS requires explicit reference pixel/value and scale, retains only coordinate transform cards.

## Native tiled photo analysis
`--tile-size 1024` (256–2048) allows up to 48 MP 8-bit RGB/gray source without resampling extraction. 128-pixel halo, core centroid ownership, local thresholds and per-tile unresolved/truncation records. Reject lines touching expanded tile boundaries (including true image edge); long lines may be missed, not stitched. Local thresholds are not equivalent to global extraction and completeness is not established. Full decode still needed; preview only is reduced to <=2 MP, separate overlay_geometry describes source mapping. Native source coordinates and dimensions retained. No tiled catalog fitting, FITS or HEIF support; mutually exclusive with resize.

`--auto --auto-method similarity` selects an experimental scalene triangle ratio search (rotation and uniform scale 0.5–2). Bounded seed points, 4096 accepted hypotheses, mutual unique association and >=9 matches; ambiguous or exhausted search fails closed. Refine with existing withheld residual gate. Translation remains default. No guarantee of matching large lens-distortion differences, arbitrary perspective, or sparse fields.

## Experimental aligned stack
`python -m sagaastro.photo_stack a.png b.png c.png --output stack --method similarity` accepts 2–16 distinct ordinary native 8-bit images, each <=4 MP. Every moving frame aligns directly to the first (no chained drift), with tentative point associations and withheld residual gate; failure aborts before output. Unweighted grayscale mean, exact per-pixel contribution count as uint16 PNG, overlap and input/registration provenance. No exposure normalization, sigma clipping, calibrated photometry, HDR, or motion inference; moving features can be diluted. Verify with the same ordered source list and `--verify`. Native tiled candidate retention is bounded globally after each tile.

Desktop Photo pair / stack: choose explicit reference, one comparison for pair or up to 15 for stack, output parent and translation/similarity. Worker runs off Tk event loop, displays positive difference or mean preview; closure blocked while active. All inputs local, source files unchanged. No calibrated motion or photometry.

## Labeled photo evaluation
`python -m sagaastro.photo_evaluation sky.png result labels.json metrics.json` compares verified source/report against explicit caller-reviewed full-raster labels. JSON keys: dataset_id, label_source, source_sha256, coordinate_frame (ZERO_BASED_SOURCE_PIXEL_CENTERS), reviewed_full_raster (true), points ([[x,y],...]), lines ([[[x1,y1],[x2,y2]],...]). Maximum-cardinality matching; point Euclidean distance and order-independent maximum endpoint error, default gates 3/5 px. Reports TP/FP/FN, precision/recall/F1 and input hashes, extraction status/truncation, no scientific identity or independently verified ground truth. Empty denominators null. Only fully reviewed rasters qualify; no actual user labels bundled.

Optional `--tile-size 1024 --stitch-lines` replaces the local line list with sparse 8-connected components of disjoint native core masks, with halo-filtered local thresholds. No gaps bridged; connected features crossing multiple cores can be recovered without duplicate pixels. 300,000 foreground-pixel cap, unresolved instead of partial stitched list; true raster-edge and >100,000-pixel components rejected. Local thresholds can split/join objects; no identity or completeness guarantee. Point extraction unchanged. GUI checkbox available.

Optional stack `--normalize` estimates median relative gain from unsaturated matched 11x11 apertures (training only; withheld median ratio error gate) and overlap median offset; rejects insufficient apertures, inconsistent ratios and out-of-bounds gain/offset. Not physical exposure or photometric calibration. `--clip-sigma 3` applies median/MAD rejection with 8 ADU floor only at pixels with >=5 valid inputs, max 24 million frame-pixel samples, stripe computation. Rejected contribution counts in rejected.png; coverage.png counts retained samples. Transient features may be removed; keep default uncorrected mean for candidate preservation. Stack GUI opt-in controls.

## Dataset-level acceptance
`python -m sagaastro.photo_dataset dataset.json metrics.json` aggregates micro counts across 1–100 explicit full-raster reviewed photographs. Manifest example: `{"format_version":1,"dataset_id":"night-1","entries":[{"source":"sky.png","report_dir":"result","labels":"labels.json"}]}`. Paths must resolve inside the manifest folder, label dataset ID must match, duplicate source SHA rejected. Any failed entry aborts the aggregate; no silently excluded photos. Report retains source/label/report hashes, per-photo counts, extraction flags and aggregate precision/recall/F1. No real labels included; visible-feature metrics do not establish meteor identity.

Batch native stitch: `python -m sagaastro.photo_batch a.png b.png --output batch --tile-size 1024 --stitch-lines`. Batch summary separately records byte consistency, feature extraction status and truncation. A consistent result may still be unresolved. Added upper-bound 8000x6000 (48 MP) synthetic PNG with 7000 connected pixels across four cores and native point coordinates; CI determines acceptance.

## Optional camera RAW
Install `python -m pip install '.[raw]'`. DNG/CR2/CR3/NEF/ARW/RAF/ORF/RW2 suffixes are accepted for LibRaw decoding, only 2x2 RGB Bayer mosaics. First main image only. 128 MiB encoded, <=48 MP visible and <=64 MP full RAW (checked after decoder open; not a sandbox). Per-channel black/white levels, normalized values averaged in 2x2 cells, explicit optional normalized stretch `--black 0 --white 0.25`; no demosaic, WB, gamma, or rotation. Output coordinates are binned decoder raster, not native sensor coordinates. Odd trailing rows/columns cropped and recorded. No catalog fitting, source-raster evaluation, tiled/resize or calibrated photometry. Synthetic DNG fixture in CI; other camera formats and actual camera files unverified. API: https://letmaik.github.io/rawpy/api/rawpy.RawPy.html .

## Unordered photo radiant comparison
`python -m sagaastro.photo_radiants sky.fits result radiants.json comparison.json` requires verified source/report bytes and explicit matching UTC. Radiant JSON contains format_version=1, photo_report_sha256, source_sha256, utc, frame, radiants (1–100 rows with id/name and frame-specific angles). Frame APPARENT_DIRECTION_IN_PHOTO_ICRS_AXES uses ra_deg/dec_deg with same-photo restricted celestial WCS; APPARENT_DIRECTION_COMMON_LOCAL_ENU uses azimuth_deg/altitude_deg with same-photo prior-guided fitted model and withheld gate. Caller must supply apparent directions in exactly the photo frame; geocentric shower catalog coordinates are explicitly rejected. Two unordered endpoints define a plane, and cross-track distance to that plane is reported; both antipodal directions can pass. No backtracking direction, speed, shower membership or independent calibration. Result hashes input photo, report and radiant list. Default tolerance 2 degrees, diagnostic not probability.

## Named sky overlay (opt-in)
Use existing catalog/manifest/model/profile/UTC with `--labels labels.json --bodies moon venus mars`. Local labels JSON: {"format_version":1,"catalog_sha256":"<catalog CSV SHA256>","source":"declared source","license":"declared license","names":{"catalog-id":"display name"},"segments":[{"name":"caller constellation name","a":"catalog-id","b":"another-id"}]}. Names and segments must reference catalog IDs; no built-in name list or official constellation boundaries. Uses same-photo fitted rotation only after withheld gate; otherwise explicitly prior model. Predicts geometric horizon/FOV; stellar associations are mutual-unique tentative candidates, all predicted stars compete, no planetary matching. `named-overlay.png` is independently hashed; ASCII raster labels capped at 120 with overlap rejection, exact Unicode retained in JSON. Segments are straight raster chords, not projected great circles. Solar system uses existing offline built-in ephemeris. No verified identity or calibration.

The photo GUI accepts local catalog, manifest, camera model and optional labels files, Gaia mode and space-separated solar system body names. It selects named-overlay.png for preview when present. Exact names remain in JSON; detected crosses and prediction circles are separate. If a requested visible solar system prediction overlaps a stellar candidate within the association gate, the stellar association is suppressed; no planet identity is inferred. This only covers requested bodies and the supplied/truncated catalog.

Local catalog inspection: `python -m sagaastro.catalog_manage stars.csv manifest.json --labels labels.json --query name` (optional `--gaia-dr3`). GUI Local catalog opens a read-only browser with ID/name search, catalog and named/unnamed counts, segment counts, and up to 100 results sorted by declared magnitude. No download, edit, implicit selection, or license approval.

Named constellation labels use one ASCII text anchor per caller-defined group on its longest visible straight raster chord, subject to the same 120-label budget and collision rejection; Unicode names remain in JSON. No unique star association is explicitly NOT a nondetection. Catalog GUI smoke uses synthetic local data only.
