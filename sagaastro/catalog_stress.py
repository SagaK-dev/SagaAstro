"""Measure discovery on synthetic images of real catalog stars, not real photos."""
from pathlib import Path
from tempfile import TemporaryDirectory
from math import tan,radians
from time import perf_counter
from .discovery_catalog import import_hyg
from .catalog import load_catalog,predict
from .sky_labels import load_labels
from .optics import Orientation,horizontal_to_enu
from .discovery import discover_photo
from .discovery_evaluation import score_photo
from .events import write_json

HYG_REVISION="3bf37f4b2d5460e1278286320d1d62fab9b493c1"
HYG_URL="https://raw.githubusercontent.com/astronexus/HYG-Database/"+HYG_REVISION+"/hyg/CURRENT/hygdata_v41.csv"

EXPECTED_SOURCE_SHA256="d9f69fd86bbf90a4e4d52b4c5c53eacfa6dfc0bfdef85bfd94f095e0bebe4ebd"
EXPECTED_SUBSET_SHA256="aa3df3ed4496eabb7018dcc0d6f0f94df2fcbd6d8f22e91fd2bbdfede6d61892"

def regression_gate(result):
    """A deterministic-fixture regression, NOT a real-photo accuracy gate."""
    checks=[]
    def check(name,passed):checks.append(dict(name=name,passed=bool(passed)))
    provenance=result["catalog_import"]
    check("source_sha256",provenance["source_sha256"]==EXPECTED_SOURCE_SHA256)
    check("subset_sha256",provenance["catalog_sha256"]==EXPECTED_SUBSET_SHA256)
    keys=[(c["field"],c.get("supplied_fov_deg")) for c in result["cases"]]
    check("exact_fixture_cases",keys==[(124,50.),(124,None),(125,70.),(125,None),("blank",None)])
    for c in result["cases"]:
        m=c["metrics"]["identity_and_position"]
        if c["field"]=="blank":
            check("blank_no_candidates",c["truth_star_count"]==0 and m["tp"]==m["fp"]==m["fn"]==0 and c["status"]=="INSUFFICIENT_SOLVER_SOURCES")
        else:
            check(f"field_{c['field']}_fov_{c.get('supplied_fov_deg')}",c["truth_star_count"]==24 and c["status"]=="CANDIDATE_LIST_AVAILABLE" and m["tp"]>=22 and m["fp"]==0 and m["tp"]+m["fn"]==24)
    return dict(status="PASS" if all(c["passed"] for c in checks) else "FAIL",checks=checks,
        min_correct_per_positive_case=22,max_false_candidates=0,scope="PINNED_SYNTHETIC_REGRESSION_ONLY",
        scientific_acceptance="NOT_ESTABLISHED")

