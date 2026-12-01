"""Same-runner paired detector measurements with exact output comparison."""
import argparse,json,subprocess,sys
from pathlib import Path
from statistics import median
from .events import write_json

def equivalence(width,height,frames):
    import numpy as np
    from .detection import TransientDetector
    rng=np.random.default_rng(42)
    base=rng.integers(0,15,size=(height,width),dtype=np.uint8)
    ref=TransientDetector(engine="reference")
    opt=TransientDetector()
    for i in range(frames+5):
        image=base.copy()
        if i>=5:
            x=(i-5)%(width-20);image[height//2,x:x+15]=200
        if ref.process(image)!=opt.process(image):
            raise ValueError(f"detector result mismatch at frame {i}")
    return frames+5

def _rss():
    try:
        import resource,platform
        value=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(value if platform.system()=="Darwin" else value*1024)
    except (ImportError,AttributeError):return None

def _child(width,height,frames,engine):
    from .benchmark import benchmark
    r=benchmark(width=width,height=height,frames=frames,engine=engine,profile=True)
    r["peak_process_rss_bytes"]=_rss()
    r["rss_scope"]="WHOLE_BENCHMARK_CHILD_PROCESS_HIGH_WATER_MARK"
    return r

def compare(width=1920,height=1080,frames=12,repeats=3):
    if type(repeats) is not int or not 1<=repeats<=5:raise ValueError("invalid repeats")
    if any(type(v) is not int for v in (width,height,frames)) or not 32<=width<=1920 or not 32<=height<=1080 or not 1<=frames<=60:
        raise ValueError("invalid dimensions/frame count")
    # Keep large equivalence arrays out of the parent; fork/exec high-water
    # RSS can otherwise inherit the parent high-water mark on Linux.
    check=subprocess.run([sys.executable,"-m","sagaastro.perf_compare","--check-only",
        "--width",str(width),"--height",str(height),"--frames",str(frames)],
        capture_output=True,text=True,check=True,timeout=180)
    checked=json.loads(check.stdout)["equal_detection_records"]
    results={"reference":[],"optimized":[]}
    for i in range(repeats):
        # Alternate order to reduce systematic warmup/thermal bias.
        order=("reference","optimized") if i%2==0 else ("optimized","reference")
        for engine in order:
            cmd=[sys.executable,"-m","sagaastro.perf_compare","--child",engine,
                 "--width",str(width),"--height",str(height),"--frames",str(frames)]
            run=subprocess.run(cmd,capture_output=True,text=True,check=True,timeout=180)
            results[engine].append(json.loads(run.stdout))
    summary={}
    for key,rows in results.items():
        summary[key]={k:median(r[k] for r in rows) for k in ("detector_fps","median_ms","p95_ms","history_bytes")}
        rss=[r["peak_process_rss_bytes"] for r in rows if r["peak_process_rss_bytes"] is not None]
        summary[key]["peak_process_rss_bytes_median"]=median(rss) if rss else None
    return dict(format_version=1,source="SYNTHETIC_SAME_RUNNER",width=width,height=height,
                frames_per_repeat=frames,repeats=repeats,equal_detection_records=checked,
                summary=summary,runs=results,
                speedup=summary["optimized"]["detector_fps"]/summary["reference"]["detector_fps"],
                optimized_detector_30fps=(summary["optimized"]["detector_fps"]>=30),
                full_pipeline_30fps="NOT_RUN",scientific_validity="NOT_ESTABLISHED")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width",type=int,default=1920);p.add_argument("--height",type=int,default=1080)
    p.add_argument("--frames",type=int,default=12);p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--output",type=Path);p.add_argument("--child",choices=("reference","optimized"))
    p.add_argument("--check-only",action="store_true")
    a=p.parse_args()
    if a.check_only:
        print(json.dumps({"equal_detection_records":equivalence(a.width,a.height,a.frames)}));return
    r=_child(a.width,a.height,a.frames,a.child) if a.child else compare(a.width,a.height,a.frames,a.repeats)
    if a.output:write_json(a.output,r)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__":main()
