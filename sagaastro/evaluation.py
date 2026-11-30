"""Event-level evaluation with explicit labeled intervals and reviewed coverage."""
from math import isfinite

def event_metrics(truth,predictions,*,reviewed_intervals,gate_iou=.3):
    """Use maximum bipartite matching on intervals (seconds, same timebase).
    Metrics apply to reviewed intervals only, not unlabeled hours.
    """
    if not isfinite(gate_iou) or not 0<gate_iou<=1: raise ValueError("invalid IoU")
    def checked(values):
        result=[]
        for v in values:
            if len(v)!=2 or any(type(x) not in (int,float) or not isfinite(x) for x in v) or not 0<=v[0]<v[1]:
                raise ValueError("invalid time interval")
            result.append(tuple(v))
        if len(result)>5000: raise ValueError("evaluation interval limit")
        return result
    coverage=sorted(checked(reviewed_intervals))
    if not coverage or any(b[0]<a[1] for a,b in zip(coverage,coverage[1:])):
        raise ValueError("reviewed coverage must be nonempty and nonoverlapping")
    merged=[]
    for a,b in coverage:
        if merged and a==merged[-1][1]: merged[-1]=(merged[-1][0],b)
        else: merged.append((a,b))
    t,p=checked(truth),checked(predictions)
    if len(t)*len(p)>1_000_000: raise ValueError("evaluation pair budget exceeded")
    for a,b in t+p:
        if not any(c<=a and b<=d for c,d in merged):
            raise ValueError("event outside fully reviewed coverage")
    def iou(a,b):
        overlap=max(0,min(a[1],b[1])-max(a[0],b[0]))
        return overlap/(max(a[1],b[1])-min(a[0],b[0]))
    graph=[]
    for a in t:
        edges=[(j,iou(a,b)) for j,b in enumerate(p)]
        graph.append([j for j,s in sorted(edges,key=lambda x:(-x[1],x[0])) if s>=gate_iou])
    # Iterative augmenting path: avoids recursion-depth failure on dense inputs.
    owners={}; assignments={}
    from collections import deque
    for i in range(len(t)):
        q=deque([i]);parents={i:None};found=None
        while q and found is None:
            cur=q.popleft()
            for j in graph[cur]:
                owner=owners.get(j)
                if owner is None: found=(cur,j);break
                if owner not in parents: parents[owner]=(cur,j);q.append(owner)
        if found is not None:
            cur,j=found
            while True:
                owners[j]=cur;assignments[cur]=j
                if parents[cur] is None: break
                cur,j=parents[cur]
    tp=len(owners);fp=len(p)-tp;fn=len(t)-tp
    hours=sum(b-a for a,b in merged)/3600
    return dict(tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
                false_positives_per_reviewed_hour=fp/hours,reviewed_hours=hours,
                matches=[dict(truth_index=i,prediction_index=j,iou=iou(t[i],p[j])) for i,j in sorted(assignments.items())],
                gate_iou=gate_iou,method="MAX_CARDINALITY_INTERVAL_IOU",
                ground_truth_quality="CALLER_SUPPLIED_NOT_VERIFIED",
                independent_evaluation="NOT_ESTABLISHED")


def main():
    import argparse,json
    from pathlib import Path
    from hashlib import sha256
    from .events import write_json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--gate-iou",type=float,default=.3)
    a=p.parse_args()
    try:
        with a.input.open("rb") as f: data=f.read(4*1024*1024+1)
        if len(data)>4*1024*1024: raise ValueError("evaluation input too large")
        obj=json.loads(data)
        keys={"dataset_id","timebase","label_source","truth","predictions","reviewed_intervals"}
        if not isinstance(obj,dict) or set(obj)!=keys: raise ValueError("invalid evaluation envelope")
        if any(not isinstance(obj[k],str) or not obj[k].strip() for k in ("dataset_id","timebase","label_source")):
            raise ValueError("dataset ID, timebase and label source required")
        result=event_metrics(obj["truth"],obj["predictions"],reviewed_intervals=obj["reviewed_intervals"],gate_iou=a.gate_iou)
        result.update(format_version=1,input_sha256=sha256(data).hexdigest(),
                      dataset_id=obj["dataset_id"],timebase=obj["timebase"],label_source=obj["label_source"])
        write_json(a.output,result)
    except (OSError,ValueError,TypeError,KeyError) as e: p.exit(1,f"Evaluation failed: {e}\n")

if __name__=="__main__": main()
