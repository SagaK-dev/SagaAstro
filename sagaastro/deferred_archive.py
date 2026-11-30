"""Opt-in decoded-image ring: encode only frames needed for evidence.

Raw here means uncompressed decoded pixels, not sensor RAW. The worker owns
its image copy. Ring memory budget is independent of the on-disk PNG budget.
"""
from dataclasses import dataclass
from time import perf_counter
from .events import EventRecorder,EvidenceFrame

@dataclass(frozen=True)
class RawFrame:
    index:int
    image:object
    metadata:dict

class DeferredRecorder(EventRecorder):
    def __init__(self,directory,*,encoder,ring_bytes=32*1024*1024,**kwargs):
        super().__init__(directory,ring_bytes=ring_bytes,**kwargs)
        self.encoder=encoder
        self.encode_seconds=0.
        self.encoded_frames=0
        self.accepted_frames=0
        self.evicted_by_bytes=0
        self.peak_ring_bytes=0

    def _encode(self,frame):
        start=perf_counter()
        png=self.encoder(frame.image)
        self.encode_seconds+=perf_counter()-start
        if not png:raise ValueError("empty encoded frame")
        self.encoded_frames+=1
        return EvidenceFrame(frame.index,png,frame.metadata)

    def accept_raw(self,index,image,metadata,trigger,*,discontinuity=False):
        if type(index) is not int or index<0 or (self.last_index is not None and index<=self.last_index):
            raise ValueError("invalid evidence frame index")
        if not 0<image.nbytes:raise ValueError("empty decoded frame")
        frame=RawFrame(index,image,metadata)
        discontinuity=discontinuity or (self.last_index is not None and index!=self.last_index+1)
        self.last_index=index
        if discontinuity:
            self.finish("FRAME_DISCONTINUITY")
            self.ring.clear();self.ring_size=0
        encoded=None
        if trigger and self.active is None:
            if self.event_count>=self.max_events or self.saved_bytes>=self.session_bytes:
                self.suppressed+=1
            else:
                encoded=self._encode(frame)
                # Generator limits temporary encoded pre-roll to the frames
                # selected by the parent's trigger-first disk budget.
                self._begin(encoded,(self._encode(old) for old in reversed(self.ring)))
        if self.active is not None:
            if len(self.active["rows"])>=self.max_event_frames or self.saved_bytes>=self.session_bytes:
                self.finish("LIMIT_TRUNCATED")
            else:
                if encoded is None:encoded=self._encode(frame)
                if self._append(encoded):
                    if trigger:self.active["remaining"]=self.post
                    else:self.active["remaining"]-=1
                    if self.active["remaining"]<=0:self.finish("POST_WINDOW_FINISHED")
        # Evict before insertion. An oversize frame may still be a saved
        # trigger/post frame, but cannot enter the bounded pre-roll.
        while self.ring and len(self.ring)>=self.pre:
            self.ring_size-=self.ring.popleft().image.nbytes
        if self.pre:
            while self.ring and self.ring_size+image.nbytes>self.ring_bytes:
                self.ring_size-=self.ring.popleft().image.nbytes
                self.evicted_by_bytes+=1
            if image.nbytes<=self.ring_bytes:
                self.ring.append(frame);self.ring_size+=image.nbytes
            else:self.evicted_by_bytes+=1
        self.peak_ring_bytes=max(self.peak_ring_bytes,self.ring_size)
        self.accepted_frames+=1

    def stats(self):
        result=super().stats()
        result.update(ring_png_bytes=None,ring_decoded_bytes=self.ring_size,
                      peak_ring_decoded_bytes=self.peak_ring_bytes,
                      ring_budget_bytes=self.ring_bytes,ring_byte_evictions=self.evicted_by_bytes,
                      encoded_frames=self.encoded_frames,accepted_frames=self.accepted_frames,
                      archive_policy="DEFERRED_PNG_V1",encode_seconds=self.encode_seconds)
        return result
