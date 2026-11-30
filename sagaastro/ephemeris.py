"""Offline built-in solar-system prediction; no identification claim."""
from .astronomy import _offline,_site

BODIES=("sun","moon","mercury","venus","mars","jupiter","saturn","uranus","neptune")

def solar_system(utc,latitude_deg,longitude_deg,height_m,*,bodies=BODIES,
                 allow_prediction=False,max_prediction_days=90):
    from astropy import units as u
    from astropy.coordinates import get_body,get_sun,AltAz,GeocentricMeanEcliptic,solar_system_ephemeris
    from astropy.time import Time
    bodies=tuple(bodies)
    if not bodies or len(set(bodies))!=len(bodies) or any(b not in BODIES for b in bodies):
        raise ValueError("unsupported or duplicate solar system body")
    site=_site(latitude_deg,longitude_deg,height_m)
    with _offline(utc,allow_prediction=allow_prediction,max_prediction_days=max_prediction_days) as (t,meta):
        with solar_system_ephemeris.set("builtin"):
            frame=AltAz(obstime=t,location=site,pressure=0*u.hPa)
            rows=[]
            for name in bodies:
                c=get_body(name,t,location=site,ephemeris="builtin")
                h=c.transform_to(frame)
                rows.append(dict(name=name,azimuth_deg=float(h.az.degree),
                                 altitude_deg=float(h.alt.degree),distance_au=float(c.distance.to_value(u.au)),
                                 status="PREDICTED",above_geometric_horizon=bool(h.alt.degree>=0)))
            sun=get_sun(t).transform_to(GeocentricMeanEcliptic(equinox=Time("J2000",scale="tt"),obstime=t))
            return dict(bodies=rows,solar_longitude_deg=float(sun.lon.degree)%360,
                        solar_longitude_frame="GEOCENTRIC_MEAN_ECLIPTIC_J2000",
                        ephemeris="ASTROPY_ERFA_BUILTIN",refraction="NOT_MODELED",
                        **meta)
