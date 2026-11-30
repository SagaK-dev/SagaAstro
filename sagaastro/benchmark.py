"""Synthetic detector benchmark. Does not measure end-to-end camera latency."""
from time import perf_counter
from statistics import median
from math import ceil
from .events import write_json

def benchmark(*,width=640,height=480,frames=30):
    import numpy as np,cv2,platform
    from .detection import TransientDetector
    if any(type(v) is not int for v in (width,height,frames)) or not 32<=width<=1920 or not 32<=height<=1080 or not 1<=frames<=300:
        raise ValueError("invalid synthetic benchmark limits")
    rng=np.random.default_rng(42)
    base=rng.integers(0,15,size=(height,width),dtype=np.uint8)
    detector=TransientDetector()
    for _ in range(5):detector.process(base)
    durations=[];components=0
    for i in range(frames):
        image=base.copy();y=height//2;x=i%(width-20)
        image[y,x:x+15]=200
        start=perf_counter()
        r=detector.process(image)
        durations.append(perf_counter()-start)
        components+=len(r.blobs)
    sorted_times=sorted(durations)
    return dict(format_version=1,source="SYNTHETIC_UINT8_GRAYSCALE",seed=42,
                width=width,height=height,frames=frames,warmup_frames=5,
                median_ms=median(durations)*1000,p95_ms=sorted_times[ceil(.95*frames)-1]*1000,
                detector_fps=frames/sum(durations),pixel_components=components,
                os=platform.platform(),cpu=platform.processor() or None,
                numpy=np.__version__,opencv=cv2.__version__,
                scope="DETECTOR_PROCESS_ONLY_EXCLUDES_CAPTURE_WRITER_RENDERING",
                camera_fps=None,end_to_end_latency_ms=None,scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width",type=int,default=640);p.add_argument("--height",type=int,default=480)
    p.add_argument("--frames",type=int,default=30);p.add_argument("--output")
    a=p.parse_args()
    r=benchmark(width=a.width,height=a.height,frames=a.frames)
    if a.output:write_json(a.output,r)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__":main()
