"""Bounded reference-aligned grayscale mean stack; no calibrated photometry."""
from pathlib import Path
from hashlib import sha256,file_digest
from .photo_input import load_photo
from .photo_registration import fit_similarity
from .events import write_json
from .verify import _json,_regular

MAX_PIXELS=4_000_000

def stack_photos(sources,destination,*,method="similarity",normalize=False,clip_sigma=None):
    from math import isfinite
    if type(normalize) is not bool or (clip_sigma is not None and (type(clip_sigma) not in (int,float) or not isfinite(clip_sigma) or not 2<=clip_sigma<=8)):
        raise ValueError("invalid stack correction settings")
    import numpy as np,cv2
    from .photo_auto import auto_landmarks
    from .photo_similarity import similarity_landmarks
    paths=[Path(p) for p in sources]
    if not 2<=len(paths)<=16 or len({p.resolve() for p in paths})!=len(paths) or method not in ("translation","similarity"):
        raise ValueError("select 2–16 distinct photos and a valid method")
    root=Path(destination)
    if root.exists() or root.is_symlink():raise FileExistsError(root)
    def load(p):
        image,meta=load_photo(p)
        if image.shape[0]*image.shape[1]>MAX_PIXELS or meta["pixel_frame"]!="ENCODED_RASTER_UNROTATED" or meta["conversion"]["source_bits"]!=8:
            raise ValueError("stack requires ordinary 8-bit native photos <=4 MP")
        if image.ndim==3:image=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        return image,meta
    ref,meta=load(paths[0])
    h,w=ref.shape
    if clip_sigma is not None and (len(paths)<5 or len(paths)*h*w>24_000_000):
        raise ValueError("clipping needs 5–16 frames and <=24 million samples")
    acc=ref.astype(np.float32 if normalize else np.uint32);coverage=np.ones((h,w),np.uint16)
    images=[ref.astype(np.float32)] if clip_sigma is not None else None
    masks=[np.ones((h,w),bool)] if clip_sigma is not None else None
    inputs=[dict(source=meta,role="REFERENCE",registration=None,association=None)]
    hashes={meta["sha256"]}
    for path in paths[1:]:
        moving,m=load(path)
        if m["sha256"] in hashes:raise ValueError("duplicate source content")
        hashes.add(m["sha256"])
        fn=similarity_landmarks if method=="similarity" else auto_landmarks
        pairs,association=fn(ref,moving)
        fit=fit_similarity(pairs["training"],pairs["holdout"],ref.shape,moving.shape)
        if fit["diagnostic"]!="WITHHELD_RESIDUAL_GATE_PASS":raise ValueError("stack alignment gate failed")
        matrix=np.asarray(fit["matrix_moving_to_reference"],float)
        aligned=cv2.warpAffine(moving,matrix,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
        weights=cv2.warpAffine(np.ones(moving.shape,np.float32),matrix,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
        valid=weights>=1-1e-6
        overlap=float(valid.mean())
        if overlap<.5:raise ValueError("stack overlap below 50 percent")
        correction=None
        if normalize:
            from .stack_robust import normalize_aligned
            aligned,correction=normalize_aligned(ref,aligned,valid,pairs["training"],pairs["holdout"])
        if images is not None:
            images.append(aligned.astype(np.float32,copy=False));masks.append(valid)
        else:
            acc[valid]+=aligned[valid]
            coverage[valid]+=1
        inputs.append(dict(source=m,role="ALIGNED",registration=fit,association=association,
                           landmarks=pairs,overlap_fraction=overlap,normalization=correction))
        del moving,aligned,weights,valid
    rejected=None
    if images is not None:
        from .stack_robust import robust_mean
        mean,coverage,rejected=robust_mean(images,masks,sigma=clip_sigma)
    else:mean=acc/coverage
    clipped_low=int((mean<0).sum());clipped_high=int((mean>255).sum())
    mean=np.rint(np.clip(mean,0,255)).astype(np.uint8)
    root.mkdir(parents=True,exist_ok=False)
    outputs={}
    products=[("mean.png",mean),("coverage.png",coverage)]
    if rejected is not None:products.append(("rejected.png",rejected))
    for name,image in products:
        ok,encoded=cv2.imencode(".png",image)
        if not ok:raise OSError("stack encoding failed")
        payload=encoded.tobytes()
        with (root/name).open("xb") as f:f.write(payload)
        outputs[name]=dict(bytes=len(payload),sha256=sha256(payload).hexdigest())
    result=dict(format_version=1,input_kind="PHOTO_STACK",method="UNWEIGHTED_ALIGNED_GRAYSCALE_MEAN",
                association_method=method,width=w,height=h,inputs=inputs,outputs=outputs,
                coverage_min=int(coverage.min()),coverage_max=int(coverage.max()),
                full_coverage_fraction=float((coverage==len(paths)).mean()),
                exposure_normalization="RELATIVE_APERTURE_GAIN_OFFSET" if normalize else "NOT_MODELED",
                outlier_rejection="MEDIAN_MAD_MIN_5_VALID" if rejected is not None else "NOT_MODELED",
                clip_sigma=clip_sigma,rejected_samples=int(rejected.sum()) if rejected is not None else 0,
                output_clipped_low=clipped_low,output_clipped_high=clipped_high,
                photometry="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")
    write_json(root/"stack-report.json",result)
    return result

def verify_stack(directory,sources=None):
    root=Path(directory)
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe stack root")
        r=_json(root/"stack-report.json")
        if r["format_version"]!=1 or r["input_kind"]!="PHOTO_STACK"  :raise ValueError("invalid stack report")
        expected={"mean.png","coverage.png"}
        if r.get("outlier_rejection")=="MEDIAN_MAD_MIN_5_VALID":expected.add("rejected.png")
        if set(r["outputs"])!=expected:raise ValueError("stack output set mismatch")
        def check(p,meta,size_key):
            p=_regular(Path(p))
            if p.stat().st_size!=meta[size_key]:raise ValueError("size mismatch")
            with p.open("rb") as f:digest=file_digest(f,"sha256").hexdigest()
            if digest!=meta["sha256"]:raise ValueError("hash mismatch")
        for name,meta in r["outputs"].items():check(root/name,meta,"bytes")
        if sources is not None:
            if len(sources)!=len(r["inputs"]):raise ValueError("source count mismatch")
            for p,row in zip(sources,r["inputs"]):check(p,row["source"],"encoded_bytes")
        return dict(status="CONSISTENT",sources_checked=sources is not None,scientific_validity="NOT_ESTABLISHED")
    except (ValueError,OSError,TypeError,KeyError) as e:return dict(status="INCONSISTENT",error=str(e))

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources",nargs="+",type=Path);p.add_argument("--output",required=True,type=Path)
    p.add_argument("--method",choices=("translation","similarity"),default="similarity");p.add_argument("--verify",action="store_true")
    p.add_argument("--normalize",action="store_true");p.add_argument("--clip-sigma",type=float)
    a=p.parse_args()
    try:
        if a.verify:
            r=verify_stack(a.output,a.sources);print(json.dumps(r,indent=2))
            return 0 if r["status"]=="CONSISTENT" else 2
        r=stack_photos(a.sources,a.output,method=a.method,normalize=a.normalize,clip_sigma=a.clip_sigma)
        print(json.dumps({k:v for k,v in r.items() if k!="inputs"},indent=2))
    except (ValueError,OSError,TypeError,KeyError,ImportError) as e:p.exit(1,f"Stack failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
