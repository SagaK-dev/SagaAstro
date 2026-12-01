"""Aggregate source-bound full-raster photo evaluation across an explicit dataset.

No download, label inference, skipped-photo aggregation or scientific accuracy claim.
"""
from pathlib import Path
from hashlib import sha256
from .photo_evaluation import evaluate,read_bounded
from .verify import strict_json
from .events import write_json

def evaluate_dataset(manifest,*,point_gate=3.,line_gate=5.):
    from math import isfinite
    if any(type(v) not in (int,float) or not isfinite(v) or not 0<v<=100 for v in (point_gate,line_gate)):
        raise ValueError("invalid evaluation gates")
    path=Path(manifest)
    raw=read_bounded(path,1024*1024);obj=strict_json(raw)
    if not isinstance(obj,dict) or set(obj)!={"format_version","dataset_id","entries"} or type(obj["format_version"]) is not int or obj["format_version"]!=1:
        raise ValueError("invalid dataset manifest")
    name=obj["dataset_id"]
    if not isinstance(name,str) or not name.strip() or len(name)>256:raise ValueError("invalid dataset id")
    entries=obj["entries"]
    if not isinstance(entries,list) or not 1<=len(entries)<=100:raise ValueError("dataset requires 1–100 entries")
    base=path.resolve().parent
    def locate(value):
        if not isinstance(value,str) or not value or len(value)>1024:raise ValueError("invalid relative path")
        rel=Path(value)
        if rel.is_absolute() or rel.drive or ".." in rel.parts:raise ValueError("dataset path must remain inside manifest folder")
        target=(base/rel).resolve()
        if not target.is_relative_to(base):raise ValueError("dataset path escapes root")
        return target
    rows=[];hashes=set()
    totals={kind:dict(tp=0,fp=0,fn=0) for kind in ("points","lines")}
    for i,entry in enumerate(entries):
        if not isinstance(entry,dict) or set(entry)!={"source","report_dir","labels"}:raise ValueError("invalid dataset entry")
        r=evaluate(locate(entry["source"]),locate(entry["report_dir"]),locate(entry["labels"]),point_gate=point_gate,line_gate=line_gate)
        if r["dataset_id"]!=name:raise ValueError("label dataset ID mismatch")
        if r["source_sha256"] in hashes:raise ValueError("duplicate source content in dataset")
        hashes.add(r["source_sha256"])
        row=dict(index=i,source=entry["source"],source_sha256=r["source_sha256"],labels_sha256=r["labels_sha256"],
                 report_sha256=r["report_sha256"],label_source=r["label_source"],
                 extraction_status={k:v for k,v in r["extraction_status"].items() if k!="tiled"})
        tiled=r["extraction_status"].get("tiled")
        if tiled is not None:
            row["tiled_diagnostics"]={k:tiled.get(k) for k in ("unresolved_tiles","truncated","boundary_line_rejections")}
            if tiled.get("stitched_lines") is not None:
                row["stitched_status"]=tiled["stitched_lines"]["status"]
        for kind in totals:
            row[kind]={k:v for k,v in r[kind].items() if k!="matches"}
            for key in totals[kind]:totals[kind][key]+=r[kind][key]
        rows.append(row)
    for t in totals.values():
        tp,fp,fn=t["tp"],t["fp"],t["fn"]
        t.update(precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,
                 f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None)
    return dict(format_version=1,dataset_id=name,manifest_sha256=sha256(raw).hexdigest(),
                evaluated_photos=len(rows),aggregation="MICRO_COUNTS_ALL_EXPLICIT_ENTRIES",
                point_gate_px=point_gate,line_gate_px=line_gate,totals=totals,photos=rows,
                ground_truth_quality="CALLER_SUPPLIED_NOT_VERIFIED",independent_evaluation="NOT_ESTABLISHED",
                scientific_validity="NOT_ESTABLISHED",scope="VISIBLE_POINT_AND_LINEAR_FEATURES_ONLY")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--point-gate",type=float,default=3.);p.add_argument("--line-gate",type=float,default=5.)
    a=p.parse_args()
    try:
        r=evaluate_dataset(a.manifest,point_gate=a.point_gate,line_gate=a.line_gate)
        write_json(a.output,r);print(json.dumps(r["totals"],indent=2))
    except (OSError,ValueError,TypeError,KeyError) as e:p.exit(1,f"Photo dataset failed: {e}\n")
if __name__=="__main__":main()
