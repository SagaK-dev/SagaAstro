"""Bounded vectorized long-window sampling; not continuous pass coverage.

The coarse grid is independent of image hits. Chords only propose additional
sample times; every reported pixel is a fresh SGP4 + geometric projection.
"""
from contextlib import contextmanager
from datetime import timedelta
from math import ceil,hypot,isfinite
from .astronomy import _utc,_site,_local_table,_prediction_table,_lock
from .optics import horizontal_to_enu,enu_to_horizontal

SCOPE="BOUNDED_LONG_WINDOW_REFINED_SAMPLES_NOT_CONTINUOUS"
MAX_WINDOW_S=4*3600
COARSE_TOTAL=4096
REFINE_TOTAL=1024
MAX_STEP_S=2.
REFINE_STEP_S=.25

def grid(start,end,count):
    duration=(end-start).total_seconds()
    if type(count) is not int or not 1<=count<=16 or not 120<duration<=MAX_WINDOW_S:
        raise ValueError("long-window grid bounds")
    n=min(COARSE_TOTAL//count,ceil(duration/MAX_STEP_S)+1)
    return [start+(end-start)*i/(n-1) for i in range(n)]

@contextmanager
def offline_grid(times,allow_prediction):
    import numpy as np
    from astropy.time import Time
    from astropy.utils import iers
    if not 1<=len(times)<=COARSE_TOTAL+REFINE_TOTAL or type(allow_prediction) is not bool:
        raise ValueError("invalid vector time grid")
    ts=[_utc(x) for x in times]
    with _lock,iers.conf.set_temp("auto_download",False),iers.conf.set_temp("iers_degraded_accuracy","error"):
        t=Time(ts,scale="utc")
        def codes(table):
            _,ut=t.get_delta_ut1_utc(iers_table=table,return_status=True)
            _,_,pm=table.pm_xy(t,return_status=True)
            return np.asarray(ut),np.asarray(pm)
        table,digest=_local_table();ut,pm=codes(table);source="BUNDLED_IERS_B"
        if not (np.all(ut==iers.FROM_IERS_B) and np.all(pm==iers.FROM_IERS_B)):
            if not allow_prediction:raise ValueError("UTC outside bundled final IERS-B coverage")
            table,digest=_prediction_table();ut,pm=codes(table);source="BUNDLED_IERS_A"
            allowed=(iers.FROM_IERS_B,iers.FROM_IERS_A,iers.FROM_IERS_A_PREDICTION)
            if not np.isin(ut,allowed).all() or not np.isin(pm,allowed).all():
                raise ValueError("UTC outside bundled IERS-A coverage")
            pred=(ut==iers.FROM_IERS_A_PREDICTION)|(pm==iers.FROM_IERS_A_PREDICTION)
            if pred.any() and np.max(t.utc.mjd[pred]-float(table.meta["predictive_mjd"]))>90:
                raise ValueError("IERS prediction lead exceeds policy")
        with iers.earth_orientation_table.set(table):
            yield Time(ts,scale="utc"),dict(iers_sha256=digest,iers_source=source,
                ut1_status_codes=sorted(set(map(int,ut))),polar_motion_status_codes=sorted(set(map(int,pm))))

def evaluate_grid(times,sat,train_catalog,train_ids,fixed,rotation,camera,coords,width,height,
                  azimuth_deg,tolerance_deg,allow_prediction):
    """Vectorized SGP4 and topocentric transforms, with per-time sky attitude."""
    import numpy as np
    from astropy import units as u
    from astropy.time import Time
    from astropy.coordinates import SkyCoord,AltAz,TEME,ITRS,CartesianRepresentation
    site=_site(*coords)
    with offline_grid(times,allow_prediction) as (t,meta):
        n=len(times);stars={s.id:s for s in train_catalog.stars};ordered=[stars[k] for k in train_ids]
        if train_catalog.metadata.get("format")=="GAIA_DR3_LOCAL_CSV_V1":
            from .gaia import propagate
            xy=np.asarray([[propagate(s,float(y)) for s in ordered] for y in t.tcb.jyear])
            ra,dec=xy[:,:,0],xy[:,:,1]
        else:
            ra=np.asarray([s.ra_deg for s in ordered])[None,:]
            dec=np.asarray([s.dec_deg for s in ordered])[None,:]
        h=SkyCoord(ra=ra*u.deg,dec=dec*u.deg,frame="icrs").transform_to(
            AltAz(obstime=t[:,None],location=site,pressure=0*u.hPa))
        az,alt=h.az.radian,h.alt.radian
        world=np.stack((np.cos(alt)*np.sin(az),np.cos(alt)*np.cos(az),np.sin(alt)),axis=-1)
        u_,_,vt=np.linalg.svd(np.transpose(world,(0,2,1))@fixed)
        d=np.broadcast_to(np.eye(3),(n,3,3)).copy()
        d[:,2,2]=np.where(np.linalg.det(u_@vt)>0,1.,-1.)
        matrices=u_@d@vt@rotation
        center=matrices[:,:,2]
        ca=np.degrees(np.arctan2(center[:,0],center[:,1]))%360
        ch=np.degrees(np.arctan2(center[:,2],np.hypot(center[:,0],center[:,1])))
        compatible=np.ones(n,dtype=bool) if azimuth_deg is None else (
            (np.hypot(center[:,0],center[:,1])>=1e-12)&(np.abs((ca-azimuth_deg+180)%360-180)<=tolerance_deg))
        epoch=Time(sat.jdsatepoch,sat.jdsatepochF,format="jd",scale="utc")
        age=(t-epoch).to_value(u.day)
        errors,r,_=sat.sgp4_array(t.utc.jd1,t.utc.jd2)
        valid=(np.abs(age)<=7)&(errors==0)&np.isfinite(r).all(axis=1)
        a=np.full(n,np.nan);b=np.full(n,np.nan)
        if valid.any():
            tv=t[valid]
            geo=TEME(CartesianRepresentation(r[valid].T*u.km),obstime=tv).transform_to(ITRS(obstime=tv))
            rel=geo.cartesian.without_differentials()-site.get_itrs(tv).cartesian
            loc=ITRS(rel,obstime=tv,location=site).transform_to(AltAz(obstime=tv,location=site,pressure=0*u.hPa))
            a[valid]=loc.az.degree;b[valid]=loc.alt.degree
        rows=[];directions=[]
        for i,time in enumerate(times):
            direction=dict(utc=time.isoformat(),azimuth_deg=float(ca[i]) if np.hypot(center[i,0],center[i,1])>=1e-12 else None,
                altitude_deg=float(ch[i]),compatible=bool(compatible[i]))
            directions.append(direction)
            p=None;status="OUTSIDE_SAMPLED_VIEW"
            if not compatible[i]:status="DIRECTION_HINT_MISMATCH"
            elif abs(age[i])>7:status="TLE_AGE_LIMIT"
            elif not valid[i]:status="SGP4_ERROR"
            elif b[i]>=0:
                q=camera.ray_to_pixel(matrices[i].T@np.asarray(horizontal_to_enu(float(a[i]),float(b[i]))))
                if q is not None and 0<=q[0]<width and 0<=q[1]<height:
                    p=list(map(float,q));status="PREDICTED"
            rows.append(dict(utc=time.isoformat(),pixel_xy=p,status=status,tle_age_days=float(age[i]),iers_sha256=meta["iers_sha256"]))
        return rows,directions,meta

def refinement_times(times,rows,points,limit):
    """Proposal-only chord proximity. Never bridge missing/out-of-view samples."""
    proposals=set();intervals=0
    if not points:return [],dict(proposed=0,intervals=0,limit=limit,truncated=False)
    for t0,t1,r0,r1 in zip(times,times[1:],rows,rows[1:]):
        a,b=r0["pixel_xy"],r1["pixel_xy"]
        if a is None or b is None:continue
        dx,dy=b[0]-a[0],b[1]-a[1];length2=dx*dx+dy*dy
        if not length2:continue
        if any(hypot(x-(a[0]+max(0.,min(1.,((x-a[0])*dx+(y-a[1])*dy)/length2))*dx),
                     y-(a[1]+max(0.,min(1.,((x-a[0])*dx+(y-a[1])*dy)/length2))*dy))<=12 for x,y in points):
            intervals+=1;steps=ceil((t1-t0).total_seconds()/REFINE_STEP_S)
            for j in range(1,steps):proposals.add(t0+(t1-t0)*j/steps)
    selected=sorted(proposals)
    # Do not silently choose early intervals and exclude later rivals.
    truncated=len(selected)>limit
    return ([] if truncated else selected),dict(proposed=len(selected),intervals=intervals,limit=limit,truncated=truncated)

def search(sat,times,count,points,*args):
    rows,directions,meta=evaluate_grid(times,sat,*args)
    extra,audit=refinement_times(times,rows,points,REFINE_TOTAL//count)
    if extra:
        refined,extra_directions,extra_meta=evaluate_grid(extra,sat,*args)
        if extra_meta["iers_sha256"]!=meta["iers_sha256"]:
            raise ValueError("EOP table changed between grid stages")
        rows=sorted(rows+refined,key=lambda r:r["utc"])
        directions=sorted(directions+extra_directions,key=lambda r:r["utc"])
    return rows,directions,dict(method=SCOPE,coarse_count=len(times),refined_count=len(extra),
        coarse_max_gap_s=max((b-a).total_seconds() for a,b in zip(times,times[1:])),refinement=audit,
        eop=meta,continuous_coverage="NOT_ESTABLISHED",illumination="NOT_MODELED")
