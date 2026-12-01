"""Bounded optional local process resource samples; no GPU inference."""
from threading import Event,Thread
from time import perf_counter,process_time
from math import isfinite
from pathlib import Path
from shutil import disk_usage

class ResourceMonitor:
    def __init__(self,path,*,interval=1.,max_samples=1000,reader=None):
        if not isfinite(interval) or not .05<=interval<=60 or type(max_samples) is not int or not 2<=max_samples<=10000:
            raise ValueError("invalid resource sampling limits")
        self.path=Path(path)
        self.interval=interval;self.max_samples=max_samples
        self.rows=[];self.omitted=0;self.stop=Event();self.error=None
        self.last=None;self.first_rss=None;self.last_rss=None;self.peak_rss=None
        self.reader=reader
        if reader is None:
            try:
                import psutil
                process=psutil.Process()
                def read_memory():
                    try:return process.memory_info()
                    except psutil.Error:return None
                self.reader=read_memory
            except (ImportError,OSError):pass
        self.thread=Thread(target=self._run,daemon=True,name="sagaastro-resources")

    def _sample(self):
        wall=perf_counter()-self.start
        cpu=process_time()-self.cpu_start
        try:rss=int(self.reader().rss) if self.reader is not None else None
        except (OSError,ValueError,AttributeError):rss=None
        try:free=disk_usage(self.path).free
        except OSError:free=None
        row=dict(elapsed_s=wall,process_cpu_s=cpu,rss_bytes=rss,disk_free_bytes=free)
        self.last=row
        if rss is not None:
            if self.first_rss is None:self.first_rss=rss
            self.last_rss=rss
            self.peak_rss=rss if self.peak_rss is None else max(self.peak_rss,rss)
        if len(self.rows)<self.max_samples:self.rows.append(row)
        else:self.omitted+=1

    def _run(self):
        try:
            while not self.stop.wait(self.interval):self._sample()
        except Exception as e:self.error=str(e)

    def __enter__(self):
        self.start=perf_counter();self.cpu_start=process_time()
        self._sample();self.thread.start();return self

    def __exit__(self,*args):
        self.stop.set();self.thread.join(timeout=5)
        if self.thread.is_alive():raise RuntimeError("resource sampler did not stop")
        self._sample()

    def report(self):
        if self.thread.is_alive():raise RuntimeError("resource sampling still running")
        if self.last is None:raise RuntimeError("resource monitor not started")
        last=self.last
        return dict(samples=self.rows,omitted_samples=self.omitted,interval_s=self.interval,
                    first_rss_bytes=self.first_rss,last_rss_bytes=self.last_rss,
                    sampled_peak_rss_bytes=self.peak_rss,final_sample=last,
                    average_cpu_core_equivalents=last["process_cpu_s"]/last["elapsed_s"] if last["elapsed_s"]>0 else None,
                    rss_status="SAMPLED_PROCESS_RSS" if self.first_rss is not None else "UNAVAILABLE",
                    gpu_usage=None,gpu_memory_bytes=None,gpu_status="NOT_RUN",
                    sampler_error=self.error,leak_status="NOT_ESTABLISHED")
