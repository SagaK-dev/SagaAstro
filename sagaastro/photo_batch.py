"""Analyze up to 100 explicit local photographs independently."""
from pathlib import Path
import json
from .photo import analyze_photo,verify_photo
from .events import write_json

def run_batch(sources,destination,*,utc=None,black=None,white=None,analysis_max_pixels=None):
    from .photo_input import explicit_utc
    explicit_utc(utc)
    from .photo_scale import validate_limit
    validate_limit(analysis_max_pixels)
    paths=[Path(x) for x in sources]
    if not 1<=len(paths)<=100 or len({x.resolve() for x in paths})!=len(paths):raise ValueError("select 1–100 distinct paths")
    root=Path(destination);root.mkdir(parents=True,exist_ok=False)
    write_json(root/"batch-plan.json",dict(format_version=1,input_kind="STILL_PHOTO_BATCH",source_names=[p.name for p in paths],
                                           caller_utc=utc,black=black,white=white,analysis_max_pixels=analysis_max_pixels))
    rows=[]
    with (root/"batch-results.jsonl").open("x",encoding="utf-8") as log:
        for i,p in enumerate(paths,1):
            name=f"photo-{i:04d}";row=dict(source_name=p.name,output=name)
            try:
                report=analyze_photo(p,root/name,utc=utc,black=black,white=white,analysis_max_pixels=analysis_max_pixels)
                check=verify_photo(root/name,p)
                row.update(status=check["status"],source_sha256=report["source"]["sha256"],
                           points=len(report["point_sources"]),linear_features=len(report["linear_features"]["candidates"]))
            except (OSError,ValueError,RuntimeError,TypeError,KeyError,ImportError) as e:row.update(status="FAILED",error=str(e))
            rows.append(row);log.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n");log.flush()
    result=dict(format_version=1,results=rows,successful=sum(r["status"]=="CONSISTENT" for r in rows),
                failed=sum(r["status"]!="CONSISTENT" for r in rows),scientific_validity="NOT_ESTABLISHED")
    write_json(root/"batch-summary.json",result)
    return result

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources",nargs="+",type=Path);p.add_argument("--output",required=True,type=Path)
    p.add_argument("--utc");p.add_argument("--black",type=float);p.add_argument("--white",type=float)
    p.add_argument("--analysis-max-pixels",type=int)
    a=p.parse_args()
    try:
        r=run_batch(a.sources,a.output,utc=a.utc,black=a.black,white=a.white,analysis_max_pixels=a.analysis_max_pixels)
        print(json.dumps(r,ensure_ascii=False,indent=2))
        return 2 if r["failed"] else 0
    except (OSError,ValueError,TypeError) as e:p.exit(1,f"Photo batch failed: {e}\n")

if __name__=="__main__":raise SystemExit(main())
