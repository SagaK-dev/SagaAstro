"""Generate a blank, report-bound review template. Never copy predicted labels."""
from pathlib import Path
from hashlib import sha256
from .classification_evaluation import read
from .candidate_classification import classify_session
from .verify import MAX_JSON
from .events import write_json

def create_template(session,report_path,output,*,dataset_id,label_source):
    if Path(output).resolve().is_relative_to(Path(session).resolve()):raise ValueError("write review template outside session")
    for s in (dataset_id,label_source):
        if not isinstance(s,str) or not s.strip() or len(s)>256:raise ValueError("explicit dataset ID and label source required")
    raw,r=read(report_path,MAX_JSON)
    if classify_session(session)!=r:raise ValueError("classification report does not reproduce")
    # Reviewers must decide every label (including UNKNOWN) and explicitly
    # confirm full review. No machine prediction is transferred into truth.
    template=dict(format_version=1,classification_sha256=sha256(raw).hexdigest(),input_sha256=r["input_sha256"],
        dataset_id=dataset_id,label_source=label_source,reviewed_all_tracks=False,
        labels=[dict(track_id=row["track_id"],label=None) for row in r["tracks"]])
    write_json(output,template);return template

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("session","report","output"):p.add_argument(name,type=Path)
    p.add_argument("--dataset-id",required=True);p.add_argument("--label-source",required=True)
    a=p.parse_args()
    try:
        r=create_template(a.session,a.report,a.output,dataset_id=a.dataset_id,label_source=a.label_source)
        print(f"{len(r['labels'])} blank review rows; complete each and set reviewed_all_tracks=true")
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:p.exit(1,f"Review template failed: {e}\n")
if __name__=="__main__":main()
