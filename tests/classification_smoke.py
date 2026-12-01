"""Generated video end-to-end classification and complete label evaluation."""
import tempfile,json,hashlib,time,tkinter as tk
from pathlib import Path
from unittest.mock import patch
from sagaastro.observe import observe
from sagaastro.candidate_classification import classify_session,write_classification
from sagaastro.classification_evaluation import evaluate
from sagaastro.history_gui import HistoryWindow
from sagaastro.events import write_json

def main():
    import numpy as np,cv2
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);sessions=root/"sessions";sessions.mkdir();source=root/"fixture.avi"
        w=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),10,(160,96))
        assert w.isOpened()
        try:
            for i in range(20):
                a=np.zeros((96,160,3),np.uint8)
                if 6<=i<=10:
                    x=10+24*(i-6);a[40:43,x:x+20]=230
                w.write(a)
        finally:w.release()
        s=sessions/"test";observe(source,s,decoder="pyav",archive_policy="deferred")
        before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (s/"session.json",s/"summary.json",s/"analysis.jsonl")}
        r=classify_session(s)
        assert r["track_count"]==1,r
        assert r["counts"]["METEOR_CANDIDATE"]==1,r
        assert r["tracks"][0]["evidence"]["pts_span_s"]==.4,r
        track=r["tracks"][0]
        assert track["observations_with_saved_png"]==5 and track["archive_coverage"]=="ALL_OBSERVATIONS",track
        assert len(track["overlapping_event_ids"])==1,track
        assert f"events/{track['overlapping_event_ids'][0]}/manifest.json" in r["input_sha256"]
        report=root/"classification.json";write_classification(s,report)
        assert json.loads(report.read_text())==r
        from sagaastro.classification_review import create_template
        blank=root/"blank.json";template=create_template(s,report,blank,dataset_id="fixture",label_source="reviewer")
        assert template["reviewed_all_tracks"] is False and template["labels"]==[dict(track_id=track["track_id"],label=None)]
        try:evaluate(s,report,blank)
        except ValueError:pass
        else:raise AssertionError("blank template accepted")
        labels=root/"labels.json";obj=dict(format_version=1,classification_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
            input_sha256=r["input_sha256"],dataset_id="generated-morphology-fixture",label_source="synthetic construction; not actual meteor",
            reviewed_all_tracks=True,labels=[dict(track_id=r["tracks"][0]["track_id"],label="METEOR_CANDIDATE")])
        write_json(labels,obj)
        e=evaluate(s,report,labels);assert e["metrics"]["agreement_all_known"]==1.
        # The same source with a default decoder does not license time-based classification.
        op=sessions/"opencv";observe(source,op,archive_policy="deferred")
        assert classify_session(op)["counts"]["UNKNOWN"]==1
        gui=root/"gui.json";window=tk.Tk();window.withdraw()
        try:
            win=HistoryWindow(window,sessions)
            def poll():
                deadline=time.monotonic()+30
                while win.pending and time.monotonic()<deadline:window.update();time.sleep(.03)
                assert not win.pending,win.status.get()
            poll()
            index=next(i for i,row in enumerate(win.rows) if row["name"]=="test")
            win.table.selection_set(str(index))
            with patch("sagaastro.history_gui.filedialog.asksaveasfilename",return_value=str(gui)):win.classify_selected()
            poll();assert json.loads(gui.read_text())==r
            assert "METEOR_CANDIDATE" in win.details.get("1.0","end")
            win.destroy()
        finally:window.destroy()
        assert before=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (s/"session.json",s/"summary.json",s/"analysis.jsonl")}
        obj["labels"]=[];labels.write_text(json.dumps(obj))
        try:evaluate(s,report,labels)
        except ValueError:pass
        else:raise AssertionError("incomplete coverage accepted")
        bad=json.loads(report.read_text());bad["counts"]["METEOR_CANDIDATE"]=0;report.write_text(json.dumps(bad))
        try:evaluate(s,report,labels)
        except ValueError:pass
        else:raise AssertionError("altered report accepted")
        write_json(Path("classification-smoke-report.json"),dict(status="PASS",fixture="GENERATED_NOT_REAL_METEOR",classification=r,evaluation=e,
            default_decoder="UNKNOWN",session_unchanged=True,gui_export="PASS",incomplete_labels_rejected=True,altered_report_rejected=True))
    print("CLASSIFICATION_GUI_SMOKE_PASS")
if __name__=="__main__":main()
