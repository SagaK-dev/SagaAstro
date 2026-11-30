"""Bounded capture producer. Device-side drops are not observable."""
from queue import Empty, Full
from .queue_metrics import MeasuredQueue
from threading import Thread, Event
from dataclasses import replace
from time import monotonic,perf_counter

class CaptureWorker:
    def __init__(self, factory, *, capacity=4, live=False, timeout=5,
                 max_frame_bytes=32*1024*1024,reconnect_attempts=0,reconnect_delay=.5,readonly_frames=False,skip_frames=0,read_limit=None,inspect_properties=False,idle_callback=None):
        self.idle_callback=idle_callback
        if type(skip_frames) is not int or skip_frames<0 or (read_limit is not None and (type(read_limit) is not int or read_limit<1)) or (live and (skip_frames or read_limit is not None)):
            raise ValueError('invalid recorded frame range')
        self.skip_frames,self.read_limit=skip_frames,read_limit
        self.skipped_frames=0
        self.inspect_properties=inspect_properties
        self.source_properties=None
        if type(readonly_frames) is not bool:raise ValueError('invalid ownership policy')
        self.readonly_frames=readonly_frames
        if type(capacity) is not int or not 1<=capacity<=32:
            raise ValueError("capacity must be 1–32")
        if not 0<timeout<=60 or type(max_frame_bytes) is not int or not 0<max_frame_bytes<=64*1024*1024:
            raise ValueError("invalid capture limits")
        if type(reconnect_attempts) is not int or not 0<=reconnect_attempts<=10 or not 0<=reconnect_delay<=5:
            raise ValueError("invalid reconnect policy")
        if reconnect_attempts and not live: raise ValueError("reconnect is live-only")
        self.reconnect_attempts,self.reconnect_delay=reconnect_attempts,reconnect_delay
        self.reconnects=self.generation=0
        self.factory,self.live,self.timeout=factory,live,timeout
        self.max_frame_bytes=max_frame_bytes
        self.queue=MeasuredQueue(capacity)
        self.stop,self.done=Event(),Event()
        self.error=None
        self.read_count=self.enqueued=self.dropped=self.stop_discards=0
        self.read_seconds=self.recorded_queue_wait_seconds=0.
        self.copied_bytes=0
        self.reason="NOT_STARTED"
        self.thread=Thread(target=self._run,daemon=True,name="sagaastro-capture")

    def _run(self):
        self.reason="RUNNING"
        try:
            while not self.stop.is_set():
                try:
                    with self.factory() as source:
                        if self.inspect_properties:self.source_properties=source.reported_properties()
                        while not self.stop.is_set():
                            if self.read_limit is not None and self.read_count>=self.read_limit:
                                self.reason='REQUESTED_RANGE_END';return
                            start=perf_counter()
                            frame=source.read()
                            self.read_seconds+=perf_counter()-start
                            if frame is None:
                                self.reason="EOF_OR_DECODE_FAILURE"
                                return
                            if self.skipped_frames<self.skip_frames:
                                self.skipped_frames+=1
                                continue
                            index=self.read_count
                            self.read_count+=1
                            if self.stop.is_set():
                                self.stop_discards+=1
                                break
                            if not 0<frame.image.nbytes<=self.max_frame_bytes:
                                raise ValueError("frame exceeds byte limit")
                            owned=frame.image.copy()
                            if self.readonly_frames:owned.setflags(write=False)
                            self.copied_bytes+=owned.nbytes
                            frame=replace(frame,index=index,image=owned,generation=self.generation)
                            if self.live:
                                try:
                                    self.queue.put_nowait(frame)
                                    self.enqueued+=1
                                except Full:
                                    self.dropped+=1
                            else:
                                start=perf_counter()
                                while not self.stop.is_set():
                                    try:
                                        self.queue.put(frame,timeout=.05)
                                        self.enqueued+=1
                                        break
                                    except Full: pass
                                else: self.stop_discards+=1
                                self.recorded_queue_wait_seconds+=perf_counter()-start
                    break
                except OSError:
                    if not self.live or self.reconnects>=self.reconnect_attempts:
                        raise
                    if self.stop.wait(self.reconnect_delay): break
                    self.reconnects+=1
                    self.generation+=1
            self.reason="STOP_REQUESTED"
        except Exception as error:
            self.error=error
            self.reason="CAPTURE_ERROR"
        finally:
            self.done.set()

    def __enter__(self):
        self.thread.start()
        return self

    def __iter__(self):
        deadline=monotonic()+self.timeout
        skipped=self.skipped_frames
        while True:
            try:
                frame=self.queue.get(timeout=.05)
            except Empty:
                if self.idle_callback is not None and self.idle_callback():return
                if self.done.is_set():
                    # Producer may have enqueued the last frame after get timed out.
                    if not self.queue.empty():
                        continue
                    if self.error is not None:
                        raise RuntimeError("capture worker failed") from self.error
                    return
                if self.skipped_frames!=skipped:
                    skipped=self.skipped_frames
                    deadline=monotonic()+self.timeout
                if monotonic()>=deadline:
                    raise TimeoutError("capture worker stalled")
                continue
            yield frame
            deadline=monotonic()+self.timeout

    def __exit__(self,exc_type,exc,tb):
        self.stop.set()
        self.thread.join(self.timeout)
        if self.thread.is_alive():
            self.reason="DRIVER_STOP_TIMEOUT"
            if exc_type is None:
                raise TimeoutError("driver did not stop")
        return False

    def stats(self):
        return dict(read_count=self.read_count,source_frames_skipped=self.skipped_frames,source_properties=self.source_properties,enqueued=self.enqueued,
                    queue_drops=self.dropped,stop_discards=self.stop_discards,
                    unconsumed=self.queue.qsize(),termination=self.reason,
                    reconnect_attempts_used=self.reconnects,read_seconds=self.read_seconds,
                    recorded_queue_wait_seconds=self.recorded_queue_wait_seconds,
                    readonly_frames=self.readonly_frames,owned_copy_bytes=self.copied_bytes,queue_metrics=self.queue.metrics(),device_dropped_frames=None,worker_stopped=not self.thread.is_alive())
