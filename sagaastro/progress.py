"""Local, best-effort progress and cooperative stop for a newly created session."""
from pathlib import Path
from time import perf_counter
from tempfile import NamedTemporaryFile
import json,os

class ProgressControl:
    def __init__(self,root,enabled=False):
        self.root=Path(root);self.enabled=enabled;self.last=-float("inf")
        self.errors=0

    def stop_requested(self):
        return self.enabled and (self.root/"stop.request").is_file()

    def publish(self,*,state,processed,skipped,expected,expected_basis,force=False):
        if not self.enabled:return
        now=perf_counter()
        if not force and now-self.last<.5:return
        self.last=now
        tmp=None
        try:
            with NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.root,prefix=".progress-",delete=False) as f:
                tmp=Path(f.name)
                json.dump(dict(format_version=1,state=state,processed_frames=processed,
                    skipped_source_frames=skipped,expected_frames=expected,expected_basis=expected_basis),
                    f,allow_nan=False)
            os.replace(tmp,self.root/"progress.json")
        except OSError:
            self.errors+=1
        finally:
            if tmp is not None:
                try:tmp.unlink(missing_ok=True)
                except OSError:pass

def request_stop(root):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError("session is not ready")
    try:
        with (root/"stop.request").open("x",encoding="utf-8") as f:f.write("USER_REQUEST\n")
    except FileExistsError:pass

def read_progress(root):
    from .verify import strict_json,_regular
    with _regular(Path(root)/"progress.json").open("rb") as f:data=f.read(16385)
    if len(data)>16384:raise ValueError("progress record too large")
    row=strict_json(data)
    if not isinstance(row,dict) or row.get("format_version")!=1:raise ValueError("invalid progress record")
    if row["state"] not in ("RUNNING","FINALIZING","FINISHED","ERROR"):raise ValueError("invalid progress state")
    for k in ("processed_frames","skipped_source_frames"):
        if type(row[k]) is not int or row[k]<0:raise ValueError("invalid progress count")
    n=row["expected_frames"]
    if n is not None and (type(n) is not int or n<0):raise ValueError("invalid expected count")
    return row
