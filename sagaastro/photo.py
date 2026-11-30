"""Analyze a local photo independently of temporal video detection."""
from pathlib import Path
from dataclasses import asdict
from hashlib import sha256
from .photo_input import load_photo,explicit_utc
from .photo_streaks import extract_streaks
from .stars import extract_sources
from .events import write_json

def render(image,points,streaks):
    import cv2
    out=cv2.cvtColor(image,cv2.COLOR_GRAY2BGR) if image.ndim==2 else image.copy()
    def xy(p):return tuple(round(v) for v in p)
    for p in points:cv2.drawMarker(out,xy((p["x"],p["y"])),(0,255,255),cv2.MARKER_CROSS,9,1)
    for i,s in enumerate(streaks,1):
        a,b=map(xy,s["axis_endpoints_xy"])
        cv2.line(out,a,b,(255,150,0),1)
        for pt in (a,b):cv2.circle(out,pt,4,(255,150,0),1)
        cv2.putText(out,f"L{i}?",a,cv2.FONT_HERSHEY_SIMPLEX,.5,(255,150,0),1)
    cv2.putText(out,"POINT / LINE CANDIDATES - NOT CALIBRATED",(4,18),cv2.FONT_HERSHEY_SIMPLEX,.45,(0,200,255),1)
    return out

