# M3 prototype: geometry only

IdealCamera uses camera axes x right, y down, z forward; pixel coordinate
origin and optical center are supplied by the caller. Pinhole radius is
f tan(theta); equidistant fisheye radius is f theta (radians). Domain limits
are explicit. Pixels outside a specified angular domain return None; sensor
rectangle, crop, lens distortion and real image validity are not modeled.
Orientation maps rays into east/north/up; azimuth north=0, east=90; altitude
0 at horizon; positive roll rotates right toward down. Azimuth is undefined
at zenith/nadir. No solution is marked VALID. A real calibration requires
measured lens parameters, orientation, timestamps, residuals, uncertainties,
independent stars and invalidation on configuration change. Do not attach
ideal-model output to detected candidates as measured sky positions.

## Manual correspondence diagnostic

alignment.py fits a proper rotation by SVD (Wahba/orthogonal Procrustes)
with fixed ideal intrinsics. Minimum three fit points and two separately
supplied withheld points; duplicate pixels, overlap and nearly parallel rays
are rejected. No robust outlier rejection or intrinsic parameter estimation.
Training/holdout angular RMS and max residuals are reported. The residual
gate is provisional (0.1/0.25 degree), not a validated accuracy requirement.
Passing does not create a VALID calibration, because the correspondence
identities, source time, real optics and independence are unverified.

CLI: python -m sagaastro.align correspondences.json alignment.json
Input: JSON object with camera (focal_px,cx,cy,projection,max_theta_deg),
training and holdout arrays of objects (x,y,azimuth_deg,altitude_deg).
Each direction is geometric ENU AltAz at one common observation time.
Output contains input SHA-256, fit rotation, per-point residuals and explicit
NOT_ESTABLISHED state; never overwrites an existing output.

## Restricted distortion and intrinsic fit
Brown radial k1/k2 + tangential p1/p2 for pinhole, radial k1/k2 on equidistant normalized angle for fisheye. Conservative derivative bound restricts the circular domain to ensure a unique inverse; stronger real distortions may be refused. Fixed known attitude least squares estimates focal length, optical center and coefficients using training only. This is not joint attitude/intrinsics fitting or validated real-lens calibration. SciPy is optional via requirements-astro.txt.

Point-source extraction, prior-guided associations, bounded angular triangle hypotheses, and a local image diagnostic are described in PLATE_DIAGNOSTIC.md. Neither a synthetic residual gate pass nor a matched context creates VALID calibration.

Local joint fit `python -m sagaastro.joint_fit input.json output.json` accepts camera (DistortedCamera), rotation (proper 3x3 camera-to-ENU), training and holdout arrays of Correspondence. Fits six parameters: three local rotation increments, log focal length, normalized principal-point offsets; fixed distortion and projection. Bounded near-initial least squares, degeneracy/condition/bound checks, final domain check, withheld pixel residual gates. Not a full joint distortion or blind solve; no independent accuracy or VALID status.
