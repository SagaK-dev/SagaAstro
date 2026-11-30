"""Evaluate point/line candidate extraction against caller-reviewed full rasters.

Labels describe visible features, not astrophysical object identity.
"""
from pathlib import Path
from math import isfinite,dist
from hashlib import sha256
from collections import deque
from .verify import strict_json,_regular
from .photo import verify_photo
from .events import write_json

def metrics(truth,predicted,distance,gate):
    if type(gate) not in (int,float) or not isfinite(gate) or not 0<gate<=100:
        raise ValueError("invalid pixel gate")
    if len(truth)>1000 or len(predicted)>1000:raise ValueError("feature count limit")
    graph=[]
    for a in truth:
        edges=[(distance(a,b),j) for j,b in enumerate(predicted)]
        graph.append([j for e,j in sorted(edges) if e<=gate])
    owners={};assignments={}
    for i in range(len(truth)):
        queue=deque([i]);parents={i:None};found=None
        while queue and found is None:
            u=queue.popleft()
            for j in graph[u]:
                if j not in owners:found=(u,j);break
                owner=owners[j]
                if owner not in parents:parents[owner]=(u,j);queue.append(owner)
        if found is not None:
            u,j=found
            while True:
                owners[j]=u;assignments[u]=j
                if parents[u] is None:break
                u,j=parents[u]
    tp=len(owners);fp=len(predicted)-tp;fn=len(truth)-tp
    return dict(tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
                matches=[dict(truth_index=i,prediction_index=j,distance_px=distance(truth[i],predicted[j])) for i,j in sorted(assignments.items())],
                gate_px=gate,method="MAX_CARDINALITY_NOT_MINIMUM_TOTAL_DISTANCE")

def line_distance(a,b):
    return min(max(dist(a[0],b[0]),dist(a[1],b[1])),max(dist(a[0],b[1]),dist(a[1],b[0])))

def read_bounded(path,limit):
    with _regular(Path(path)).open("rb") as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError("evaluation file too large")
    return raw

def evaluate(source,report_dir,labels,*,point_gate=3.,line_gate=5.):
    root=Path(report_dir)
    check=verify_photo(root,source)
    if check["status"]!="CONSISTENT":raise ValueError("photo consistency check failed")
    raw=read_bounded(labels,2*1024*1024);obj=strict_json(raw)
    keys={"dataset_id","label_source","source_sha256","coordinate_frame","reviewed_full_raster","points","lines"}
    if not isinstance(obj,dict) or set(obj)!=keys or obj["reviewed_full_raster"] is not True or obj["coordinate_frame"]!="ZERO_BASED_SOURCE_PIXEL_CENTERS":
        raise ValueError("explicit full-raster review and source coordinate frame required")
    if any(not isinstance(obj[k],str) or not obj[k].strip() or len(obj[k])>256 for k in ("dataset_id","label_source")):
        raise ValueError("dataset and label source required")
    report_raw=read_bounded(root/"photo-report.json",32*1024*1024);r=strict_json(report_raw)
    if obj["source_sha256"]!=r["source"]["sha256"]:raise ValueError("labels source hash mismatch")
    if r["source"].get("pixel_frame") in ("RAW_BINNED_DECODER_RASTER_UNVERIFIED","HEIF_DECODER_RASTER_ORIENTATION_UNVERIFIED"):
        raise ValueError("decoder-derived raster label coordinates not supported")
    w,h=r["source"]["width"],r["source"]["height"]
    def point(p):
        if not isinstance(p,(tuple,list)) or len(p)!=2 or any(type(v) not in (int,float) or not isfinite(v) for v in p) or not 0<=p[0]<w or not 0<=p[1]<h:
            raise ValueError("point outside source raster")
        return tuple(p)
    def line(p):
        if not isinstance(p,(tuple,list)) or len(p)!=2:raise ValueError("two line endpoints required")
        a,b=map(point,p)
        if a==b:raise ValueError("zero-length line")
        return tuple(sorted((a,b)))
    def checked(rows,fn,*,unique):
        if not isinstance(rows,list) or len(rows)>1000:raise ValueError("feature count limit")
        result=[fn(p) for p in rows]
        if unique and len(set(result))!=len(result):raise ValueError("duplicate label")
        return result
    # Old native reports before source_xy are supported; resized reports must
    # carry explicit source coordinates, never infer them from analysis pixels.
    identity=r.get("analysis_geometry",{}).get("method","IDENTITY")=="IDENTITY"
    p=checked([s["source_xy"] if "source_xy" in s else [s["x"],s["y"]] if identity else None for s in r["point_sources"]],point,unique=False)
    l=checked([s["source_axis_endpoints_xy"] if "source_axis_endpoints_xy" in s else s["axis_endpoints_xy"] if identity else None for s in r["linear_features"]["candidates"]],line,unique=False)
    truth_p=checked(obj["points"],point,unique=True);truth_l=checked(obj["lines"],line,unique=True)
    return dict(format_version=1,dataset_id=obj["dataset_id"],label_source=obj["label_source"],
                source_sha256=obj["source_sha256"],labels_sha256=sha256(raw).hexdigest(),
                report_sha256=sha256(report_raw).hexdigest(),coordinate_frame=obj["coordinate_frame"],
                points=metrics(truth_p,p,dist,point_gate),lines=metrics(truth_l,l,line_distance,line_gate),
                extraction_status=dict(points=r["point_extraction"]["status"],lines=r["linear_features"]["status"],
                    point_truncated=r["point_extraction"].get("truncated"),line_truncated=r["linear_features"].get("truncated"),
                    tiled=r.get("tiled_analysis")),
                ground_truth_quality="CALLER_SUPPLIED_NOT_VERIFIED",scope="VISIBLE_POINT_AND_LINEAR_FEATURES_ONLY",
                independent_evaluation="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","report_dir","labels","output"):p.add_argument(name,type=Path)
    p.add_argument("--point-gate",type=float,default=3.);p.add_argument("--line-gate",type=float,default=5.)
    a=p.parse_args()
    try:
        result=evaluate(a.source,a.report_dir,a.labels,point_gate=a.point_gate,line_gate=a.line_gate)
        write_json(a.output,result);print(json.dumps({k:result[k] for k in ("points","lines")},indent=2))
    except (OSError,ValueError,TypeError,KeyError) as e:p.exit(1,f"Photo evaluation failed: {e}\n")
if __name__=="__main__":main()
