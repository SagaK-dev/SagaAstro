"""Known-landmark similarity alignment and bounded signed image difference.

Not blind registration, photometric calibration, or moving-object identity.
"""
from pathlib import Path
from math import isfinite
from hashlib import sha256
from .events import write_json
from .photo_input import load_photo
from .verify import strict_json

def fit_similarity(training,holdout,reference_shape,moving_shape,*,max_rms_px=1.,max_error_px=2.):
    import numpy as np
    if not 4<=len(training)<=1000 or not 3<=len(holdout)<=1000:
        raise ValueError("4–1000 training and 3–1000 withheld landmarks required")
    if not all(isfinite(v) and v>0 for v in (max_rms_px,max_error_px)):raise ValueError("invalid residual gates")
    def prepare(rows):
        src=[];dst=[]
        for row in rows:
            if not isinstance(row,dict) or set(row)!={"reference_xy","moving_xy"}:raise ValueError("invalid landmark")
            for key,shape,output in (("reference_xy",reference_shape,dst),("moving_xy",moving_shape,src)):
                point=row[key]
                if not isinstance(point,(list,tuple)) or len(point)!=2 or any(type(v) not in (int,float) or not isfinite(v) for v in point) or not 0<=point[0]<shape[1] or not 0<=point[1]<shape[0]:
                    raise ValueError("landmark outside raster")
                output.append(tuple(point))
        if len(set(src))!=len(src) or len(set(dst))!=len(dst):raise ValueError("duplicate landmarks")
        x,y=np.asarray(src,float),np.asarray(dst,float)
        for z in (x,y):
            s=np.linalg.svd(z-z.mean(axis=0),compute_uv=False)
            if s[-1]<2 or s[-1]/s[0]<.05:raise ValueError("insufficient two-dimensional landmark coverage")
        return x,y,set(src),set(dst)
    x,y,sk,dk=prepare(training);hx,hy,hsk,hdk=prepare(holdout)
    if sk&hsk or dk&hdk:raise ValueError("training/holdout landmark overlap")
    u=x[:,0]+1j*x[:,1];v=y[:,0]+1j*y[:,1]
    centered=u-u.mean()
    coefficient=np.vdot(centered,v-v.mean())/np.vdot(centered,centered)
    translation=v.mean()-coefficient*u.mean()
    scale=float(abs(coefficient))
    if not .5<=scale<=2:raise ValueError("similarity scale outside bounds")
    matrix=np.array([[coefficient.real,-coefficient.imag,translation.real],
                     [coefficient.imag,coefficient.real,translation.imag]])
    def metrics(a,b):
        e=np.linalg.norm(a@matrix[:,:2].T+matrix[:,2]-b,axis=1)
        return dict(count=len(e),rms_px=float(np.sqrt(np.mean(e**2))),max_px=float(e.max()))
    tr,ho=metrics(x,y),metrics(hx,hy)
    return dict(matrix_moving_to_reference=matrix.tolist(),scale=scale,
                rotation_deg=float(np.degrees(np.angle(coefficient))),training=tr,holdout=ho,
                diagnostic="WITHHELD_RESIDUAL_GATE_PASS" if ho["rms_px"]<=max_rms_px and ho["max_px"]<=max_error_px else "WITHHELD_RESIDUAL_GATE_FAIL",
                thresholds=dict(rms_px=max_rms_px,max_px=max_error_px),
                method="KNOWN_LANDMARK_SIMILARITY",independent_validation="NOT_RUN")

