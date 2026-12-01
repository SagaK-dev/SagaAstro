"""Source-bound, full-raster identity and localization evaluation.

Truth is independently supplied, never populated from solver candidates.
This evaluates candidates, not a proof of scientific identification.
"""
from pathlib import Path
from hashlib import sha256
from math import dist,isfinite,sqrt
from .verify import _regular,strict_json,MAX_JSON
from .events import write_json
from .photo_scale import source_xy
from .photo_evaluation import line_distance,read_bounded
from .discovery_batch import verify_batch,CANDIDATE

KINDS=("STAR","BODY","SATELLITE","CONSTELLATION")
STRICT=CANDIDATE-{"SAMPLED_POINT_COINCIDENCE"}
FRAME="ZERO_BASED_ENCODED_SOURCE_PIXEL_CENTERS"

def read_report(configuration,directory):
    path=Path(directory)/"search-report.json"
    raw=read_bounded(path,MAX_JSON)
    check=verify_batch(configuration,directory)
    if check["status"]!="CONSISTENT" or read_bounded(path,MAX_JSON)!=raw:raise ValueError("batch consistency check failed")
    return strict_json(raw),sha256(raw).hexdigest()

def text(value):
    if not isinstance(value,str) or not value.strip() or len(value)>256 or not value.isprintable():raise ValueError("invalid review text")
    return value

def template(configuration,directory,output,*,dataset_id,label_source):
    r,digest=read_report(configuration,directory)
    result=dict(format_version=1,dataset_id=text(dataset_id),label_source=text(label_source),
        report_sha256=digest,coordinate_frame=FRAME,photos=[
            dict(index=f["index"],source_sha256=f["report"]["source_sha256"],reviewed_full_raster=False,objects=[])
            for f in r["photos"]])
    if Path(output).resolve().is_relative_to(Path(directory).resolve()):raise ValueError("write outside result folder")
    write_json(output,result);return result

def object_key(k):
    text(k)
    kind,sep,identifier=k.partition(":")
    if not sep or kind not in KINDS or not identifier.strip():raise ValueError("invalid object key")
    return kind

def point(p,w,h):
    if not isinstance(p,list) or len(p)!=2 or any(type(v) not in (int,float) or not isfinite(v) for v in p) or not 0<=p[0]<w or not 0<=p[1]<h:
        raise ValueError("point outside source raster")
    return p

def pattern_edges(rows,w,h,*,geometry=None):
    """Key raster chords by endpoint identities, not nearest geometric line."""
    if not isinstance(rows,list) or not 1<=len(rows)<=2000:raise ValueError("pattern edge count limit")
    result={}
    for row in rows:
        keys={"a","b","points"} if geometry is None else {"a","b","points","supported"}
        if not isinstance(row,dict) or set(row)!=keys:raise ValueError("invalid pattern edge")
        a,b=text(row["a"]),text(row["b"])
        if a==b:raise ValueError("duplicate pattern endpoint")
        xy=row["points"]
        if not isinstance(xy,list) or len(xy)!=2:raise ValueError("pattern requires two endpoints")
        if geometry is not None:
            if type(row["supported"]) is not bool:raise ValueError("invalid support flag")
            xy=[source_xy(*p,geometry) for p in xy]
        xy=[point(p,w,h) for p in xy]
        if xy[0]==xy[1]:raise ValueError("zero length pattern chord")
        key=tuple(sorted((a,b)))
        if key in result:raise ValueError("duplicate pattern edge")
        result[key]=xy if a==key[0] else xy[::-1]
    return result

def truth_objects(rows,w,h):
    if not isinstance(rows,list) or len(rows)>5000:raise ValueError("truth count limit")
    result={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"key","feature","coordinates"}:raise ValueError("invalid truth object")
        key=row["key"];kind=object_key(key);feature=row["feature"];p=row["coordinates"]
        if key in result:raise ValueError("duplicate truth key")
        if kind=="CONSTELLATION":
            if feature=="PATTERN":
                if p is not None:raise ValueError("identity-only pattern coordinates must be null")
            elif feature=="PATTERN_EDGES":pattern_edges(p,w,h)
            else:raise ValueError("invalid constellation truth feature")
        elif feature=="POINT":point(p,w,h)
        elif feature=="LINE" and kind=="SATELLITE":
            if not isinstance(p,list) or len(p)!=2:raise ValueError("line requires endpoints")
            a,b=[point(x,w,h) for x in p]
            if a==b:raise ValueError("zero length truth line")
        else:raise ValueError("unsupported truth geometry")
        result[key]=row
    return result

