"""Reproducible offline discovery with per-photo time windows and scale proposals."""
from pathlib import Path
from hashlib import file_digest,sha256
from importlib.metadata import version
import json
from .verify import _regular,_json,strict_json,MAX_JSON
from .catalog import load_catalog
from .sky_labels import load_labels
from .discovery import render_selection
from .discovery_series import discover_series
from .astronomy import _utc

CANDIDATE={"GEOMETRIC_POINT_CANDIDATE","GEOMETRIC_LINE_CANDIDATE","PATTERN_CANDIDATE","SAMPLED_POINT_COINCIDENCE"}

def digest(path):
    with _regular(path).open("rb") as f:return file_digest(f,"sha256").hexdigest()

def run_batch(configuration,output):
    import cv2
    from .events import write_json
    config=_regular(Path(configuration));base=config.resolve().parent
    with config.open("rb") as f:raw=f.read(262145)
    if len(raw)>262144:raise ValueError("config byte limit")
    cfg=strict_json(raw)
    keys={"format_version","site","catalog","manifest","labels","satellites","allow_prediction","photos"}
    if not isinstance(cfg,dict) or set(cfg) not in (keys,keys|{"satellite_sequence"}) or type(cfg["format_version"]) is not int or cfg["format_version"]!=1:raise ValueError("invalid discovery batch config")
    if type(cfg["allow_prediction"]) is not bool:raise ValueError("invalid EOP flag")
    if not isinstance(cfg["site"],dict) or set(cfg["site"])!={"latitude_deg","longitude_deg","height_m"}:raise ValueError("explicit observing site required")
    inputs={}
    def resolve(name):
        if not isinstance(name,str) or not 1<=len(name)<=1024:raise ValueError("invalid local path")
        p=Path(name)
        if p.is_absolute() or p.drive or ".." in p.parts:raise ValueError("relative path required")
        p=(base/p).resolve(strict=True)
        if not p.is_relative_to(base):raise ValueError("input escapes configuration folder")
        _regular(p)
        if p.stat().st_size>128*1024*1024:raise ValueError("input byte limit")
        key=p.relative_to(base).as_posix();h=digest(p)
        if key in inputs and inputs[key]!=h:raise ValueError("input changed")
        inputs[key]=h
        return p
    cp,mp=resolve(cfg["catalog"]),resolve(cfg["manifest"])
    cat=load_catalog(cp,mp)
    if cat.metadata["sha256"]!=inputs[cp.relative_to(base).as_posix()]:raise ValueError("catalog changed")
    labels=load_labels(resolve(cfg["labels"]),cat) if cfg["labels"] is not None else None
    sats=[]
    if cfg["satellites"] is not None:
        p=resolve(cfg["satellites"])
        with p.open("rb") as f:data=f.read(65537)
        if len(data)>65536:raise ValueError("TLE list byte limit")
        sats=strict_json(data)
        if not isinstance(sats,list):raise ValueError("TLE list must be an array")
    if not isinstance(cfg["photos"],list) or not 1<=len(cfg["photos"])<=8:raise ValueError("1–8 photos required")
    photos=[];seen=set()
    for item in cfg["photos"]:
        if not isinstance(item,dict) or set(item)!={"file","start_utc","end_utc","azimuth_deg","azimuth_tolerance_deg","horizontal_fov","exposure_s"}:raise ValueError("invalid per-photo options")
        p=resolve(item["file"]);h=inputs[p.relative_to(base).as_posix()]
        if h in seen:raise ValueError("duplicate photo bytes")
        seen.add(h);_utc(item["start_utc"]);_utc(item["end_utc"]);photos.append((p,h,item))
    sequence_config=cfg.get("satellite_sequence")
    if "satellite_sequence" in cfg:
        from .satellite_sequence import validate_sequence
        validate_sequence(sequence_config,len(photos))
    root=Path(output)
    root.mkdir(parents=True,exist_ok=False)
    rows=[];by_target={};total=0
    series=discover_series([(p,{k:v for k,v in item.items() if k!="file"}) for p,_,item in photos],
        cat,labels,**cfg["site"],satellites=sats,allow_prediction=cfg["allow_prediction"])
    for i,((p,h,item),(image,r)) in enumerate(zip(photos,series),1):
        if r["source_sha256"]!=h:raise ValueError("photo changed during analysis")
        selected=[x["key"] for x in r["items"] if x["status"] in CANDIDATE]
        out=render_selection(image,r,selected)
        ok,encoded=cv2.imencode(".png",out)
        if not ok:raise OSError("overlay encoding failed")
        data=encoded.tobytes();total+=len(data)
        if total>256*1024*1024:raise ValueError("overlay total byte limit")
        name=f"photo-{i:03d}.png"
        with (root/name).open("xb") as f:f.write(data)
        rows.append(dict(index=i,source=item["file"],report=r,selected_keys=selected,
                         overlay=dict(file=name,bytes=len(data),sha256=sha256(data).hexdigest())))
        for x in r["items"]:
            target=by_target.setdefault(x["key"],dict(key=x["key"],name=x["name"],kind=x["kind"],photo_status=[]))
            target["photo_status"].append(dict(photo=i,status=x["status"]))
    for name,h in inputs.items():
        if digest(base/name)!=h:raise ValueError("input changed during batch")
    if digest(config)!=sha256(raw).hexdigest():raise ValueError("configuration changed")
    summary=[]
    for key,target in sorted(by_target.items()):
        hits=[r["photo"] for r in target["photo_status"] if r["status"] in CANDIDATE]
        summary.append(dict(**target,candidate_photos=hits,candidate_count=len(hits),identity="NOT_ESTABLISHED"))
    result=dict(format_version=1,method="DISCOVERY_BATCH_V1",configuration_sha256=sha256(raw).hexdigest(),
        input_sha256=inputs,software={k:version(k) for k in ("astropy","astropy-iers-data","numpy","scipy","opencv-python","Pillow","sgp4")},
        photos=rows,target_summary=summary,identity="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED",
        coverage="ONLY_LOCAL_REFERENCE_SET_AND_SAMPLED_TIMES",completion="REPORT_WRITTEN_NOT_SCIENTIFIC_ACCEPTANCE")
    if sequence_config is not None:
        from .satellite_sequence import correlate_satellite_sequence
        result["satellite_sequence"]=correlate_satellite_sequence([x["report"] for x in rows],sequence_config)
    data=(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode("utf-8")
    if len(data)>MAX_JSON:raise ValueError("report byte limit")
    with (root/"search-report.json").open("xb") as f:f.write(data)
    return result

def verify_batch(configuration,output):
    import tempfile
    root=Path(output)
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe result folder")
        r=_json(root/"search-report.json")
        if r.get("method")!="DISCOVERY_BATCH_V1" or not isinstance(r.get("photos"),list) or not 1<=len(r["photos"])<=8:raise ValueError("invalid batch report")
        if {p.name for p in root.iterdir()}!={"search-report.json",*(f"photo-{i:03d}.png" for i in range(1,len(r["photos"])+1))}:raise ValueError("unexpected output files")
        for i,row in enumerate(r["photos"],1):
            p=root/f"photo-{i:03d}.png";o=row["overlay"]
            if o["file"]!=p.name or digest(p)!=o["sha256"] or p.stat().st_size!=o["bytes"]:raise ValueError("overlay mismatch")
        with tempfile.TemporaryDirectory() as d:
            computed=run_batch(configuration,Path(d)/"recomputed")
            # Python equates booleans, integers and equal floats. Compare
            # canonical JSON instead so a different field type is detectable.
            canonical=lambda value:json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":"))
            if canonical(computed)!=canonical(r):raise ValueError("report does not reproduce")
        return dict(status="CONSISTENT",scientific_validity="NOT_ESTABLISHED")
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ImportError) as e:
        return dict(status="INCONSISTENT",error=str(e))

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("configuration",type=Path);p.add_argument("output",type=Path);p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    try:
        r=verify_batch(a.configuration,a.output) if a.verify else run_batch(a.configuration,a.output)
        print(json.dumps(r if a.verify else dict(photos=[dict(index=x["index"],status=x["report"]["status"]) for x in r["photos"]],targets=len(r["target_summary"])),ensure_ascii=False,indent=2))
        return 2 if r.get("status")=="INCONSISTENT" else 0
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:p.exit(1,f"Discovery failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