def difference(reference,moving,matrix,*,min_delta=12.,sigma=6.,max_candidates=200):
    import cv2,numpy as np
    if not all(isfinite(v) and v>0 for v in (min_delta,sigma)) or type(max_candidates) is not int or not 1<=max_candidates<=1000:
        raise ValueError("invalid difference parameters")
    def gray(a):
        if a.dtype!=np.uint8 or a.ndim not in (2,3) or a.shape[0]*a.shape[1]>16_000_000:raise ValueError("invalid image")
        return cv2.cvtColor(a,cv2.COLOR_BGR2GRAY) if a.ndim==3 else a
    ref,mov=gray(reference),gray(moving)
    h,w=ref.shape
    m=np.asarray(matrix,dtype=float)
    if m.shape!=(2,3) or not np.isfinite(m).all():raise ValueError("invalid transform")
    aligned=cv2.warpAffine(mov,m,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
    # Erode valid region to exclude interpolation against out-of-frame pixels.
    coverage=cv2.warpAffine(np.ones(mov.shape,np.uint8),m,(w,h),flags=cv2.INTER_NEAREST)
    coverage=cv2.erode(coverage,np.ones((3,3),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0).astype(bool)
    fraction=float(coverage.mean())
    if fraction<.5:raise ValueError("insufficient valid overlap")
    residual=aligned.astype(np.float32)-ref.astype(np.float32)
    values=residual[coverage]
    offset=float(np.median(values))
    residual-=offset
    mad=float(np.median(np.abs(residual[coverage])))
    threshold=max(min_delta,sigma*1.4826*mad)
    pos=coverage&(residual>=threshold);neg=coverage&(residual<=-threshold)
    result=dict(overlap_fraction=fraction,background_offset_adu=offset,threshold_adu=threshold,
                photometric_model="GLOBAL_ADDITIVE_OFFSET_ONLY",candidates=[],truncated=False,
                status="SIGNED_DIFFERENCE_CANDIDATES",motion="NOT_ESTABLISHED")
    if float((pos|neg).sum()/coverage.sum())>.2:
        result["status"]="GLOBAL_CHANGE_UNRESOLVED"
    else:
        for sign,mask in (("BRIGHTER_IN_MOVING",pos),("DARKER_IN_MOVING",neg)):
            count,labels,stats,centers=cv2.connectedComponentsWithStats(mask.astype(np.uint8),connectivity=8)
            if count>50000:
                result.update(status="COMPONENT_LIMIT_UNRESOLVED",candidates=[])
                break
            for i in range(1,count):
                x,y,bw,bh,area=map(int,stats[i])
                if area<3:continue
                result["candidates"].append(dict(sign=sign,reference_xy=centers[i].tolist(),bbox_xywh=[x,y,bw,bh],
                    area_px=area,classification="UNKNOWN_IMAGE_CHANGE"))
        result["candidates"].sort(key=lambda r:(-r["area_px"],r["sign"],*r["reference_xy"]))
        result["truncated"]=len(result["candidates"])>max_candidates
        result["candidates"]=result["candidates"][:max_candidates]
    positive=np.rint(np.clip(residual,0,255)).astype(np.uint8);positive[~coverage]=0
    negative=np.rint(np.clip(-residual,0,255)).astype(np.uint8);negative[~coverage]=0
    return result,aligned,positive,negative,coverage.astype(np.uint8)*255

def compare_photos(reference,moving,landmark_file,destination,*,auto_method='translation'):
    if auto_method not in ('translation','similarity') or (landmark_file is not None and auto_method!='translation'):
        raise ValueError('invalid automatic method')
    import cv2
    a,am=load_photo(reference);b,bm=load_photo(moving)
    association=None
    if landmark_file is None:
        import json
        from .photo_auto import auto_landmarks
        if auto_method=='similarity':
            from .photo_similarity import similarity_landmarks
            obj,association=similarity_landmarks(a,b)
        else:obj,association=auto_landmarks(a,b)
        raw=json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    else:
        with Path(landmark_file).open('rb') as f:raw=f.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError('landmarks too large')
        obj=strict_json(raw)
    if not isinstance(obj,dict) or set(obj)!={'training','holdout'}:raise ValueError('invalid landmarks envelope')
    if am["sha256"]==bm["sha256"]:raise ValueError("identical source files")
    if am["pixel_frame"]!="ENCODED_RASTER_UNROTATED" or bm["pixel_frame"]!="ENCODED_RASTER_UNROTATED":
        raise ValueError("registration currently requires ordinary unrotated raster photos")
    fit=fit_similarity(obj["training"],obj["holdout"],a.shape,b.shape)
    if fit["diagnostic"]!="WITHHELD_RESIDUAL_GATE_PASS":raise ValueError("withheld alignment residual gate failed")
    result,aligned,pos,neg,mask=difference(a,b,fit["matrix_moving_to_reference"])
    root=Path(destination);root.mkdir(parents=True,exist_ok=False)
    payloads={}
    if association is not None:
        with (root/"landmarks.json").open("xb") as f:f.write(raw)
        payloads["landmarks.json"]=dict(sha256=sha256(raw).hexdigest(),bytes=len(raw))
    for name,image in (("aligned.png",aligned),("positive.png",pos),("negative.png",neg),("overlap.png",mask)):
        ok,encoded=cv2.imencode(".png",image)
        if not ok:raise OSError("PNG encoding failed")
        payload=encoded.tobytes()
        with (root/name).open("xb") as f:f.write(payload)
        payloads[name]=dict(sha256=sha256(payload).hexdigest(),bytes=len(payload))
    report=dict(format_version=1,input_kind="PHOTO_PAIR",reference=am,moving=bm,
                landmarks_sha256=sha256(raw).hexdigest(),association=association,registration=fit,difference=result,
                outputs=payloads,scientific_validity="NOT_ESTABLISHED",motion="NOT_ESTABLISHED",
                exposure_interval=None)
    write_json(root/"pair-report.json",report)
    return report

def verify_pair(directory,reference=None,moving=None):
    from .verify import _json,_regular
    from hashlib import file_digest
    root=Path(directory)
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe pair root")
        r=_json(root/"pair-report.json")
        if r["format_version"]!=1 or r["input_kind"]!="PHOTO_PAIR":raise ValueError("invalid pair report")
        expected={"aligned.png","positive.png","negative.png","overlap.png"}
        if r.get("association") is not None:expected.add("landmarks.json")
        if set(r["outputs"])!=expected:raise ValueError("pair output set mismatch")
        def check(path,size,digest):
            path=_regular(Path(path))
            if path.stat().st_size!=size:raise ValueError("file size mismatch: "+path.name)
            with path.open("rb") as f:actual=file_digest(f,"sha256").hexdigest()
            if actual!=digest:raise ValueError("file hash mismatch: "+path.name)
        for name,meta in r["outputs"].items():check(root/name,meta["bytes"],meta["sha256"])
        for path,key in ((reference,"reference"),(moving,"moving")):
            if path is not None:check(path,r[key]["encoded_bytes"],r[key]["sha256"])
        return dict(status="CONSISTENT",reference_checked=reference is not None,moving_checked=moving is not None,
                    scientific_validity="NOT_ESTABLISHED")
    except (OSError,ValueError,TypeError,KeyError) as e:return dict(status="INCONSISTENT",error=str(e))

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path);p.add_argument("moving",type=Path)
    p.add_argument("landmarks",type=Path,nargs="?");p.add_argument("destination",type=Path)
    p.add_argument("--auto",action="store_true");p.add_argument("--auto-method",choices=("translation","similarity"),default="translation");p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    try:
        if a.verify:
            r=verify_pair(a.destination,a.reference,a.moving);print(json.dumps(r,indent=2))
            return 0 if r["status"]=="CONSISTENT" else 2
        if a.auto==(a.landmarks is not None):raise ValueError("choose explicit landmarks or --auto")
        r=compare_photos(a.reference,a.moving,a.landmarks,a.destination,auto_method=a.auto_method)
        print(json.dumps(dict(registration=r["registration"],difference=r["difference"]),indent=2))
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:p.exit(1,f"Photo pair failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
