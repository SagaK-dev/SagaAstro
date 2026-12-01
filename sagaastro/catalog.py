"""Strict local CSV import. Declared provenance is not verified licensing."""
from dataclasses import dataclass
from pathlib import Path
from hashlib import sha256
from math import isfinite
from io import StringIO
import csv,json

@dataclass(frozen=True)
class Star:
    id:str
    ra_deg:float
    dec_deg:float
    magnitude:float|None

@dataclass(frozen=True)
class Catalog:
    stars:tuple
    metadata:dict

def load_catalog(csv_path,manifest_path):
    def read(path,limit):
        with Path(path).open("rb") as f: data=f.read(limit+1)
        if len(data)>limit: raise ValueError("catalog input exceeds size limit")
        return data
    data=read(csv_path,16*1024*1024)
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result: raise ValueError("duplicate manifest key")
            result[k]=v
        return result
    manifest_data=read(manifest_path,64*1024)
    manifest=json.loads(manifest_data,object_pairs_hook=unique)
    required={"name","version","source_url","license","frame","epoch","sha256"}
    if not isinstance(manifest,dict) or set(manifest)!=required or any(not isinstance(v,str) or not v.strip() for v in manifest.values()):
        raise ValueError("invalid catalog manifest")
    if manifest["frame"]!="ICRS" or manifest["epoch"]!="J2000.0":
        raise ValueError("only explicitly declared ICRS/J2000 direction catalogs supported")
    if sha256(data).hexdigest()!=manifest["sha256"]:
        raise ValueError("catalog SHA-256 mismatch")
    reader=csv.DictReader(StringIO(data.decode("utf-8-sig"),newline=""))
    if reader.fieldnames!=["id","ra_deg","dec_deg","magnitude"]:
        raise ValueError("unexpected CSV columns")
    stars=[]; seen=set()
    for row in reader:
        if None in row or any(v is None for v in row.values()): raise ValueError("malformed catalog row")
        key=row["id"]
        if not key.strip() or len(key)>128 or key in seen: raise ValueError("invalid or duplicate catalog ID")
        ra,dec=float(row["ra_deg"]),float(row["dec_deg"])
        mag=float(row["magnitude"]) if row["magnitude"].strip() else None
        if not isfinite(ra) or not 0<=ra<360 or not isfinite(dec) or not -90<=dec<=90 or (mag is not None and not isfinite(mag)):
            raise ValueError("invalid catalog coordinate or magnitude")
        stars.append(Star(key,ra,dec,mag)); seen.add(key)
        if len(stars)>100000: raise ValueError("catalog row limit exceeded")
    if not stars: raise ValueError("empty catalog")
    return Catalog(tuple(stars),dict(manifest,manifest_sha256=sha256(manifest_data).hexdigest(),license_status="DECLARED_NOT_VERIFIED",
                                     proper_motion="NOT_MODELED"))

def search(catalog,query):
    key=query.casefold().strip()
    if not key: return []
    return [s for s in catalog.stars if key in s.id.casefold()][:100]

def predict(catalog,utc,latitude_deg,longitude_deg,height_m,*,max_stars=1000,allow_prediction=False,max_prediction_days=90):
    """Vectorized offline geometric predictions; no observed matches."""
    from astropy import units as u
    from astropy.coordinates import SkyCoord,AltAz
    from .astronomy import _offline,_site
    if type(max_stars) is not int or not 1<=max_stars<=10000: raise ValueError("invalid prediction limit")
    ordered=sorted(catalog.stars,key=lambda s:(s.magnitude is None,s.magnitude if s.magnitude is not None else 0,s.id))[:max_stars]
    site=_site(latitude_deg,longitude_deg,height_m)
    with _offline(utc,allow_prediction=allow_prediction,max_prediction_days=max_prediction_days) as (t,meta):
        if catalog.metadata.get("format")=="GAIA_DR3_LOCAL_CSV_V1":
            from .gaia import propagate
            coords=[propagate(s,float(t.tcb.jyear)) for s in ordered]
        else:
            coords=[(s.ra_deg,s.dec_deg) for s in ordered]
        c=SkyCoord(ra=[p[0] for p in coords]*u.deg,dec=[p[1] for p in coords]*u.deg,frame="icrs")
        h=c.transform_to(AltAz(obstime=t,location=site,pressure=0*u.hPa))
        return dict(stars=[dict(id=s.id,azimuth_deg=float(a),altitude_deg=float(b),magnitude=s.magnitude,
                                status="PREDICTED") for s,a,b in zip(ordered,h.az.degree,h.alt.degree)],
                    catalog=dict(catalog.metadata),truncated=len(ordered)<len(catalog.stars),**meta)
