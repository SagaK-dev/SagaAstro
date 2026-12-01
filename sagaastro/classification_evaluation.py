"""Evaluate complete caller-reviewed existing tracks, not meteor detection recall."""
from pathlib import Path
from hashlib import sha256
from .candidate_classification import classify_session,CLASSES
from .review import LABELS
from .verify import _regular,strict_json,MAX_JSON

def read(path,limit):
    with _regular(Path(path)).open("rb") as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError("evaluation input exceeds size limit")
    return raw,strict_json(raw)

def metrics(predictions,truth):
    """UNKNOWN truth is explicitly unscored, UNKNOWN prediction is abstention."""
    if set(predictions)!=set(truth):raise ValueError("complete exact track label coverage required")
    if any(v not in CLASSES for v in predictions.values()) or any(v not in LABELS for v in truth.values()):
        raise ValueError("invalid class")
    matrix={t:{p:0 for p in CLASSES} for t in LABELS}
    for i,t in truth.items():matrix[t][predictions[i]]+=1
    known=[i for i,t in truth.items() if t!="UNKNOWN"]
    decided=[i for i in known if predictions[i]!="UNKNOWN"]
    correct=sum(predictions[i]==truth[i] for i in known)
    per={}
    for c in LABELS:
        if c=="UNKNOWN":continue
        tp=sum(truth[i]==c and predictions[i]==c for i in known)
        fp=sum(truth[i]!=c and predictions[i]==c for i in known)
        fn=sum(truth[i]==c and predictions[i]!=c for i in known)
        per[c]=dict(tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp) if tp+fp else None,
            recall=tp/(tp+fn) if tp+fn else None,f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None)
    return dict(confusion=matrix,known_truth_tracks=len(known),unknown_truth_tracks=len(truth)-len(known),
        decided_known_tracks=len(decided),abstained_known_tracks=len(known)-len(decided),
        correct_known_tracks=correct,coverage=len(decided)/len(known) if known else None,
        agreement_all_known=correct/len(known) if known else None,
        agreement_when_decided=correct/len(decided) if decided else None,per_class=per,
        scope="EXISTING_TRACK_CLASS_LABEL_AGREEMENT_NOT_EVENT_DETECTION",
        event_detection_recall=None,false_positives_per_hour=None)

def evaluate(session,report_path,label_path):
    raw,r=read(report_path,MAX_JSON)
    recomputed=classify_session(session)
    if r!=recomputed:raise ValueError("classification report does not reproduce")
    lr,obj=read(label_path,1024*1024)
    keys={"format_version","classification_sha256","input_sha256","dataset_id","label_source","reviewed_all_tracks","labels"}
    if not isinstance(obj,dict) or set(obj)!=keys or type(obj["format_version"]) is not int or obj["format_version"]!=1 or obj["reviewed_all_tracks"] is not True:
        raise ValueError("explicit complete track review required")
    if obj["classification_sha256"]!=sha256(raw).hexdigest() or obj["input_sha256"]!=r["input_sha256"]:raise ValueError("label/report/session hash mismatch")
    for k in ("dataset_id","label_source"):
        if not isinstance(obj[k],str) or not obj[k].strip() or len(obj[k])>256:raise ValueError("invalid label provenance")
    if not isinstance(obj["labels"],list) or len(obj["labels"])>2000:raise ValueError("invalid labels")
    truth={}
    for row in obj["labels"]:
        if not isinstance(row,dict) or set(row)!={"track_id","label"} or type(row["track_id"]) is not int or row["track_id"]<1 or row["track_id"] in truth or row["label"] not in LABELS:
            raise ValueError("invalid or duplicate track label")
        truth[row["track_id"]]=row["label"]
    pred={row["track_id"]:row["candidate"] for row in r["tracks"]}
    return dict(format_version=1,ruleset=r["ruleset"],classification_sha256=sha256(raw).hexdigest(),
        labels_sha256=sha256(lr).hexdigest(),input_sha256=r["input_sha256"],dataset_id=obj["dataset_id"],
        label_source=obj["label_source"],metrics=metrics(pred,truth),ground_truth_quality="CALLER_SUPPLIED_NOT_VERIFIED",
        independent_evaluation="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    from .events import write_json
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("session","report","labels","output"):p.add_argument(name,type=Path)
    a=p.parse_args()
    try:
        if a.output.resolve().is_relative_to(a.session.resolve()):raise ValueError("write evaluation outside session")
        r=evaluate(a.session,a.report,a.labels);write_json(a.output,r);print(json.dumps(r["metrics"],indent=2))
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:p.exit(1,f"Classification evaluation failed: {e}\n")
if __name__=="__main__":main()
