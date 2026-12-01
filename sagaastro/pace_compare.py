"""Compare explicit queue/encoder policies; no auto-tuning or hardware claims."""
from .paced_replay import paced_replay
from .events import write_json

POLICIES=(
    dict(name="serial_baseline",queue_capacity=4,archive_queue_capacity=2,encode_workers=1),
    dict(name="parallel_only",queue_capacity=4,archive_queue_capacity=2,encode_workers=3),
    dict(name="buffered_parallel",queue_capacity=8,archive_queue_capacity=4,encode_workers=3),
)

def compare_paced(*,width=1920,height=1080,fps=30,seconds=10,repeats=2,patterns=("sparse","dense")):
    if type(repeats) is not int or not 1<=repeats<=3 or type(seconds) is not int or not 1<=seconds<=30:
        raise ValueError("comparison budget exceeded")
    if not patterns or len(patterns)>3 or len(set(patterns))!=len(patterns) or any(p not in ("sparse","dense","quiet") for p in patterns):
        raise ValueError("invalid patterns")
    rows=[]
    for pattern in patterns:
        for repeat in range(repeats):
            order=POLICIES if repeat%2==0 else POLICIES[::-1]
            for policy in order:
                args={k:v for k,v in policy.items() if k!="name"}
                report=paced_replay(width=width,height=height,fps=fps,seconds=seconds,pattern=pattern,**args)
                rows.append(dict(policy=policy["name"],repeat=repeat,**report))
    summary=[]
    for pattern in patterns:
        for policy in POLICIES:
            trials=[r for r in rows if r["policy"]==policy["name"] and r["pattern"]==pattern]
            rss=[r["resources"]["sampled_peak_rss_bytes"] for r in trials if r["resources"]["sampled_peak_rss_bytes"] is not None]
            summary.append(dict(pattern=pattern,policy=policy["name"],trials=len(trials),
                passed_trials=sum(r["paced_trial_gate"]=="PASS" for r in trials),
                total_drops=sum(r["queue_dropped_frames"] for r in trials),
                worst_capture_residence_ms=max((r["capture"]["queue_metrics"]["max_residence_ms"] or 0) for r in trials),
                worst_archive_residence_ms=max((r["archive"]["queue_metrics"]["max_residence_ms"] or 0) for r in trials),
                sampled_peak_rss_bytes=max(rss) if rss else None,
                min_processed_fps=min(r["processed_fps"] for r in trials),
                post_parallel_batches=sum(r.get("archive",{}).get("post_parallel_batches",0) for r in trials),
                shared_image_bytes=sum(r.get("archive",{}).get("shared_image_bytes",0) for r in trials),
                archive_copy_bytes=sum(r.get("archive",{}).get("archive_copy_bytes",0) for r in trials)))
    return dict(format_version=1,scope="SAME_RUNNER_SEQUENTIAL_PACED_SYNTHETIC_TRIALS",
                summary=summary,trials=rows,policy_selection="NOT_AUTOMATIC",
                stable_hardware_30fps="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width",type=int,default=1920);p.add_argument("--height",type=int,default=1080)
    p.add_argument("--fps",type=int,default=30);p.add_argument("--seconds",type=int,default=10)
    p.add_argument("--repeats",type=int,default=2);p.add_argument("--patterns",nargs="+",default=["sparse","dense"])
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    r=compare_paced(width=a.width,height=a.height,fps=a.fps,seconds=a.seconds,repeats=a.repeats,patterns=a.patterns)
    if a.output:write_json(a.output,r)
    # Keep logs concise while preserving every trial in artifact.
    print(json.dumps({k:v for k,v in r.items() if k!="trials"},indent=2,allow_nan=False))

if __name__=="__main__":main()
