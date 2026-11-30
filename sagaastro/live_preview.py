"""Optional bounded latest-only diagnostic preview; never observation evidence."""
from pathlib import Path
from threading import Condition,Thread
from time import monotonic,monotonic_ns
from tempfile import NamedTemporaryFile
from hashlib import sha256
from math import isfinite
import base64,json,os

MAX_PACKET=1024*1024
MAX_JPEG=700*1024

def render_preview(image,blobs,assignments,night=False,sky_display=None):
    import cv2,numpy as np
    if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[2]!=3:raise ValueError("expected BGR preview")
    h,w=image.shape[:2];scale=min(1.,960/w,540/h)
    width,height=max(1,round(w*scale)),max(1,round(h*scale))
    out=cv2.resize(image,(width,height),interpolation=cv2.INTER_AREA) if (width,height)!=(w,h) else image.copy()
    def point(x,y):return (min(width-1,max(0,round((x+.5)*width/w-.5))),min(height-1,max(0,round((y+.5)*height/h-.5))))
    if sky_display is not None:
        from .live_sky import paint_sky
        paint_sky(out,sky_display,point)
    for b in blobs[:1000]:
        cv2.circle(out,point(b["x"],b["y"]),5,(0,255,255),1)
        if b.get("axis_endpoints_xy") is not None:
            a,c=b["axis_endpoints_xy"];cv2.line(out,point(*a),point(*c),(0,255,255),1)
    for a in assignments[:1000]:
        i=a["component"]
        if 0<=i<min(1000,len(blobs)):
            b=blobs[i];x,y=point(b["x"],b["y"])
            cv2.putText(out,f"T{a['track_id']}?",(x,max(12,y-4)),cv2.FONT_HERSHEY_SIMPLEX,.4,(0,255,255),1)
    cv2.putText(out,"CANDIDATES / NOT CALIBRATED",(4,14),cv2.FONT_HERSHEY_SIMPLEX,.4,(255,255,255),1)
    if night:
        gray=cv2.cvtColor(out,cv2.COLOR_BGR2GRAY)
        out=np.zeros_like(out);out[:,:,2]=gray//2
    return out

class PreviewPublisher:
    def __init__(self,root,*,interval=.25,night=False,sky=None):
        if not isfinite(interval) or not .25<=interval<=5 or type(night) is not bool:raise ValueError("invalid preview settings")
        self.sky=sky
        self.root=Path(root);self.interval=interval;self.night=night
        self.cv=Condition();self.pending=None;self.closing=False
        self.offered=self.replaced=self.published=self.errors=0
        self.process=None
        try:
            import psutil
            self.process=psutil.Process()
        except Exception:pass  # optional resource sampler must not block preview
        self.thread=Thread(target=self._run,daemon=True,name="sagaastro-preview")
        self.thread.start()
    def offer(self,image,row,telemetry):
        # Existing capture-owned read-only frame; at most one pending plus one in-flight.
        if image.flags.writeable or not image.flags.owndata:raise ValueError("preview requires owned readonly frame")
        with self.cv:
            if self.closing:return
            self.offered+=1
            if self.pending is not None:self.replaced+=1
            checked=self.sky.guard(row,image.shape) if self.sky is not None else None
            self.pending=(image,row,telemetry,checked)
            self.cv.notify()
    def _write(self,item):
        import cv2
        from shutil import disk_usage
        image,row,telemetry,checked=item
        sky_display,sky_status=self.sky.for_frame(row,image.shape,checked=checked) if self.sky is not None else (None,None)
        out=render_preview(image,row["detection"]["blobs"],row["tracking"]["assignments"],self.night,sky_display)
        ok,encoded=cv2.imencode(".jpg",out,[cv2.IMWRITE_JPEG_QUALITY,75])
        if not ok or encoded.nbytes>MAX_JPEG:raise ValueError("preview encoding budget")
        jpeg=encoded.tobytes()
        try:free=disk_usage(self.root).free
        except OSError:free=None
        rss=None
        if self.process is not None:
            try:rss=int(self.process.memory_info().rss)
            except Exception:pass
        packet=dict(format_version=1,kind="LATEST_DIAGNOSTIC_NOT_EVIDENCE",index=row["index"],source_frame_index=row["source_frame_index"],
            generation=row["generation"],arrival_utc=row["arrival_utc"],media_position_ms=row["media_position_ms"],
            timing_status=row["timing_status"],presentation_timestamp=row["presentation_timestamp"],
            candidate_count=len(row["detection"]["blobs"]),track_assignments=len(row["tracking"]["assignments"]),
            host_age_ms=max(0,monotonic_ns()-row["arrival_monotonic_ns"])/1e6,
            telemetry=telemetry,sky=sky_status,disk_free_bytes=free,process_rss_bytes=rss,width=out.shape[1],height=out.shape[0],night=self.night,
            jpeg_sha256=sha256(jpeg).hexdigest(),jpeg_base64=base64.b64encode(jpeg).decode("ascii"))
        data=json.dumps(packet,allow_nan=False,separators=(",",":")).encode()
        if len(data)>MAX_PACKET:raise ValueError("preview packet budget")
        tmp=None
        try:
            with NamedTemporaryFile(dir=self.root,prefix=".preview-",delete=False) as f:tmp=Path(f.name);f.write(data)
            os.replace(tmp,self.root/"latest-preview.json")
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
    def _run(self):
        next_time=0.
        while True:
            with self.cv:
                while self.pending is None and not self.closing:self.cv.wait()
                if self.pending is None and self.closing:return
                delay=next_time-monotonic()
                if delay>0 and not self.closing:self.cv.wait(delay);continue
                item=self.pending;self.pending=None
            try:self._write(item);self.published+=1
            except Exception:self.errors+=1
            finally:del item
            next_time=monotonic()+self.interval
    def finish(self):
        with self.cv:self.closing=True;self.cv.notify_all()
        self.thread.join(5)
        return dict(offered=self.offered,replaced=self.replaced,published=self.published,errors=self.errors,
            worker_stopped=not self.thread.is_alive(),counts_final=not self.thread.is_alive(),interval_s=self.interval,night=self.night,
            sky_calculations=self.sky.calculations if self.sky is not None else None,sky_suppressed=self.sky.suppressed if self.sky is not None else None,
            scope="PREVIEW_ONLY_NOT_CAPTURE_OR_ARCHIVE_DROPS",latest_file="latest-preview.json")

def read_preview(root):
    from .verify import strict_json,_regular
    with _regular(Path(root)/"latest-preview.json").open("rb") as f:data=f.read(MAX_PACKET+1)
    if len(data)>MAX_PACKET:raise ValueError("preview packet too large")
    r=strict_json(data)
    if r["format_version"]!=1 or r["kind"]!="LATEST_DIAGNOSTIC_NOT_EVIDENCE":raise ValueError("invalid preview packet")
    for k in ("index","candidate_count","track_assignments","generation"):
        if type(r[k]) is not int or r[k]<0:raise ValueError("invalid preview count")
    if type(r["width"]) is not int or type(r["height"]) is not int or not 1<=r["width"]<=960 or not 1<=r["height"]<=540:raise ValueError("preview geometry")
    jpeg=base64.b64decode(r.pop("jpeg_base64"),validate=True)
    if len(jpeg)>MAX_JPEG or sha256(jpeg).hexdigest()!=r["jpeg_sha256"]:raise ValueError("preview JPEG mismatch")
    return r,jpeg
