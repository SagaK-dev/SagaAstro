"""Opt-in fixed-prior sky predictions for diagnostic preview only.

The preview worker owns this object. No fitting, identification, remote data,
or changes to detector/archiver. UTC is a caller anchor or host arrival.
"""
from pathlib import Path
from hashlib import sha256
from datetime import datetime,timedelta
from time import monotonic
from .astronomy import _utc
from .video_pts import exact_time
from .verify import strict_json,_regular

HOST="HOST_ARRIVAL_UTC_NOT_EXPOSURE"
PTS="CALLER_UTC_AT_PTS_ZERO_NOT_EXPOSURE"

def bounded_json(path,limit):
    with _regular(Path(path)).open("rb") as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError("sky input exceeds limit")
    return strict_json(raw),sha256(raw).hexdigest()

def load_live_sky(path,snapshot,*,live,decoder):
    from .catalog import load_catalog
    from .distortion import DistortedCamera
    from .optics import Orientation
    from .sky_labels import load_labels
    from .ephemeris import BODIES
    from .plate import digest_json
    path=Path(path)
    obj,digest=bounded_json(path,65536)
    keys={"format_version","fixed_geometry_acknowledged","width_px","height_px","catalog","manifest","model","labels","gaia","bodies","allow_prediction","time_basis","anchor_utc"}
    if not isinstance(obj,dict) or set(obj)!=keys or type(obj["format_version"]) is not int or obj["format_version"]!=1 or obj["fixed_geometry_acknowledged"] is not True:
        raise ValueError("explicit fixed-geometry sky configuration required")
    if type(obj["gaia"]) is not bool or type(obj["allow_prediction"]) is not bool:raise ValueError("invalid sky options")
    w,h=obj["width_px"],obj["height_px"]
    if any(type(v) is not int or not 32<=v<=8192 for v in (w,h)) or w*h>8_294_400:raise ValueError("sky raster bounds")
    cfg=snapshot["config"];site=cfg["site"]
    if any(site[k] is None for k in ("latitude_deg","longitude_deg","elevation_m")):raise ValueError("explicit profile site required")
    for k,v in (("width_px",w),("height_px",h)):
        if cfg["camera"][k] is not None and cfg["camera"][k]!=v:raise ValueError("sky/profile raster mismatch")
    if live:
        if obj["time_basis"]!=HOST or obj["anchor_utc"] is not None:raise ValueError("camera sky requires explicit host-arrival time basis")
        anchor=None
    else:
        if decoder!="pyav" or obj["time_basis"]!=PTS or not isinstance(obj["anchor_utc"],str):raise ValueError("recorded sky requires PyAV and UTC at PTS zero")
        anchor=_utc(obj["anchor_utc"])
    bodies=obj["bodies"]
    if not isinstance(bodies,list) or any(not isinstance(b,str) or b not in BODIES for b in bodies) or len(set(bodies))!=len(bodies):raise ValueError("invalid solar system selection")
    base=path.resolve().parent
    def locate(value):
        if not isinstance(value,str) or not value or len(value)>1024:raise ValueError("invalid local sky path")
        p=Path(value)
        if p.is_absolute() or p.drive or ".." in p.parts:raise ValueError("sky paths must be relative to configuration")
        p=(base/p).resolve(strict=True)
        if not p.is_relative_to(base):raise ValueError("sky path escapes configuration folder")
        return _regular(p)
    model,mhash=bounded_json(locate(obj["model"]),65536)
    if not isinstance(model,dict) or set(model)!={"camera","orientation"}:raise ValueError("invalid camera model")
    camera=DistortedCamera(**model["camera"]);orientation=Orientation(**model["orientation"])
    if not 0<=camera.cx<w or not 0<=camera.cy<h:raise ValueError("principal point outside declared raster")
    csv,manifest=locate(obj["catalog"]),locate(obj["manifest"])
    if obj["gaia"]:
        from .gaia import load_gaia
        catalog=load_gaia(csv,manifest)
    else:catalog=load_catalog(csv,manifest)
    labels=load_labels(locate(obj["labels"]),catalog) if obj["labels"] is not None else None
    provenance=dict(configuration_sha256=digest,model_sha256=mhash,catalog=catalog.metadata,
        label_provenance=labels["provenance"] if labels else None,profile_id=snapshot.get("profile_id"),profile_revision=snapshot.get("revision"),
        config_sha256=digest_json(cfg),raster=[h,w],time_basis=obj["time_basis"],anchor_utc=anchor.isoformat() if anchor else None,
        bodies=bodies,allow_prediction=obj["allow_prediction"],fixed_geometry="CALLER_DECLARED_NOT_CALIBRATED",
        max_stars=1000,cache_max_seconds=2.,identity="NOT_ESTABLISHED")
    return LiveSky(camera,orientation,catalog,labels,site,w,h,bodies,anchor,obj["allow_prediction"],provenance)

