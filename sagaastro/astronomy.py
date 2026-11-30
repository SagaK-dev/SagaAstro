"""Offline reference calculations, explicitly not calibrated observations."""
from contextlib import contextmanager
from datetime import datetime,timezone
from functools import lru_cache
from hashlib import file_digest
from importlib.metadata import version
from math import isfinite
from pathlib import Path
from threading import RLock

_lock=RLock()

def _number(value,low,high,name):
    if type(value) not in (int,float) or not isfinite(value) or not low<=value<=high:
        raise ValueError(f"{name}: outside valid range")
    return float(value)

def _utc(value):
    if isinstance(value,str):
        value=datetime.fromisoformat(value.replace("Z","+00:00"))
    if not isinstance(value,datetime) or value.utcoffset() is None:
        raise ValueError("explicit timezone-aware datetime required")
    return value.astimezone(timezone.utc)

@lru_cache(maxsize=1)
def _local_table():
    from astropy.utils import iers
    path=Path(iers.IERS_B_FILE)
    with path.open("rb") as handle:
        digest=file_digest(handle,"sha256").hexdigest()
    table=iers.IERS_B.open(str(path))
    return table,digest

@lru_cache(maxsize=1)
def _prediction_table():
    from astropy.utils import iers
    path=Path(iers.IERS_A_FILE)
    with path.open("rb") as handle:
        digest=file_digest(handle,"sha256").hexdigest()
    return iers.IERS_A.open(str(path)),digest

@contextmanager
def _offline(utc,*,allow_prediction=False,max_prediction_days=90):
    from astropy.time import Time
    from astropy.utils import iers
    if type(allow_prediction) is not bool or type(max_prediction_days) is not int or not 1<=max_prediction_days<=365:
        raise ValueError("invalid IERS prediction policy")
    # Limit Astropy's process-global settings to this locked call. No remote
    # catalog/ephemeris calls. Explicit final IERS-B rather than predictions.
    with _lock, iers.conf.set_temp("auto_download",False), iers.conf.set_temp("iers_degraded_accuracy","error"):
        table,digest=_local_table()
        t=Time(_utc(utc),scale="utc")
        def statuses(table):
            _,ut=t.get_delta_ut1_utc(iers_table=table,return_status=True)
            _,_,pm=table.pm_xy(t,return_status=True)
            return int(ut),int(pm)
        codes=statuses(table)
        source="BUNDLED_IERS_B"
        lead=None
        if codes!=(iers.FROM_IERS_B,iers.FROM_IERS_B):
            if not allow_prediction:
                raise ValueError("UTC outside bundled final IERS-B coverage")
            table,digest=_prediction_table()
            codes=statuses(table)
            if any(c not in (iers.FROM_IERS_B,iers.FROM_IERS_A,iers.FROM_IERS_A_PREDICTION) for c in codes):
                raise ValueError("UTC outside bundled IERS-A coverage")
            source="BUNDLED_IERS_A"
            if iers.FROM_IERS_A_PREDICTION in codes:
                lead=max(0.,float(t.utc.mjd)-float(table.meta["predictive_mjd"]))
                if lead>max_prediction_days:
                    raise ValueError("IERS prediction lead exceeds policy")
        quality=("PREDICTED_EOP" if iers.FROM_IERS_A_PREDICTION in codes else
                 "RAPID_EOP" if iers.FROM_IERS_A in codes else "FINAL_TABLE_USED")
        with iers.earth_orientation_table.set(table):
            # Recreate time: status probing may populate a cached UT1 offset.
            t=Time(_utc(utc),scale="utc")
            yield t,dict(iers_source=source,iers_sha256=digest,
                         ut1_status_code=codes[0],polar_motion_status_code=codes[1],
                         prediction_lead_days=lead,max_prediction_days=max_prediction_days,
                         iers_data_version=version("astropy-iers-data"),
                         astropy_version=version("astropy"),erfa_version=version("pyerfa"),
                         earth_orientation_status=quality,
                         accuracy_status="NOT_ESTABLISHED",time_input="CALLER_SUPPLIED_UTC")

