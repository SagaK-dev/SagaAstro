"""Opt-in decoded-image ring: encode only frames needed for evidence.

Raw here means uncompressed decoded pixels, not sensor RAW. The worker owns
its image copy. Ring memory budget is independent of the on-disk PNG budget.
"""
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from itertools import chain,islice
from time import perf_counter
from .events import EventRecorder,EvidenceFrame

@dataclass(frozen=True)
class RawFrame:
    index:int
    image:object
    metadata:dict

class DeferredRecorder(EventRecorder):
    def __init__(self,directory,*,encoder,ring_bytes=32*1024*1024,encode_workers=1,**kwargs):
        if type(encode_workers) is not int or not 1<=encode_workers<=4:
            raise ValueError('encode_workers must be 1–4')
        self.encode_workers=encode_workers
        self.parallel_batches=0
        self.max_batch_size=0
        self._pool=None
        self.post_parallel_batches=0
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

    def close(self):
        if self._pool is not None:
            self._pool.shutdown(wait=True,cancel_futures=True)
            self._pool=None

    def _encode_ordered(self,frames):
        if self.encode_workers==1:
            for frame in frames:yield self._encode(frame)
            return
        iterator=iter(frames)
        while batch:=list(islice(iterator,self.encode_workers)):
            if len(batch)==1:
                yield self._encode(batch[0]);continue
            start=perf_counter()
            if self._pool is None:
                self._pool=ThreadPoolExecutor(max_workers=self.encode_workers,thread_name_prefix='sagaastro-png')
            payloads=list(self._pool.map(self.encoder,(f.image for f in batch)))
            self.encode_seconds+=perf_counter()-start
            self.encoded_frames+=len(batch)
            self.parallel_batches+=1
            self.max_batch_size=max(self.max_batch_size,len(batch))
            if any(not p for p in payloads):raise ValueError('empty encoded frame')
            for f,p in zip(batch,payloads):yield EvidenceFrame(f.index,p,f.metadata)

    def accept_raw(self,index,image,metadata,trigger,*,discontinuity=False,_encoded=None):
        if type(index) is not int or index<0 or (self.last_index is not None and index<=self.last_index):
            raise ValueError("invalid evidence frame index")
        if not 0<image.nbytes:raise ValueError("empty decoded frame")
        frame=RawFrame(index,image,metadata)
        discontinuity=discontinuity or (self.last_index is not None and index!=self.last_index+1)
        self.last_index=index
        if discontinuity:
            self.finish("FRAME_DISCONTINUITY")
            self.ring.clear();self.ring_size=0
        encoded=_encoded
        if trigger and self.active is None:
            if self.event_count>=self.max_events or self.saved_bytes>=self.session_bytes:
                self.suppressed+=1
            else:
                # Trigger is always first; remaining results are yielded newest-first.
                # At most workers-1 speculative encodes beyond the byte-budget boundary.
                batch=self._encode_ordered(chain((frame,),reversed(self.ring)))
                try:
                    encoded=next(batch)
                    self._begin(encoded,batch)
                finally:batch.close()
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

    def accept_batch(self,items):
        # Only batch frames guaranteed to belong to the active post-window
        # absent a disk limit. Preserve order, never cross a discontinuity.
        if not items:return
        n=0
        if self.active is not None and self.encode_workers>1:
            remaining=self.active['remaining']
            slots=self.max_event_frames-len(self.active['rows'])
            previous=self.last_index
            for _,index,image,metadata,trigger,gap in items:
                if gap or index!=previous+1 or slots<=0 or remaining<=0:break
                n+=1;slots-=1;previous=index
                remaining=self.post if trigger else remaining-1
        if n>1:
            self.post_parallel_batches+=1
            frames=[RawFrame(i,im,meta) for _,i,im,meta,_,_ in items[:n]]
            encoded=list(self._encode_ordered(frames))
            for (_,i,im,meta,trigger,gap),payload in zip(items[:n],encoded):
                self.accept_raw(i,im,meta,trigger,discontinuity=gap,_encoded=payload)
        else:n=0
        for _,i,im,meta,trigger,gap in items[n:]:
            self.accept_raw(i,im,meta,trigger,discontinuity=gap)

    def stats(self):
        result=super().stats()
        result.update(ring_png_bytes=None,ring_decoded_bytes=self.ring_size,
                      peak_ring_decoded_bytes=self.peak_ring_bytes,
                      ring_budget_bytes=self.ring_bytes,ring_byte_evictions=self.evicted_by_bytes,
                      encoded_frames=self.encoded_frames,accepted_frames=self.accepted_frames,
                      archive_policy="DEFERRED_PNG_V1",encode_seconds=self.encode_seconds,
                      encode_workers=self.encode_workers,parallel_batches=self.parallel_batches,
                      max_parallel_batch_size=self.max_batch_size,post_parallel_batches=self.post_parallel_batches)
        return result