class LiveSky:
    def __init__(self,camera,orientation,catalog,labels,site,w,h,bodies,anchor,allow_prediction,provenance):
        self.camera,self.orientation,self.catalog,self.labels=camera,orientation,catalog,labels
        self.site=tuple(site[k] for k in ("latitude_deg","longitude_deg","elevation_m"))
        self.w,self.h,self.bodies,self.anchor,self.allow_prediction=w,h,tuple(bodies),anchor,allow_prediction
        self.provenance=provenance
        self.cached=None;self.cached_utc=None;self.cached_meta=None
        self.geometry_invalid=False;self.clock_invalid=False;self.retry_after=0.;self.last_time_key=None
        self.calculations=0;self.suppressed=0
    def _suppress(self,status):
        self.suppressed+=1
        return None,dict(status=status,time_basis=self.provenance["time_basis"],identification="NOT_ESTABLISHED")
    def guard(self,row,shape):
        """Cheap check on EVERY processed frame, before latest-only replacement."""
        if row["generation"]!=0 or list(shape[:2])!=[self.h,self.w]:self.geometry_invalid=True
        if self.geometry_invalid:return "GEOMETRY_CHANGED_RESTART_REQUIRED",None
        if self.clock_invalid:return "TIME_REVERSED_RESTART_REQUIRED",None
        try:
            if self.anchor is None:t=key=_utc(row["arrival_utc"])
            else:
                stamp=exact_time(row["presentation_timestamp"])
                if stamp is None:return "MISSING_PRESENTATION_TIMESTAMP",None
                if abs(stamp)>31*86400:return "PTS_OUTSIDE_31_DAY_BOUND",None
                key=stamp
                t=self.anchor+timedelta(microseconds=round(stamp*1_000_000))
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError):
            return "INVALID_TIME",None
        if self.last_time_key is not None and (key<self.last_time_key or (self.anchor is not None and key==self.last_time_key)):
            self.clock_invalid=True;return "TIME_REVERSED_RESTART_REQUIRED",None
        self.last_time_key=key
        return None,t
    def for_frame(self,row,shape,*,checked=None):
        status,t=self.guard(row,shape) if checked is None else checked
        if status is not None:return self._suppress(status)
        if self.cached is None or not 0<=(t-self.cached_utc).total_seconds()<=2.:
            if monotonic()<self.retry_after:return self._suppress("PREDICTION_RETRY_DELAY")
            self.cached=None
            try:
                from .catalog import predict
                from .ephemeris import solar_system
                from .sky_labels import display_predictions
                p=predict(self.catalog,t,*self.site,max_stars=1000,allow_prediction=self.allow_prediction)
                solar=solar_system(t,*self.site,bodies=self.bodies,allow_prediction=self.allow_prediction) if self.bodies else None
                display=display_predictions(self.camera,self.orientation,{"point_sources":[]},p["stars"],solar["bodies"] if solar else [],self.labels,self.w,self.h)
                self.cached=display;self.cached_utc=t
                self.cached_meta=dict(catalog_truncated=p["truncated"],iers_source=p["iers_source"],iers_sha256=p["iers_sha256"],
                    earth_orientation_status=p["earth_orientation_status"],astropy_version=p["astropy_version"],
                    ephemeris=solar["ephemeris"] if solar else None)
                self.calculations+=1
            except Exception:
                self.cached=None;self.retry_after=monotonic()+2.
                return self._suppress("OFFLINE_PREDICTION_UNAVAILABLE")
        visible=[s for s in self.cached["solar_system"]+self.cached["stars"] if s["pixel_xy"] is not None]
        return self.cached,dict(status="PREDICTED_FIXED_PRIOR_NOT_CALIBRATED",time_basis=self.provenance["time_basis"],
            frame_utc=t.isoformat(),prediction_utc=self.cached_utc.isoformat(),cache_age_s=(t-self.cached_utc).total_seconds(),
            utc_resolution="MICROSECOND_ROUNDED",visible_count=len(visible),catalog_truncated=self.cached_meta["catalog_truncated"],
            visible_preview=[dict(id=s["id"],name=s["name"],kind=s["kind"],pixel_xy=s["pixel_xy"]) for s in visible[:120]],
            visible_preview_truncated=len(visible)>120,iers=self.cached_meta,identification="NOT_ESTABLISHED")

def paint_sky(out,display,point):
    """Preview pixel coordinates are mapped from source-raster centers."""
    import cv2
    h,w=out.shape[:2];occupied=[]
    for e in display["constellation_segments"][:2000]:
        if e["pixel_endpoints"] is not None:cv2.line(out,*(point(*p) for p in e["pixel_endpoints"]),(150,150,150),1)
    for s in [x for x in display["solar_system"]+display["stars"] if x["pixel_xy"] is not None][:120]:
        x,y=point(*s["pixel_xy"]);color=(255,160,0) if s["kind"]=="STAR" else (255,120,255)
        cv2.circle(out,(x,y),6,color,1)
        name=s["name"] if s["name"].isascii() else s["id"] if s["id"].isascii() else "ID"
        text="P:"+name[:30];(tw,th),_=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.35,1)
        l,t,r,b=x+7,y-th-3,x+7+tw,y
        if t<32 or r>=w or b>=h or any(l<rr and r>ll and t<bb and b>tt for ll,tt,rr,bb in occupied):continue
        cv2.putText(out,text,(l,b-2),cv2.FONT_HERSHEY_SIMPLEX,.35,color,1)
        occupied.append((l,t,r,b))
