"""Paired paced synthetic trials with and without local dashboard transport."""
from .paced_replay import paced_replay
from .events import write_json

def compare_dashboard(*,seconds=5,repeats=2):
    if type(seconds) is not int or not 2<=seconds<=15 or type(repeats) is not int or not 1<=repeats<=3:raise ValueError("dashboard comparison budget")
    trials=[]
    for i in range(repeats):
        for enabled in ((False,True) if i%2==0 else (True,False)):
            r=paced_replay(width=1920,height=1080,fps=30,seconds=seconds,pattern="sparse",
                archive_policy="deferred",queue_capacity=8,archive_queue_capacity=4,encode_workers=3,cv_threads=1,dashboard=enabled)
            if enabled:
                p=r["dashboard_preview"]
                if not p["worker_stopped"] or p["errors"] or p["offered"]!=r["processed_frames"] or p["offered"]!=p["published"]+p["replaced"]:
                    raise RuntimeError("preview accounting failed")
            trials.append(dict(repeat=i,dashboard_enabled=enabled,**r))
    return dict(format_version=1,scope="SAME_RUNNER_PAIRED_PACED_SYNTHETIC_NOT_CAMERA_OR_GUI_DRAW",
        trials=trials,real_hardware="NOT_RUN",scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seconds",type=int,default=5);p.add_argument("--repeats",type=int,default=2);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();r=compare_dashboard(seconds=a.seconds,repeats=a.repeats);write_json(a.output,r)
    for t in r["trials"]:
        print(json.dumps({k:t[k] for k in ("repeat","dashboard_enabled","processed_frames","queue_dropped_frames","processed_fps","source_late_over_period","paced_trial_gate","dashboard_preview")}))
if __name__=="__main__":main()