def prediction(row,g):
    if row["kind"]=="CONSTELLATION":return "PATTERN",None
    if row["status"]=="GEOMETRIC_LINE_CANDIDATE":
        p=row["detected_segments"]
        if len(p)!=1 or len(p[0])!=2:raise ValueError("line candidate missing geometry")
        return "LINE",[source_xy(*x,g) for x in p[0]]
    p=row["detected_points"]
    if len(p)!=1:raise ValueError("point candidate missing geometry")
    return "POINT",source_xy(*p[0],g)

def counts(tp,fp,fn):
    return dict(tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp) if tp+fp else None,
        recall=tp/(tp+fn) if tp+fn else None,f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None)

def score_photo(report,truth,*,point_gate,line_gate,include_sampled):
    for g in (point_gate,line_gate):
        if type(g) not in (int,float) or not isfinite(g) or not 0<g<=100:raise ValueError("pixel gate must be 0–100")
    geom=report["geometry"]
    expected=truth_objects(truth,geom["source_width"],geom["source_height"])
    pred={};all_rows={}
    for row in report["items"]:
        key=row["key"]
        if object_key(key)!=row["kind"] or key in all_rows:raise ValueError("invalid candidate identity")
        all_rows[key]=row
        if row["status"] in (CANDIDATE if include_sampled else STRICT):pred[key]=row
    by_kind={};details=[];edge_scores=[]
    # Geometry review is explicit and scoped only to PATTERN_EDGES truth rows.
    # Include predicted-only overlay geometry in this separate metric; support
    # flags do not turn a predicted chord into an observed stellar match.
    for key,want in sorted(expected.items()):
        if want["feature"]!="PATTERN_EDGES":continue
        w,h=geom["source_width"],geom["source_height"]
        a=pattern_edges(want["coordinates"],w,h)
        row=all_rows.get(key)
        b=pattern_edges(row["pattern_edges"],w,h,geometry=geom) if row and row.get("pattern_edges") else {}
        errors={k:max(dist(a[k][0],b[k][0]),dist(a[k][1],b[k][1])) for k in a.keys()&b.keys()}
        good={k for k,e in errors.items() if e<=line_gate}
        edge_scores.append(dict(key=key,metrics=counts(len(good),len(b)-len(good),len(a)-len(good)),
            edges=[dict(a=k[0],b=k[1],error_source_px=errors.get(k),
                status="MATCH" if k in good else "WRONG_POSITION" if k in errors else "MISSING" if k in a else "EXTRA") for k in sorted(a.keys()|b.keys())],
            position_errors_source_px=[errors[k] for k in sorted(errors)]))
    edge_by_key={r["key"]:r for r in edge_scores}
    for kind in KINDS:
        t={k for k in expected if object_key(k)==kind};p={k for k in pred if object_key(k)==kind}
        common=t&p;correct=set();errors=[]
        for key in sorted(common):
            want=expected[key];f,xy=prediction(pred[key],geom)
            error=None
            if f=="PATTERN" and want["feature"]=="PATTERN_EDGES":
                edge=edge_by_key[key]["metrics"]
                if edge["fp"]==edge["fn"]==0:correct.add(key)
                f="PATTERN_EDGES"
            elif f==want["feature"]:
                if f=="PATTERN":correct.add(key)
                else:
                    error=dist(xy,want["coordinates"]) if f=="POINT" else line_distance(xy,want["coordinates"])
                    errors.append(error)
                    if error<=(point_gate if f=="POINT" else line_gate):correct.add(key)
            details.append(dict(key=key,status="MATCH" if key in correct else "WRONG_GEOMETRY_OR_POSITION",
                error_source_px=error,predicted_feature=f,truth_feature=want["feature"]))
        details.extend(dict(key=k,status="FALSE_POSITIVE") for k in sorted(p-t))
        details.extend(dict(key=k,status="MISSED_OR_ABSTAINED") for k in sorted(t-p))
        by_kind[kind]=dict(identity=counts(len(common),len(p-common),len(t-common)),
            identity_and_position=counts(len(correct),len(p-correct),len(t-correct)),
            position_errors_source_px=errors)
    return dict(by_kind=by_kind,details=details,alignment_status=report["status"],
        reviewed_pattern_edges=edge_scores)