def analyze_photo(source,destination,*,utc=None,black=None,white=None,point_delta=8.,line_delta=12.,snapshot=None,catalog_path=None,manifest_path=None,model_path=None,gaia=False,allow_prediction=False,analysis_max_pixels=None,tile_size=None,stitch=False,labels_path=None,bodies=()):
    if (labels_path is not None or bodies) and not all(p is not None for p in (catalog_path,manifest_path,model_path)):
        raise ValueError('named predictions require catalog, manifest and model')
    if type(stitch) is not bool or (stitch and tile_size is None):raise ValueError('stitch requires tiled analysis')
    if tile_size is not None and (analysis_max_pixels is not None or any(p is not None for p in (catalog_path,manifest_path,model_path))):
        raise ValueError('tiled analysis is pixel-only and cannot be combined with resize or catalog fitting')
    import cv2
    from .config import validate
    from .plate import digest_json
    time=explicit_utc(utc)
    image,meta=load_photo(source,black=black,white=white,analysis_max_pixels=analysis_max_pixels,native_large=tile_size is not None)
    tiled=None
    if tile_size is not None:
        from .photo_tiles import extract_tiled
        rows,lines,tiled=extract_tiled(image,tile_size=tile_size,point_delta=point_delta,line_delta=line_delta)
        points=dict(status='TILED_POINT_CANDIDATES',truncated=tiled['truncated'])
        streaks=dict(status='TILED_LINE_CANDIDATES',candidates=lines,truncated=tiled['truncated'])
        if stitch:
            from .photo_stitch import stitch_lines
            lines,diagnostic=stitch_lines(image,tile_size=tile_size,min_delta=line_delta)
            tiled['stitched_lines']=diagnostic
            streaks=dict(status=diagnostic['status'],candidates=lines,truncated=diagnostic['truncated'])
    else:
        points=extract_sources(image,min_delta=point_delta)
        rows=[asdict(s) for s in points.pop("sources")]
        streaks=extract_streaks(image,min_delta=line_delta)
    from .photo_scale import resize_analysis,annotate_source_coordinates
    geometry=meta.get("analysis_geometry")
    if geometry is None:_,geometry=resize_analysis(image,None)
    annotate_source_coordinates(rows,streaks["candidates"],geometry)
    wcs_coordinates=None
    if meta["format"]=="FITS":
        from .fits_wcs import annotate
        wcs_coordinates=annotate(meta["wcs"],rows,streaks["candidates"],meta["width"],meta["height"])
    astronomy=None
    if any(p is not None for p in (catalog_path,manifest_path,model_path)):
        if not all(p is not None for p in (catalog_path,manifest_path,model_path,snapshot,time)):
            raise ValueError("catalog, manifest, model, profile and explicit UTC required together")
        if geometry["method"]!="IDENTITY":raise ValueError("catalog fitting requires native raster; resized analysis is pixel-only")
        from .photo_sky import identify
        astronomy=identify(image,meta,snapshot,time,catalog_path,manifest_path,model_path,gaia=gaia,allow_prediction=allow_prediction,labels_path=labels_path,bodies=bodies)
    elif gaia or allow_prediction:raise ValueError("astronomy options require catalog/model")
    overlay_geometry=geometry
    if tiled is not None:
        preview,overlay_geometry=resize_analysis(image,2_000_000)
        sx,sy=overlay_geometry["scale_x"],overlay_geometry["scale_y"]
        def preview_xy(p):return [(p[0]+.5)/sx-.5,(p[1]+.5)/sy-.5]
        display_points=[dict(p,x=preview_xy((p["x"],p["y"]))[0],y=preview_xy((p["x"],p["y"]))[1]) for p in rows]
        display_lines=[dict(s,axis_endpoints_xy=[preview_xy(p) for p in s["axis_endpoints_xy"]]) for s in streaks["candidates"]]
        overlay=render(preview,display_points,display_lines)
    else:overlay=render(image,rows,streaks["candidates"])
    ok,data=cv2.imencode(".png",overlay)
    if not ok:raise OSError("overlay encoding failed")
    png=data.tobytes()
    context=None
    if snapshot is not None:
        cfg=validate(snapshot["config"])
        context=dict(profile_id=snapshot["profile_id"],revision=snapshot["revision"],config_sha256=digest_json(cfg))
    root=Path(destination)
    root.mkdir(parents=True,exist_ok=False)
    with (root/"overlay.png").open("xb") as f:f.write(png)
    sky_overlay=None
    if astronomy is not None:
        from .overlay import render_overlay
        ok,encoded=cv2.imencode(".png",render_overlay(image,astronomy))
        if not ok:raise OSError("sky overlay encode failed")
        payload=encoded.tobytes()
        with (root/"sky-overlay.png").open("xb") as f:f.write(payload)
        sky_overlay=dict(file="sky-overlay.png",sha256=sha256(payload).hexdigest(),bytes=len(payload))
    named_overlay=None
    if astronomy is not None and astronomy.get('named_predictions') is not None:
        from .sky_labels import render_named
        named,diagnostics=render_named(image,astronomy['named_predictions'])
        ok,encoded=cv2.imencode('.png',named)
        if not ok:raise OSError('named overlay encoding failed')
        payload=encoded.tobytes()
        with (root/'named-overlay.png').open('xb') as f:f.write(payload)
        named_overlay=dict(file='named-overlay.png',bytes=len(payload),sha256=sha256(payload).hexdigest(),**diagnostics)
    report=dict(format_version=1,input_kind="STILL_PHOTO",source=meta,profile_context=context,
                utc=time,time_status="CALLER_SUPPLIED_UNVERIFIED" if time else "NOT_ESTABLISHED",
                point_sources=rows,point_extraction=points,linear_features=streaks,
                analysis_geometry=geometry,tiled_analysis=tiled,overlay_geometry=overlay_geometry,
                parameters=dict(point_delta=point_delta,line_delta=line_delta,analysis_max_pixels=analysis_max_pixels,tile_size=tile_size,stitch=stitch),
                overlay=dict(file="overlay.png",sha256=sha256(png).hexdigest(),bytes=len(png)),
                astronomy=astronomy,sky_overlay=sky_overlay,named_overlay=named_overlay,wcs_coordinates=wcs_coordinates,
                motion="NOT_ESTABLISHED",meteor_classification="NOT_ESTABLISHED",
                shower_membership="NOT_ESTABLISHED",calibration_state="NOT_ESTABLISHED",
                scientific_validity="NOT_ESTABLISHED")
    write_json(root/"photo-report.json",report)
    return report

