"""Bounded asynchronous PNG archive, with explicit backpressure and failure."""
from queue import Full,Empty
from .queue_metrics import MeasuredQueue
from threading import Thread, Event
from time import monotonic,perf_counter
from .events import EvidenceFrame

class ArchiveWorker:
    def __init__(self,recorder,encoder,*,capacity=2,timeout=30,max_frame_bytes=32*1024*1024):
        if type(capacity) is not int or not 1<=capacity<=16 or not 0<timeout<=120:
            raise ValueError("invalid archive queue limits")
        if type(max_frame_bytes) is not int or not 0<max_frame_bytes<=64*1024*1024:
            raise ValueError("invalid archive frame byte limit")
        self.recorder,self.encoder=recorder,encoder
        self.queue=MeasuredQueue(capacity)
        self.timeout,self.max_frame_bytes=timeout,max_frame_bytes
        self.done=Event()
        self.error=None
        self.submitted=self.written=0
        self.encode_seconds=self.record_seconds=self.submit_wait_seconds=0.
        self.thread=Thread(target=self._run,daemon=True,name="sagaastro-archive")
        self.closed=False
        self.copied_bytes=0
        self.shared_bytes=0
        self.max_inflight_batch=1

    def start(self):
        self.thread.start()

    def _run(self):
        try:
            pending=None
            while True:
                item=pending if pending is not None else self.queue.get()
                pending=None
                if item[0]=="finish":
                    self.recorder.finish(item[1])
                    break
                _,index,image,metadata,trigger,gap=item
                if hasattr(self.recorder,"accept_raw"):
                    start=perf_counter()
                    before=self.recorder.encode_seconds
                    batch=[item]
                    workers=getattr(self.recorder,'encode_workers',1)
                    if workers>1 and self.recorder.active is not None:
                        for _ in range(workers-1):
                            try:extra=self.queue.get_nowait()
                            except Empty:break
                            if extra[0]=='finish':pending=extra;break
                            batch.append(extra)
                    self.max_inflight_batch=max(self.max_inflight_batch,len(batch))
                    if len(batch)>1:self.recorder.accept_batch(batch)
                    else:self.recorder.accept_raw(index,image,metadata,trigger,discontinuity=gap)
                    elapsed=perf_counter()-start
                    encode_elapsed=self.recorder.encode_seconds-before
                    self.encode_seconds+=encode_elapsed
                    self.record_seconds+=max(0.,elapsed-encode_elapsed)
                else:
                    start=perf_counter()
                    png=self.encoder(image)
                    self.encode_seconds+=perf_counter()-start
                    start=perf_counter()
                    self.recorder.accept(EvidenceFrame(index,png,metadata),trigger,discontinuity=gap)
                    self.record_seconds+=perf_counter()-start
                self.written+=len(batch) if hasattr(self.recorder,'accept_raw') else 1
        except Exception as error:
            self.error=error
            try: self.recorder.finish("ARCHIVE_ERROR")
            except Exception: pass
        finally:
            try:
                close=getattr(self.recorder,'close',None)
                if close is not None:close()
            except Exception as error:
                if self.error is None:self.error=error
            finally:self.done.set()

    def _put(self,item):
        deadline=monotonic()+self.timeout
        while True:
            if self.done.is_set():
                raise RuntimeError("archive worker stopped") from self.error
            remaining=deadline-monotonic()
            if remaining<=0: raise TimeoutError("archive queue backpressure timeout")
            try:
                self.queue.put(item,timeout=min(.05,remaining))
                return
            except Full: pass

    def submit(self,index,image,metadata,trigger,*,discontinuity=False,_owned_readonly=False):
        if self.closed: raise RuntimeError("archive closed")
        if not 0<image.nbytes<=self.max_frame_bytes:
            raise ValueError("archive frame exceeds byte limit")
        # Ownership copy; producer and preview cannot mutate archived input.
        if _owned_readonly:
            if image.flags.writeable or not image.flags.owndata:raise ValueError('expected owned readonly image')
            owned=image;self.shared_bytes+=image.nbytes
        else:
            owned=image.copy();self.copied_bytes+=owned.nbytes
        item=("frame",index,owned,dict(metadata),trigger,discontinuity)
        start=perf_counter()
        self._put(item)
        self.submit_wait_seconds+=perf_counter()-start
        self.submitted+=1

    def finish(self,reason):
        if self.closed: raise RuntimeError("archive already closed")
        self.closed=True
        self._put(("finish",reason))
        self.thread.join(self.timeout)
        if self.thread.is_alive(): raise TimeoutError("archive worker did not stop")
        if self.error is not None: raise RuntimeError("archive worker failed") from self.error
        if self.submitted!=self.written: raise RuntimeError("archive count mismatch")

    def stats(self):
        if not self.done.is_set() or self.error is not None:
            raise RuntimeError("archive stats not final")
        base=self.recorder.stats()
        base.setdefault("archive_policy","EAGER_PNG_V1")
        base.setdefault("encoded_frames",self.written)
        return dict(base,submitted_frames=self.submitted,
                    written_frames=self.written,archive_queue_drops=0,
                    encode_seconds=self.encode_seconds,record_seconds=self.record_seconds,
                    submit_queue_wait_seconds=self.submit_wait_seconds,archive_copy_bytes=self.copied_bytes,shared_image_bytes=self.shared_bytes,max_inflight_batch=self.max_inflight_batch,queue_metrics=self.queue.metrics())
