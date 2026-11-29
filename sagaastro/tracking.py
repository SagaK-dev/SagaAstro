"""Conservative frame-index associations, not physical object identity."""
from dataclasses import dataclass
from math import hypot,isfinite

@dataclass
class Track:
    id:int
    start:int
    last:int
    first_x:float
    first_y:float
    x:float
    y:float
    observations:int=1
    path_px:float=0

    def summary(self,reason):
        return dict(track_id=self.id,start_frame=self.start,last_frame=self.last,
                    observations=self.observations,start_xy=[self.first_x,self.first_y],
                    end_xy=[self.x,self.y],path_px=self.path_px,
                    displacement_px=hypot(self.x-self.first_x,self.y-self.first_y),
                    closure=reason,classification="NOT_ESTABLISHED")

class Tracker:
    def __init__(self,max_step_px=40,max_gap=2,max_tracks=256):
        if not isfinite(max_step_px) or max_step_px<=0:
            raise ValueError("invalid distance gate")
        if type(max_gap) is not int or not 0<=max_gap<=30 or type(max_tracks) is not int or not 1<=max_tracks<=4096:
            raise ValueError("invalid track limits")
        self.max_step_px,self.max_gap,self.max_tracks=max_step_px,max_gap,max_tracks
        self.active={}
        self.next_id=1
        self.last_index=None

    def finish(self,reason="SESSION_ENDED"):
        rows=[t.summary(reason) for t in self.active.values()]
        self.active.clear()
        return rows

    def step(self,index,blobs,*,discontinuity=False):
        if type(index) is not int or index<0 or (self.last_index is not None and index<=self.last_index):
            raise ValueError("indices must strictly increase")
        if any(not isfinite(b.x) or not isfinite(b.y) for b in blobs):
            raise ValueError("invalid centroid")
        finished=self.finish("FRAME_DISCONTINUITY") if discontinuity else []
        self.last_index=index
        for key,t in list(self.active.items()):
            if index-t.last>self.max_gap+1:
                finished.append(self.active.pop(key).summary("GAP_EXCEEDED"))
        if len(blobs)>self.max_tracks:
            finished.extend(self.finish("COMPONENT_LIMIT"))
            return dict(assignments=[],finished=finished,unlinked_components=len(blobs),ambiguous=True)
        forward={key:[] for key in self.active}
        backward={i:[] for i in range(len(blobs))}
        for key,t in self.active.items():
            gate=self.max_step_px*(index-t.last)
            for i,b in enumerate(blobs):
                if hypot(b.x-t.x,b.y-t.y)<=gate:
                    forward[key].append(i)
                    backward[i].append(key)
        ambiguous={key for key,indices in forward.items()
                   if len(indices)>1 or any(len(backward[i])>1 for i in indices)}
        for key in sorted(ambiguous):
            finished.append(self.active.pop(key).summary("AMBIGUOUS_ASSOCIATION"))
        assignments=[]
        for i,b in enumerate(blobs):
            matches=backward[i]
            if len(matches)==1 and matches[0] in self.active and len(forward[matches[0]])==1:
                t=self.active[matches[0]]
                t.path_px+=hypot(b.x-t.x,b.y-t.y)
                t.x,t.y,t.last=b.x,b.y,index
                t.observations+=1
                assignments.append(dict(component=i,track_id=t.id,status="LINKED_HEURISTIC"))
            elif len(self.active)<self.max_tracks:
                key=self.next_id
                self.next_id+=1
                self.active[key]=Track(key,index,index,b.x,b.y,b.x,b.y)
                assignments.append(dict(component=i,track_id=key,status="NEW_AFTER_AMBIGUITY" if matches else "NEW"))
            else:
                assignments.append(dict(component=i,track_id=None,status="TRACK_LIMIT"))
        return dict(assignments=assignments,finished=finished,
                    unlinked_components=sum(a["track_id"] is None for a in assignments),ambiguous=bool(ambiguous))
