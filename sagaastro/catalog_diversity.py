"""Diverse real-catalog synthetic JPEG measurements, not actual photographs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from math import tan,radians
from time import perf_counter
from datetime import timedelta
from .catalog_stress import EXPECTED_SOURCE_SHA256,EXPECTED_SUBSET_SHA256,HYG_URL,HYG_REVISION
from .discovery_catalog import import_hyg
from .catalog import load_catalog,predict
from .sky_labels import load_labels
from .optics import Orientation,horizontal_to_enu
from .discovery import discover_photo
from .discovery_evaluation import score_photo,counts
from .astronomy import _utc
from .events import write_json

FIELDS=(
    (201,35.,65.,30.,-32.,0.,"2019-12-10T12:00:00Z"),
    (202,285.,42.,90.,71.,0.,"2019-12-10T12:00:00Z"),
    (203,95.,28.,50.,-21.,.018,"2019-12-11T18:00:00Z"),
    (204,205.,58.,70.,94.,-.022,"2019-12-11T18:00:00Z"),
)

def benchmark(source,output):
    import numpy as np
    from PIL import Image
    from importlib.metadata import version
    site=dict(latitude_deg=35.,longitude_deg=138.,height_m=0.)
    with TemporaryDirectory() as d:
        root=Path(d);catdir=root/"catalog";provenance=import_hyg(source,catdir,max_stars=4000)
        if provenance["source_sha256"]!=EXPECTED_SOURCE_SHA256 or provenance["catalog_sha256"]!=EXPECTED_SUBSET_SHA256:raise ValueError("pinned catalog hash mismatch")
        cat=load_catalog(catdir/"stars.csv",catdir/"manifest.json");labels=load_labels(catdir/"labels.json",cat)
        cases=[]
        for seed,az,alt,fov,roll,k1,utc in FIELDS:
            refs=predict(cat,utc,**site,max_stars=5000)["stars"]
            w,h=640,480;cx,cy=(w-1)/2,(h-1)/2;f=w/(2*tan(radians(fov)/2))
            basis=np.asarray(Orientation(az,alt,roll).basis())
            rng=np.random.default_rng(seed);yy,xx=np.indices((h,w))
            img=np.clip(rng.normal(12,1.6,(h,w))+6*xx/w+4*yy/h,0,255)
            truth=[];positions=[]
            for s in refs:
                if s["altitude_deg"]<3:continue
                x,y,z=basis@np.asarray(horizontal_to_enu(s["azimuth_deg"],s["altitude_deg"]))
                if z<=0:continue
                u,v=x/z,y/z
                if u*u+v*v>4:continue
                factor=1+k1*(u*u+v*v);px,py=cx+f*u*factor,cy+f*v*factor
                if not 15<=px<w-15 or not 15<=py<h-15 or any(np.hypot(px-a,py-b)<12 for a,b in positions):continue
                positions.append((px,py));truth.append(dict(key="STAR:"+s["id"],feature="POINT",coordinates=[float(px),float(py)]))
                img+=(190-4*len(truth))*np.exp(-((xx-px)**2+(yy-py)**2)/4)
                if len(truth)>=24:break
            if len(truth)<12:
                cases.append(dict(field=seed,status="FIXTURE_INSUFFICIENT_STARS",truth_star_count=len(truth)));continue
            added=0
            for _ in range(200):
                px,py=map(float,rng.uniform([15,15],[w-15,h-15]))
                if any(np.hypot(px-a,py-b)<20 for a,b in positions):continue
                positions.append((px,py));img+=100*np.exp(-((xx-px)**2+(yy-py)**2)/4);added+=1
                if added==3:break
            path=root/f"field-{seed}.jpg"
            Image.fromarray(np.clip(np.rint(img),0,250).astype(np.uint8)).save(path,quality=90)
            for given in (fov,None):
                t=_utc(utc);lo=t if given is not None else t-timedelta(minutes=5);hi=t if given is not None else t+timedelta(minutes=5)
                started=perf_counter()
                _,r=discover_photo(path,cat,labels,**site,start_utc=lo,end_utc=hi,azimuth_deg=az,azimuth_tolerance_deg=45,horizontal_fov=given)
                elapsed=perf_counter()-started
                score=score_photo(r,truth,point_gate=5.,line_gate=8.,include_sampled=False)
                cases.append(dict(field=seed,actual_fov_deg=fov,supplied_fov_deg=given,actual_k1=k1,roll_deg=roll,
                    true_focal_px=f,truth_star_count=len(truth),distractors=added,actual_utc=utc,time_window_seconds=(hi-lo).total_seconds(),
                    status=r["status"],model=r.get("model"),trials=r["trials"],focal_diagnostic=r.get("focal_diagnostic"),
                    elapsed_host_s=elapsed,metrics=score["by_kind"]["STAR"],details=[x for x in score["details"] if x["key"].startswith("STAR:")],
                    source_sha256=r["source_sha256"]))
        valid=[c for c in cases if "metrics" in c]
        aggregate=counts(*(sum(c["metrics"]["identity_and_position"][k] for c in valid) for k in ("tp","fp","fn")))
        result=dict(format_version=1,fixture="DIVERSE_REAL_CATALOG_SYNTHETIC_JPEG_NOT_ACTUAL_PHOTOGRAPHS",
            catalog_import=provenance,reference_url=HYG_URL,reference_revision=HYG_REVISION,
            attribution="David Nash / Astronexus HYG v4.1, CC BY-SA 4.0",
            software={k:version(k) for k in ("astropy","numpy","scipy","opencv-python","Pillow")},
            planned_fields=len(FIELDS),planned_searches=2*len(FIELDS),executed_searches=len(valid),cases=cases,aggregate=aggregate,
            scientific_validity="NOT_ESTABLISHED",acceptance="MEASUREMENT_ONLY")
        write_json(output,result);return result

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("hyg",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();r=benchmark(a.hyg,a.output)
    print(json.dumps(dict(aggregate=r["aggregate"],cases=[dict(field=c["field"],status=c["status"],metrics=c.get("metrics",{}).get("identity_and_position")) for c in r["cases"]]),indent=2))
if __name__=="__main__":main()
