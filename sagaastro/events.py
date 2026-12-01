"""Bounded decoded-frame evidence archive. No original/sensor RAW claim."""
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json

def write_json(path,data):
    with Path(path).open("x",encoding="utf-8") as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)
        f.write("\n")

@dataclass(frozen=True)
class EvidenceFrame:
    index:int
    png:bytes
    metadata:dict

class EventRecorder:
    def __init__(self,directory,*,pre=5,post=5,ring_bytes=32*1024*1024,
                 session_bytes=512*1024*1024,max_events=100,max_event_frames=600):
        if any(type(v) is not int or not 0<=v<=300 for v in (pre,post)):
            raise ValueError("pre/post must be 0–300 frames")
        if any(type(v) is not int or v<1 for v in (ring_bytes,session_bytes,max_events,max_event_frames)):
            raise ValueError("invalid archive limit")
        if max_event_frames<pre+1:
            raise ValueError("event limit must include pre-roll and trigger")
        self.root=Path(directory)
        self.root.mkdir(parents=True,exist_ok=False)
        self.pre,self.post=pre,post
        self.ring_bytes,self.session_bytes=ring_bytes,session_bytes
        self.max_events,self.max_event_frames=max_events,max_event_frames
        self.ring=deque()
        self.ring_size=0
        self.active=None
        self.event_count=self.saved_bytes=self.suppressed=0
        self.last_index=None

    def _begin(self,frame,pre_frames=None):
        if self.event_count>=self.max_events or self.saved_bytes+len(frame.png)>self.session_bytes:
            self.suppressed+=1
            return
        path=self.root/("event-"+uuid4().hex)
        path.mkdir()
        self.event_count+=1
        self.active=dict(path=path,rows=[],trigger=frame.index,remaining=self.post,
                         pre_available=len(self.ring))
        # Reserve budget for the trigger before retaining the newest pre-roll.
        available=self.session_bytes-self.saved_bytes-len(frame.png)
        selected=[]
        for old in (reversed(self.ring) if pre_frames is None else pre_frames):
            if len(old.png)>available: break
            selected.append(old)
            available-=len(old.png)
        for old in reversed(selected):
            if not self._append(old): return

    def _append(self,frame):
        active=self.active
        if len(active["rows"])>=self.max_event_frames or self.saved_bytes+len(frame.png)>self.session_bytes:
            self.finish("LIMIT_TRUNCATED")
            return False
        name=f"frame-{frame.index:012d}.png"
        with (active["path"]/name).open("xb") as f:
            f.write(frame.png)
        self.saved_bytes+=len(frame.png)
        active["rows"].append(dict(frame=frame.index,file=name,sha256=sha256(frame.png).hexdigest(),
                                   bytes=len(frame.png),metadata=frame.metadata))
        return True

    def finish(self,reason="SESSION_ENDED"):
        if self.active is None: return
        a=self.active
        indices=[r["frame"] for r in a["rows"]]
        write_json(a["path"]/"manifest.json",dict(format_version=1,event_id=a["path"].name,
            trigger_frame=a["trigger"],classification="NOT_ESTABLISHED",
            requested_pre_frames=self.pre,requested_post_frames=self.post,
            pre_frames_available=a["pre_available"],
            pre_frames_saved=sum(i<a["trigger"] for i in indices),
            trigger_saved=a["trigger"] in indices,
            frame_gaps=sum(max(0,b-a-1) for a,b in zip(indices,indices[1:])),
            termination=reason,frames=a["rows"],decoded_images_only=True))
        self.active=None

    def accept(self,frame,trigger,*,discontinuity=False):
        if type(frame.index) is not int or frame.index<0 or (self.last_index is not None and frame.index<=self.last_index):
            raise ValueError("invalid evidence frame index")
        if not frame.png: raise ValueError("empty encoded frame")
        discontinuity=discontinuity or (self.last_index is not None and frame.index!=self.last_index+1)
        self.last_index=frame.index
        if discontinuity:
            self.finish("FRAME_DISCONTINUITY")
            self.ring.clear()
            self.ring_size=0
        if trigger and self.active is None: self._begin(frame)
        if self.active is not None and self._append(frame):
            if trigger: self.active["remaining"]=self.post
            else: self.active["remaining"]-=1
            if self.active["remaining"]<=0: self.finish("POST_WINDOW_FINISHED")
        self.ring.append(frame)
        self.ring_size+=len(frame.png)
        while self.ring and (len(self.ring)>self.pre or self.ring_size>self.ring_bytes):
            self.ring_size-=len(self.ring.popleft().png)

    def stats(self):
        return dict(events=self.event_count,png_bytes=self.saved_bytes,
                    suppressed_triggers=self.suppressed,ring_frames=len(self.ring),
                    ring_png_bytes=self.ring_size)
