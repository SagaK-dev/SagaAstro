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
