"""Convert an explicitly exported Gaia DR3 CSV to a local direction catalog.

No query execution or download. Source IDs remain strings.
"""
from dataclasses import dataclass
from pathlib import Path
from hashlib import sha256
from io import StringIO
from math import isfinite,cos,sin,radians,degrees,atan2,hypot
import csv,json
from .events import write_json
from .catalog import Catalog

COLUMNS=["source_id","ra","dec","ref_epoch","pmra","pmdec","phot_g_mean_mag"]
CREDIT="ESA/Gaia/DPAC"
SOURCE="https://gea.esac.esa.int/archive/"
ADQL="""SELECT TOP 100000 source_id, ra, dec, ref_epoch, pmra, pmdec, phot_g_mean_mag
FROM gaiadr3.gaia_source
WHERE phot_g_mean_mag < 8 AND pmra IS NOT NULL AND pmdec IS NOT NULL
ORDER BY phot_g_mean_mag ASC, source_id ASC"""

@dataclass(frozen=True)
class MovingStar:
    id:str
    ra_deg:float
    dec_deg:float
    magnitude:float|None
    epoch_jyear:float
    pmra_mas_yr:float
    pmdec_mas_yr:float

def _read(path):
    with Path(path).open("rb") as f: data=f.read(32*1024*1024+1)
    if len(data)>32*1024*1024: raise ValueError("Gaia input too large")
    return data

def parse_gaia(data):
    rows=csv.DictReader(StringIO(data.decode("utf-8-sig"),newline=""))
    if rows.fieldnames!=COLUMNS: raise ValueError("unexpected Gaia CSV columns/order")
    result=[]; seen=set()
    for r in rows:
        if None in r or any(v is None for v in r.values()): raise ValueError("malformed Gaia row")
        key=r["source_id"]
        if not key.isascii() or not key.isdecimal() or len(key)>19 or key in seen:
            raise ValueError("invalid or duplicate Gaia source_id")
        ra,dec,epoch,pmra,pmdec=map(float,(r["ra"],r["dec"],r["ref_epoch"],r["pmra"],r["pmdec"]))
        mag=float(r["phot_g_mean_mag"]) if r["phot_g_mean_mag"].strip() else None
        if not all(isfinite(v) for v in (ra,dec,epoch,pmra,pmdec)) or not 0<=ra<360 or not -90<=dec<=90 or epoch!=2016.0 or max(abs(pmra),abs(pmdec))>1e5 or (mag is not None and not isfinite(mag)):
            raise ValueError("invalid Gaia DR3 row")
        result.append(MovingStar(key,ra,dec,mag,epoch,pmra,pmdec));seen.add(key)
        if len(result)>100000: raise ValueError("too many Gaia rows")
    if not result: raise ValueError("empty Gaia export")
    return tuple(result)

def load_gaia(path,manifest_path):
    data=_read(path)
    with Path(manifest_path).open("rb") as f: raw=f.read(65537)
    if len(raw)>65536: raise ValueError("manifest too large")
    meta=json.loads(raw)
    if not isinstance(meta,dict) or set(meta)!={"format","sha256","source","credit","rights_status","export_query"}:
        raise ValueError("invalid Gaia manifest")
    if meta["format"]!="GAIA_DR3_LOCAL_CSV_V1" or meta["sha256"]!=sha256(data).hexdigest() or meta["source"]!=SOURCE or meta["credit"]!=CREDIT or meta["rights_status"]!="USER_SUPPLIED_NOT_VERIFIED" or not isinstance(meta["export_query"],str) or not meta["export_query"].strip():
        raise ValueError("Gaia manifest mismatch")
    return Catalog(parse_gaia(data),dict(meta,manifest_sha256=sha256(raw).hexdigest(),
        frame="ICRS",epoch="J2016.0_TCB",magnitude_band="Gaia G",proper_motion="LINEAR_TANGENT_DIRECTION_ONLY"))

def create_manifest(path,target,query):
    data=_read(path)
    parse_gaia(data)
    if not isinstance(query,str) or not query.strip() or len(query)>16000: raise ValueError("explicit export query required")
    write_json(target,dict(format="GAIA_DR3_LOCAL_CSV_V1",sha256=sha256(data).hexdigest(),
               source=SOURCE,credit=CREDIT,rights_status="USER_SUPPLIED_NOT_VERIFIED",export_query=query))

def propagate(star,jyear):
    """Linear tangent direction, normalized. No parallax or perspective acceleration."""
    dt=jyear-star.epoch_jyear
    if not isfinite(dt) or abs(dt)>100: raise ValueError("proper motion extrapolation exceeds 100 years")
    a,d=radians(star.ra_deg),radians(star.dec_deg)
    base=(cos(d)*cos(a),cos(d)*sin(a),sin(d))
    east=(-sin(a),cos(a),0.)
    north=(-sin(d)*cos(a),-sin(d)*sin(a),cos(d))
    scale=radians(1/3600000)*dt
    x,y,z=(v+scale*(star.pmra_mas_yr*e+star.pmdec_mas_yr*n) for v,e,n in zip(base,east,north))
    return degrees(atan2(y,x))%360,degrees(atan2(z,hypot(x,y)))

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv",type=Path,nargs="?")
    p.add_argument("manifest",type=Path,nargs="?")
    p.add_argument("--query",help="exact ADQL used for export")
    p.add_argument("--example-query",action="store_true")
    a=p.parse_args()
    if a.example_query:
        print(ADQL);return
    if not a.csv or not a.manifest or not a.query: p.error("CSV, new manifest and exact query required")
    create_manifest(a.csv,a.manifest,a.query)

if __name__=="__main__": main()
