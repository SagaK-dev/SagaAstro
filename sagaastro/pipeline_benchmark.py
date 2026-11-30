"""Measure recorded synthetic video processing, including archive and verification."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter,process_time
from .events import write_json

def benchmark_pipeline(*,width=640,height=480,frames=30,png_compression=None,archive_policy="eager",pattern="dense"):
    import cv2,numpy as np
    from .observe import observe
    from .verify import verify_session
    from .perf_compare import _rss
    if any(type(v) is not int for v in (width,height,frames)) or not 32<=width<=1920 or not 32<=height<=1080 or width%2 or height%2 or not 8<=frames<=300:
        raise ValueError("invalid dimensions/frame count (even dimensions required)")
    if pattern not in ("dense","sparse","quiet"):raise ValueError("unknown fixture pattern")
    with TemporaryDirectory() as d:
        root=Path(d);source=root/"fixture.avi";session=root/"session"
        writer=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),30,(width,height))
        if not writer.isOpened():
            writer.release()
            raise RuntimeError("MJPG encoder unavailable")
        rng=np.random.default_rng(42)
        bg=rng.integers(0,15,size=(height,width),dtype=np.uint8)
        try:
            for i in range(frames):
                image=bg.copy()
                if i>=5 and ((pattern=="dense" and i%10<3) or (pattern=="sparse" and i%60 in (10,11))):
                    x=(i*4)%(width-20);image[height//2:height//2+2,x:x+15]=230
                writer.write(cv2.cvtColor(image,cv2.COLOR_GRAY2BGR))
        finally:writer.release()
        start=perf_counter();cpu=process_time()
        result=observe(source,session,pre=2,post=2,png_compression=png_compression,archive_policy=archive_policy)
        elapsed=perf_counter()-start;cpu=process_time()-cpu
        t=perf_counter();integrity=verify_session(session);verify_elapsed=perf_counter()-t
        if result["processed_frames"]!=frames or result["capture"]["queue_drops"]!=0 or result["archive"]["written_frames"]!=frames or integrity["status"]!="CONSISTENT":
            raise RuntimeError("recorded pipeline benchmark integrity/count failure")
        return dict(format_version=1,source="SYNTHETIC_MJPG_RECORDED_UNPACED",
                    width=width,height=height,frames=frames,input_nominal_fps=30,png_compression=png_compression,archive_policy=archive_policy,fixture_pattern=pattern,
                    stage_wall_seconds=result["stage_wall_seconds"],
                    source_bytes=source.stat().st_size,processing_elapsed_s=elapsed,
                    processed_fps=frames/elapsed,process_cpu_seconds=cpu,
                    average_cpu_core_equivalents=cpu/elapsed,peak_process_rss_bytes=_rss(),
                    rss_scope="PROCESS_HIGH_WATER_INCLUDES_FIXTURE_CREATION",
                    verify_elapsed_s=verify_elapsed,session_bytes=sum(p.stat().st_size for p in session.rglob("*") if p.is_file()),
                    capture=result["capture"],archive=result["archive"],integrity=integrity["status"],
                    recorded_throughput_30fps=frames/elapsed>=30,
                    camera_fps=None,camera_latency_ms=None,native_gui="NOT_RUN",
                    real_camera_30fps="NOT_RUN",scientific_validity="NOT_ESTABLISHED",
                    scope="REPLAY_INCLUDES_SOURCE_HASH_DECODE_DETECT_TRACK_PNG_LOG_ARCHIVE_EXCLUDES_PREVIEW")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width",type=int,default=640);p.add_argument("--height",type=int,default=480)
    p.add_argument("--frames",type=int,default=30);p.add_argument("--output",type=Path)
    p.add_argument("--png-compression",type=int,choices=range(10))
    p.add_argument("--archive-policy",choices=("eager","deferred"),default="eager")
    p.add_argument("--pattern",choices=("dense","sparse","quiet"),default="dense")
    a=p.parse_args()
    r=benchmark_pipeline(width=a.width,height=a.height,frames=a.frames,png_compression=a.png_compression,archive_policy=a.archive_policy,pattern=a.pattern)
    if a.output:write_json(a.output,r)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__":main()