def time_quantities(utc,longitude_deg,*,allow_prediction=False,max_prediction_days=90):
    from astropy import units as u
    longitude=_number(longitude_deg,-180,180,"longitude")
    with _offline(utc,allow_prediction=allow_prediction,max_prediction_days=max_prediction_days) as (t,meta):
        return dict(utc=t.utc.isot,jd_utc=float(t.utc.jd),jd_tt=float(t.tt.jd),
                    jd_ut1=float(t.ut1.jd),ut1_minus_utc_s=float(t.delta_ut1_utc),
                    local_mean_sidereal_deg=float(t.sidereal_time("mean",longitude=longitude*u.deg,model="IAU2006").degree),
                    local_apparent_sidereal_deg=float(t.sidereal_time("apparent",longitude=longitude*u.deg,model="IAU2006A").degree),
                    **meta)

def _site(latitude,longitude,height):
    from astropy.coordinates import EarthLocation
    from astropy import units as u
    return EarthLocation.from_geodetic(_number(longitude,-180,180,"longitude")*u.deg,
                                      _number(latitude,-90,90,"latitude")*u.deg,
                                      _number(height,-12000,100000,"height")*u.m)

def icrs_to_horizontal(ra_deg,dec_deg,utc,latitude_deg,longitude_deg,height_m,*,allow_prediction=False,max_prediction_days=90):
    from astropy import units as u
    from astropy.coordinates import SkyCoord,AltAz
    ra=_number(ra_deg,0,360,"RA")%360
    dec=_number(dec_deg,-90,90,"declination")
    site=_site(latitude_deg,longitude_deg,height_m)
    with _offline(utc,allow_prediction=allow_prediction,max_prediction_days=max_prediction_days) as (t,meta):
        frame=AltAz(obstime=t,location=site,pressure=0*u.hPa)
        c=SkyCoord(ra=ra*u.deg,dec=dec*u.deg,frame="icrs").transform_to(frame)
        return dict(azimuth_deg=float(c.az.degree),altitude_deg=float(c.alt.degree),
                    frame="ALTAZ_GEOMETRIC_NO_REFRACTION",classification="PREDICTED",
                    input_frame="ICRS_DIRECTION_NO_DISTANCE_OR_PROPER_MOTION",**meta)

def horizontal_to_icrs(az_deg,alt_deg,utc,latitude_deg,longitude_deg,height_m,*,allow_prediction=False,max_prediction_days=90):
    from astropy import units as u
    from astropy.coordinates import SkyCoord,AltAz
    az=_number(az_deg,0,360,"azimuth")%360
    alt=_number(alt_deg,-90,90,"altitude")
    site=_site(latitude_deg,longitude_deg,height_m)
    with _offline(utc,allow_prediction=allow_prediction,max_prediction_days=max_prediction_days) as (t,meta):
        frame=AltAz(obstime=t,location=site,pressure=0*u.hPa)
        c=SkyCoord(az=az*u.deg,alt=alt*u.deg,frame=frame).icrs
        return dict(ra_deg=float(c.ra.degree),dec_deg=float(c.dec.degree),
                    frame="ICRS",input_frame="ALTAZ_GEOMETRIC_NO_REFRACTION",
                    classification="TRANSFORM_ONLY_NOT_OBSERVED",**meta)

def angular_distance_deg(ra1,dec1,ra2,dec2):
    from astropy.coordinates import SkyCoord
    from astropy import units as u
    a=SkyCoord(_number(ra1,0,360,"RA1")*u.deg,_number(dec1,-90,90,"Dec1")*u.deg,frame="icrs")
    b=SkyCoord(_number(ra2,0,360,"RA2")*u.deg,_number(dec2,-90,90,"Dec2")*u.deg,frame="icrs")
    return float(a.separation(b).degree)
