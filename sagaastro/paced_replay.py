"""Finite paced simulated camera, exercising live queue behavior without hardware."""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter,monotonic_ns,sleep
from .capture import Frame
from .resource_monitor import ResourceMonitor
from .events import write_json

def paced_replay(*,width=640,height=480,fps=30,seconds=10,archive_policy="deferred",ring_bytes=32*1024*1024,
                 queue_capacity=4,archive_queue_capacity=2,encode_workers=1,pattern="sparse",cv_threads=None,dashboard=False):
    if type(dashboard) is not bool:raise ValueError("invalid dashboard flag")
    import numpy as np
    import cv2
    if cv_threads is not None and (type(cv_threads) is not int or not 1<=cv_threads<=8):raise ValueError("invalid OpenCV thread limit")
    previous_threads=cv2.getNumThreads()
    from .observe import observe
    from .verify import verify_session
    if any(type(v) is not int for v in (width,height,fps,seconds)) or not 32<=width<=1920 or not 32<=height<=1080 or not 1<=fps<=60 or not 1<=seconds<=600:
        raise ValueError("invalid paced replay limits")
    if pattern not in ("sparse","dense","quiet"):raise ValueError("invalid fixture pattern")
    total=fps*seconds
    if total>18000:raise ValueError("paced replay frame budget exceeded")
    class Source:
        def __init__(self):
            self.index=0;self.late=0;self.max_late=0.
            rng=np.random.default_rng(42)
            self.background=rng.integers(0,15,size=(height,width,3),dtype=np.uint8)
        def __enter__(self):
            self.start=perf_counter();return self
        def __exit__(self,*args):pass
        def read(self):
            i=self.index
            if i>=total:return None
            deadline=self.start+i/fps
            wait=deadline-perf_counter()
            if wait>0:sleep(wait)
            image=self.background.copy()
            if i>=5 and ((pattern=="sparse" and i%60 in (10,11)) or (pattern=="dense" and i%10<3)):
                x=(i*4)%(width-20);image[height//2:height//2+2,x:x+15]=230
            late=max(0.,perf_counter()-deadline)
            self.max_late=max(self.max_late,late)
            if late>1/fps:self.late+=1
            self.index+=1
            return Frame(i,image,datetime.now(timezone.utc).isoformat(),monotonic_ns(),None)
    if cv_threads is not None:cv2.setNumThreads(cv_threads)
    try:
        return _run_paced(Source,width,height,fps,seconds,total,archive_policy,ring_bytes,queue_capacity,archive_queue_capacity,encode_workers,pattern,cv2.getNumThreads(),dashboard)
    finally:
        if cv_threads is not None:cv2.setNumThreads(previous_threads)

def _run_paced(Source,width,height,fps,seconds,total,archive_policy,ring_bytes,queue_capacity,archive_queue_capacity,encode_workers,pattern,effective_cv_threads,dashboard=False):
    from .observe import observe
    from .verify import verify_session
    with TemporaryDirectory() as temp:
        root=Path(temp);source=Source()
        with ResourceMonitor(root,interval=min(1.,seconds/2)) as monitor:
            t=perf_counter()
            result=observe(0,root/"session",capture_factory=lambda:source,
                           limit=total+1,pre=2,post=2,archive_policy=archive_policy,ring_bytes=ring_bytes,
                           queue_capacity=queue_capacity,archive_queue_capacity=archive_queue_capacity,encode_workers=encode_workers,progress=dashboard,dashboard=dashboard)
            elapsed=perf_counter()-t
        integrity=verify_session(root/"session")
        cap=result["capture"];count=result["processed_frames"]
        if integrity["status"]!="CONSISTENT" or cap["read_count"]!=total or cap["read_count"]!=cap["enqueued"]+cap["queue_drops"]+cap["stop_discards"] or cap["enqueued"]!=count+cap["unconsumed"] or result["archive"]["written_frames"]!=count:
            raise RuntimeError("paced replay accounting/integrity failed")
        return dict(format_version=1,source="PACED_SYNTHETIC_LIVE_QUEUE_NOT_HARDWARE",
                    width=width,height=height,nominal_fps=fps,requested_seconds=seconds,
                    source_frames=total,processed_frames=count,queue_dropped_frames=cap["queue_drops"],
                    source_late_over_period=source.late,max_source_lateness_ms=source.max_late*1000,
                    elapsed_s=elapsed,processed_fps=count/elapsed,archive_policy=archive_policy,
                    queue_capacity=queue_capacity,archive_queue_capacity=archive_queue_capacity,encode_workers=encode_workers,pattern=pattern,opencv_threads=effective_cv_threads,
                    input_accounting_complete=(count==total),paced_trial_gate=("PASS" if count==total and source.late==0 else "FAIL"),
                    capture=cap,archive=result["archive"],resources=monitor.report(),dashboard_preview=result.get("dashboard_preview"),
                    integrity=integrity["status"],no_host_queue_drops=cap["queue_drops"]==0,
                    real_camera_30fps="NOT_RUN",sensor_latency_ms=None,
                    long_duration_hardware_soak="NOT_RUN",scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width",type=int,default=640);p.add_argument("--height",type=int,default=480)
    p.add_argument("--fps",type=int,default=30);p.add_argument("--seconds",type=int,default=10)
    p.add_argument("--archive-policy",choices=("eager","deferred"),default="deferred")
    p.add_argument("--output",type=Path)
    p.add_argument("--capture-queue",type=int,default=4)
    p.add_argument("--archive-queue",type=int,default=2)
    p.add_argument("--encode-workers",type=int,default=1)
    p.add_argument("--pattern",choices=("sparse","dense","quiet"),default="sparse")
    p.add_argument("--cv-threads",type=int)
    p.add_argument("--dashboard",action="store_true")
    a=p.parse_args()
    r=paced_replay(width=a.width,height=a.height,fps=a.fps,seconds=a.seconds,archive_policy=a.archive_policy,queue_capacity=a.capture_queue,
                   archive_queue_capacity=a.archive_queue,encode_workers=a.encode_workers,pattern=a.pattern,cv_threads=a.cv_threads,dashboard=a.dashboard)
    if a.output:write_json(a.output,r)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__":main()