def benchmark(source,output):
    import numpy as np
    from PIL import Image
    from importlib.metadata import version
    site=dict(latitude_deg=35.,longitude_deg=138.,height_m=0.)
    utc="2019-12-10T12:00:00Z"
    with TemporaryDirectory() as d:
        root=Path(d);catalog_dir=root/"catalog"
        provenance=import_hyg(source,catalog_dir,max_stars=4000)
        cat=load_catalog(catalog_dir/"stars.csv",catalog_dir/"manifest.json")
        labels=load_labels(catalog_dir/"labels.json",cat)
        if len(cat.stars)!=4000 or not {"HIP 32349","HIP 91262","HIP 11767"}<={s.id for s in cat.stars}:raise ValueError("expected full real-catalog bright subset and known IDs")
        refs=predict(cat,utc,**site,max_stars=5000)["stars"]
        # Two fixed above-horizon fields; render independent pixel projection
        # directly from the rotation basis and unit directions.
        w,h=640,480;cx,cy=(w-1)/2,(h-1)/2
        cases=[]
        for az,alt,fov,seed in ((120.,55.,50.,124),(240.,45.,70.,125)):
            f=w/(2*tan(radians(fov)/2));basis=np.asarray(Orientation(az,alt,17).basis())
            rng=np.random.default_rng(seed);img=np.clip(rng.normal(12,1.4,(h,w)),0,255);truth=[];positions=[]
            yy,xx=np.indices((h,w))
            for s in refs:
                if s["altitude_deg"]<3:continue
                x,y,z=basis@np.asarray(horizontal_to_enu(s["azimuth_deg"],s["altitude_deg"]))
                if z<=0:continue
                px,py=cx+f*x/z,cy+f*y/z
                if not 15<=px<w-15 or not 15<=py<h-15 or any(np.hypot(px-a,py-b)<12 for a,b in positions):continue
                positions.append((px,py));truth.append(dict(key="STAR:"+s["id"],feature="POINT",coordinates=[float(px),float(py)]))
                # rank-based synthetic brightness, not calibrated photometry
                img+=(180-4*len(truth))*np.exp(-((xx-px)**2+(yy-py)**2)/4)
                if len(truth)>=24:break
            if len(truth)<12:raise ValueError("insufficient actual catalog stars in synthetic field")
            # Add three unlabeled point distractors outside known star gates.
            added=0
            for _ in range(200):
                px,py=map(float,rng.uniform([15,15],[w-15,h-15]))
                if any(np.hypot(px-a,py-b)<20 for a,b in positions):continue
                positions.append((px,py));img+=90*np.exp(-((xx-px)**2+(yy-py)**2)/4);added+=1
                if added==3:break
            name=f"field-{seed}.jpg";path=root/name
            Image.fromarray(np.clip(np.rint(img),0,250).astype(np.uint8)).save(path,quality=95)
            for given in (fov,None):
                started=perf_counter()
                _,r=discover_photo(path,cat,labels,**site,start_utc=utc,end_utc=utc,horizontal_fov=given)
                elapsed=perf_counter()-started
                score=score_photo(r,truth,point_gate=5.,line_gate=8.,include_sampled=False)
                cases.append(dict(field=seed,actual_fov_deg=fov,supplied_fov_deg=given,truth_star_count=len(truth),distractors=added,
                    status=r["status"],focal_diagnostic=r.get("focal_diagnostic"),trials=r["trials"],seed_catalog_count=r.get("seed_catalog_count"),
                    elapsed_host_s=elapsed,metrics=score["by_kind"]["STAR"],source_sha256=r["source_sha256"]))
        # Blank negative is included, rather than excluding unresolved frames.
        path=root/"blank.png";Image.fromarray(np.zeros((h,w),np.uint8)).save(path)
        _,r=discover_photo(path,cat,labels,**site,start_utc=utc,end_utc=utc)
        cases.append(dict(field="blank",truth_star_count=0,status=r["status"],metrics=score_photo(r,[],point_gate=5.,line_gate=8.,include_sampled=False)["by_kind"]["STAR"]))
        result=dict(format_version=1,fixture="REAL_CATALOG_SYNTHETIC_RENDER_NOT_OBSERVED_SKY",catalog_import=provenance,
            reference_url=HYG_URL,reference_revision=HYG_REVISION,attribution="David Nash / Astronexus HYG v4.1, CC BY-SA 4.0",
            input_revision_status="CALLER_FILE_NOT_AUTHENTICATED",software={k:version(k) for k in ("astropy","numpy","scipy","opencv-python","Pillow")},
            cases=cases,scientific_validity="NOT_ESTABLISHED",acceptance="MEASUREMENT_ONLY_NO_ACCURACY_GATE")
        result["regression_gate"]=regression_gate(result)
        write_json(output,result)
        return result

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("hyg",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--require-regression",action="store_true",help="require pinned fixture regression only")
    a=p.parse_args();r=benchmark(a.hyg,a.output)
    print(json.dumps(dict(fixture=r["fixture"],regression_gate=r["regression_gate"],cases=[dict(field=c["field"],status=c["status"],metrics=c["metrics"]["identity_and_position"]) for c in r["cases"]]),indent=2))
    return 1 if a.require_regression and r["regression_gate"]["status"]!="PASS" else 0
if __name__=="__main__":raise SystemExit(main())