def verify_photo(directory,source=None):
    from .verify import _json,_regular
    from hashlib import file_digest
    root=Path(directory)
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe photo output root")
        r=_json(root/"photo-report.json")
        if r["input_kind"]!="STILL_PHOTO" or r["format_version"]!=1 or r["overlay"]["file"]!="overlay.png":raise ValueError("invalid photo report")
        p=_regular(root/"overlay.png")
        if p.stat().st_size!=r["overlay"]["bytes"]:raise ValueError("overlay size mismatch")
        with p.open("rb") as f:digest=file_digest(f,"sha256").hexdigest()
        if digest!=r["overlay"]["sha256"]:raise ValueError("overlay hash mismatch")
        sky=r.get("sky_overlay")
        if sky is not None:
            if sky["file"]!="sky-overlay.png":raise ValueError("invalid sky overlay path")
            p=_regular(root/"sky-overlay.png")
            with p.open("rb") as f:digest=file_digest(f,"sha256").hexdigest()
            if p.stat().st_size!=sky["bytes"] or digest!=sky["sha256"]:raise ValueError("sky overlay mismatch")
        named=r.get('named_overlay')
        if named is not None:
            if named['file']!='named-overlay.png':raise ValueError('invalid named overlay path')
            p=_regular(root/'named-overlay.png')
            with p.open('rb') as f:digest=file_digest(f,'sha256').hexdigest()
            if p.stat().st_size!=named['bytes'] or digest!=named['sha256']:raise ValueError('named overlay mismatch')
        if source is not None:
            p=Path(source)
            if p.stat().st_size!=r["source"]["encoded_bytes"]:raise ValueError("source size mismatch")
            with p.open("rb") as f:digest=file_digest(f,"sha256").hexdigest()
            if digest!=r["source"]["sha256"]:raise ValueError("source hash mismatch")
        return dict(status="CONSISTENT",source_checked=source is not None,scientific_validity="NOT_ESTABLISHED")
    except (OSError,ValueError,KeyError,TypeError) as e:return dict(status="INCONSISTENT",error=str(e),scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("--utc");p.add_argument("--black",type=float);p.add_argument("--white",type=float)
    p.add_argument("--analysis-max-pixels",type=int,help="opt-in resize for 8-bit photos; source cap 48 MP")
    p.add_argument("--tile-size",type=int,help="native tiled pixel-only extraction (256–2048)")
    p.add_argument("--stitch-lines",action="store_true",help="join connected core foreground across tile seams")
    p.add_argument("--point-delta",type=float,default=8.);p.add_argument("--line-delta",type=float,default=12.)
    p.add_argument("--db",type=Path);p.add_argument("--profile");p.add_argument("--revision",type=int)
    for name in ("catalog","manifest","model"):p.add_argument("--"+name,type=Path)
    p.add_argument("--labels",type=Path,help="local catalog-bound names and constellation segments")
    p.add_argument("--bodies",nargs="+",choices=("sun","moon","mercury","venus","mars","jupiter","saturn","uranus","neptune"),default=[])
    p.add_argument("--gaia-dr3",action="store_true");p.add_argument("--allow-iers-prediction",action="store_true")
    p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    try:
        if a.verify:
            r=verify_photo(a.destination,a.source)
            print(json.dumps(r,indent=2));return 0 if r["status"]=="CONSISTENT" else 2
        from .observe import profile_snapshot
        r=analyze_photo(a.source,a.destination,utc=a.utc,black=a.black,white=a.white,point_delta=a.point_delta,line_delta=a.line_delta,
                        snapshot=profile_snapshot(a.db,a.profile,a.revision) if a.profile else None,
                        catalog_path=a.catalog,manifest_path=a.manifest,model_path=a.model,gaia=a.gaia_dr3,allow_prediction=a.allow_iers_prediction,analysis_max_pixels=a.analysis_max_pixels,tile_size=a.tile_size,stitch=a.stitch_lines,labels_path=a.labels,bodies=a.bodies)
        print(json.dumps(dict(points=len(r["point_sources"]),linear_features=len(r["linear_features"]["candidates"]),scientific_validity=r["scientific_validity"])))
        return 0
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:p.exit(1,f"Photo operation failed: {e}\n")

if __name__=="__main__":raise SystemExit(main())