def evaluate(configuration,directory,labels,*,point_gate=5.,line_gate=8.):
    r,rhash=read_report(configuration,directory)
    raw=read_bounded(labels,8*1024*1024);obj=strict_json(raw)
    if not isinstance(obj,dict) or set(obj)!={"format_version","dataset_id","label_source","report_sha256","coordinate_frame","photos"} or type(obj["format_version"]) is not int or obj["format_version"]!=1 or obj["report_sha256"]!=rhash or obj["coordinate_frame"]!=FRAME:
        raise ValueError("review envelope/report hash mismatch")
    text(obj["dataset_id"]);text(obj["label_source"])
    if not isinstance(obj["photos"],list) or len(obj["photos"])!=len(r["photos"]):raise ValueError("review must cover every photo")
    result={}
    for policy,include in (("strict_candidates",False),("including_sampled_coincidences",True)):
        photos=[]
        for f,truth in zip(r["photos"],obj["photos"]):
            report=f["report"]
            if not isinstance(truth,dict) or set(truth)!={"index","source_sha256","reviewed_full_raster","objects"} or type(truth["index"]) is not int or truth["index"]!=f["index"] or truth["source_sha256"]!=report["source_sha256"] or truth["reviewed_full_raster"] is not True:
                raise ValueError("explicit full review of every source required")
            photos.append(dict(index=f["index"],**score_photo(report,truth["objects"],point_gate=point_gate,line_gate=line_gate,include_sampled=include)))
        by_kind={}
        for kind in KINDS:
            rows=[p["by_kind"][kind] for p in photos]
            by_kind[kind]={metric:counts(*(sum(x[metric][k] for x in rows) for k in ("tp","fp","fn"))) for metric in ("identity","identity_and_position")}
            errors=[e for x in rows for e in x["position_errors_source_px"]]
            by_kind[kind]["position_error"]=dict(count=len(errors),rms_px=sqrt(sum(x*x for x in errors)/len(errors)) if errors else None,max_px=max(errors,default=None))
        edges=[e for p in photos for e in p["reviewed_pattern_edges"]]
        errors=[v for e in edges for v in e["position_errors_source_px"]]
        result[policy]=dict(photos=photos,by_kind=by_kind,reviewed_pattern_edges=dict(
            reviewed_patterns=len(edges),metrics=counts(*(sum(e["metrics"][k] for e in edges) for k in ("tp","fp","fn"))),
            position_error=dict(count=len(errors),rms_px=sqrt(sum(x*x for x in errors)/len(errors)) if errors else None,max_px=max(errors,default=None))))
    return dict(format_version=1,dataset_id=obj["dataset_id"],label_source=obj["label_source"],report_sha256=rhash,
        labels_sha256=sha256(raw).hexdigest(),coordinate_frame=FRAME,point_gate_px=point_gate,line_gate_px=line_gate,
        photo_count=len(r["photos"]),alignment_available=sum(f["report"]["status"]=="CANDIDATE_LIST_AVAILABLE" for f in r["photos"]),
        policies=result,truth_quality="CALLER_SUPPLIED_NOT_INDEPENDENTLY_VERIFIED",scientific_validity="NOT_ESTABLISHED",
        scope="REVIEWED_NAMED_OBJECTS_AND_EXPLICIT_PATTERN_EDGE_GEOMETRY_ONLY")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    t=sub.add_parser("template");e=sub.add_parser("evaluate")
    for s in (t,e):
        s.add_argument("configuration",type=Path);s.add_argument("directory",type=Path)
    t.add_argument("output",type=Path);t.add_argument("--dataset-id",required=True);t.add_argument("--label-source",required=True)
    e.add_argument("labels",type=Path);e.add_argument("output",type=Path);e.add_argument("--point-gate",type=float,default=5.);e.add_argument("--line-gate",type=float,default=8.)
    a=p.parse_args()
    try:
        if a.action=="template":template(a.configuration,a.directory,a.output,dataset_id=a.dataset_id,label_source=a.label_source)
        else:
            if a.output.resolve().is_relative_to(a.directory.resolve()):raise ValueError("write outside result folder")
            result=evaluate(a.configuration,a.directory,a.labels,point_gate=a.point_gate,line_gate=a.line_gate)
            write_json(a.output,result);print(json.dumps({k:v["by_kind"] for k,v in result["policies"].items()},indent=2))
    except (OSError,ValueError,TypeError,KeyError,ImportError) as exc:p.exit(1,f"Evaluation failed: {exc}\n")
if __name__=="__main__":main()
