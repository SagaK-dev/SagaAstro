"""Offline public TLE/SGP4 geometric directions; never observed satellite identity."""
from hashlib import sha256
from math import isfinite
from importlib.metadata import version
from .astronomy import _offline,_site

def load_tle(line1,line2):
    from sgp4.api import Satrec,WGS72
    from sgp4.io import twoline2rv
    from sgp4.earth_gravity import wgs72
    for i,line in enumerate((line1,line2),1):
        if not isinstance(line,str) or len(line)!=69 or not line.isascii() or not line.startswith(str(i)+" ") or not line[-1].isdigit():
            raise ValueError("expected complete ASCII 69-column TLE")
        checksum=sum(int(c) if c.isdigit() else 1 if c=="-" else 0 for c in line[:68])%10
        if checksum!=int(line[-1]):raise ValueError("TLE checksum mismatch")
    if line1[2:7]!=line2[2:7] or not line1[2:7].strip().isdigit():raise ValueError("TLE numeric NORAD ID mismatch")
    # Strict Python parser checks column structure before native propagation.
    twoline2rv(line1,line2,wgs72)
    sat=Satrec.twoline2rv(line1,line2,WGS72)
    if not all(isfinite(v) for v in (sat.jdsatepoch,sat.jdsatepochF,sat.no_kozai,sat.ecco)) or not 0<=sat.ecco<1 or sat.no_kozai<=0:
        raise ValueError("invalid orbit")
    return sat,sha256((line1+"\n"+line2+"\n").encode("ascii")).hexdigest()

def satellite_direction(sat,utc,latitude_deg,longitude_deg,height_m,*,allow_prediction=False,max_age_days=7):
    from astropy import units as u
    from astropy.coordinates import TEME,ITRS,AltAz,CartesianRepresentation
    from astropy.time import Time
    from sgp4.api import SGP4_ERRORS
    if type(max_age_days) is not int or not 1<=max_age_days<=7:raise ValueError("TLE age limit must be 1–7 days")
    site=_site(latitude_deg,longitude_deg,height_m)
    with _offline(utc,allow_prediction=allow_prediction) as (t,meta):
        epoch=Time(sat.jdsatepoch,sat.jdsatepochF,format="jd",scale="utc")
        age=float((t-epoch).to_value(u.day))
        common=dict(norad_id=str(sat.satnum),tle_epoch_utc=epoch.utc.isot,tle_age_days=age,max_age_days=max_age_days,
            model="SGP4_WGS72_TEME_TO_TOPOCENTRIC_ITRS",sgp4_version=version("sgp4"),
            light_time="NOT_MODELED",illumination="NOT_MODELED",orbit_uncertainty="NOT_ESTABLISHED",**meta)
        if abs(age)>max_age_days:return dict(status="TLE_AGE_LIMIT",**common)
        error,r,v=sat.sgp4(t.utc.jd1,t.utc.jd2)
        if error:return dict(status="SGP4_ERROR",error_code=error,error=SGP4_ERRORS.get(error,"unknown"),**common)
        if not all(isfinite(x) for x in (*r,*v)):raise ValueError("nonfinite SGP4 output")
        geo=TEME(CartesianRepresentation(r*u.km),obstime=t).transform_to(ITRS(obstime=t))
        relative=geo.cartesian.without_differentials()-site.get_itrs(t).cartesian
        local=ITRS(relative,obstime=t,location=site).transform_to(AltAz(obstime=t,location=site,pressure=0*u.hPa))
        return dict(status="PREDICTED",azimuth_deg=float(local.az.degree),altitude_deg=float(local.alt.degree),
            range_km=float(local.distance.to_value(u.km)),teme_position_km=list(r),**common)
