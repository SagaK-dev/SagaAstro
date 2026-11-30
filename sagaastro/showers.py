"""Versioned local shower data; do not equate geocentric and apparent radiants."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from io import StringIO
from math import isfinite
import csv,json

COLUMNS=["id","name","start_solar_deg","end_solar_deg","reference_solar_deg",
         "ra_deg","dec_deg","ra_drift_deg_per_solar_deg","dec_drift_deg_per_solar_deg"]
FRAME="GEOCENTRIC_EQUATORIAL_J2000_BEFORE_EARTH_GRAVITY"
SOLAR_FRAME="GEOCENTRIC_MEAN_ECLIPTIC_J2000"

@dataclass(frozen=True)
class Shower:
    id:str
    name:str
    start_solar_deg:float
    end_solar_deg:float
    reference_solar_deg:float
    ra_deg:float
    dec_deg:float
    ra_drift_deg_per_solar_deg:float|None
    dec_drift_deg_per_solar_deg:float|None

def in_window(value,start,end):
    if not all(isfinite(v) and 0<=v<360 for v in (value,start,end)) or start==end:
        raise ValueError("invalid or ambiguous circular activity interval")
    return (value-start)%360<=(end-start)%360

def load_showers(csv_path,manifest_path):
    with Path(csv_path).open("rb") as f: data=f.read(2*1024*1024+1)
    with Path(manifest_path).open("rb") as f: meta_bytes=f.read(65537)
    if len(data)>2*1024*1024 or len(meta_bytes)>65536: raise ValueError("input too large")
    meta=json.loads(meta_bytes)
    keys={"name","version","source_url","license","frame","solar_frame","sha256"}
    if not isinstance(meta,dict) or set(meta)!=keys or any(not isinstance(v,str) or not v.strip() for v in meta.values()):
        raise ValueError("invalid shower manifest")
    if meta["frame"]!=FRAME or meta["solar_frame"]!=SOLAR_FRAME or meta["sha256"]!=sha256(data).hexdigest():
        raise ValueError("shower frame or hash mismatch")
    reader=csv.DictReader(StringIO(data.decode("utf-8-sig"),newline=""))
    if reader.fieldnames!=COLUMNS: raise ValueError("invalid shower CSV header")
    rows=[]; seen=set()
    for r in reader:
        if None in r or any(v is None for v in r.values()): raise ValueError("invalid shower row")
        if not r["id"].strip() or not r["name"].strip() or r["id"] in seen: raise ValueError("invalid shower ID")
        angles=[float(r[k]) for k in COLUMNS[2:7]]
        drift=[float(r[k]) if r[k].strip() else None for k in COLUMNS[7:]]
        start,end,ref,ra,dec=angles
        if not in_window(ref,start,end) or not isfinite(ra) or not 0<=ra<360 or not isfinite(dec) or not -90<=dec<=90:
            raise ValueError("invalid shower angles")
        if any(v is not None and (not isfinite(v) or abs(v)>10) for v in drift):
            raise ValueError("invalid drift")
        rows.append(Shower(r["id"],r["name"],*angles,*drift));seen.add(r["id"])
        if len(rows)>10000: raise ValueError("too many shower rows")
    if not rows: raise ValueError("empty shower catalog")
    return tuple(rows),dict(meta,manifest_sha256=sha256(meta_bytes).hexdigest(),license_status="DECLARED_NOT_VERIFIED")

def active_showers(showers,solar_longitude_deg):
    result=[]
    for s in showers:
        if not in_window(solar_longitude_deg,s.start_solar_deg,s.end_solar_deg): continue
        # Distance from start avoids wrong sign across the 0/360 boundary.
        delta=(solar_longitude_deg-s.start_solar_deg)%360-(s.reference_solar_deg-s.start_solar_deg)%360
        known=s.ra_drift_deg_per_solar_deg is not None and s.dec_drift_deg_per_solar_deg is not None
        ra=(s.ra_deg+delta*s.ra_drift_deg_per_solar_deg)%360 if known else None
        dec=s.dec_deg+delta*s.dec_drift_deg_per_solar_deg if known else None
        if dec is not None and not -90<=dec<=90: ra=dec=None
        result.append(dict(id=s.id,name=s.name,activity="IN_DECLARED_SOLAR_WINDOW",
                           geocentric_ra_deg=ra,geocentric_dec_deg=dec,
                           reference_ra_deg=s.ra_deg,reference_dec_deg=s.dec_deg,
                           drift_status="APPLIED_PER_SOLAR_DEG" if ra is not None else "UNKNOWN_OR_INVALID",
                           comparison_status="APPARENT_RADIANT_REQUIRED",
                           membership="NOT_ESTABLISHED"))
    return result


def main():
    import argparse
    from .events import write_json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog",required=True,type=Path)
    p.add_argument("--manifest",required=True,type=Path)
    p.add_argument("--solar-longitude",required=True,type=float,help="geocentric mean ecliptic J2000 degrees")
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    try:
        rows,meta=load_showers(a.catalog,a.manifest)
        if not isfinite(a.solar_longitude) or not 0<=a.solar_longitude<360:
            raise ValueError("solar longitude outside [0,360)")
        report=dict(format_version=1,catalog=meta,solar_longitude_deg=a.solar_longitude,
                    solar_frame=SOLAR_FRAME,active=active_showers(rows,a.solar_longitude),
                    solar_longitude_source="CALLER_SUPPLIED_UNVERIFIED",
                    apparent_radiants="NOT_ESTABLISHED",membership="NOT_ESTABLISHED")
        write_json(a.output,report)
    except (OSError,ValueError,TypeError,KeyError) as e: p.exit(1,f"Shower query failed: {e}\n")

if __name__=="__main__": main()
