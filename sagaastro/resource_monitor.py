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
        self.reader=reader
        if reader is None:
            try:
                import psutil
                self.reader=psutil.Process().memory_info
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
        rss=[r["rss_bytes"] for r in self.rows if r["rss_bytes"] is not None]
        last=self.rows[-1]
        return dict(samples=self.rows,omitted_samples=self.omitted,interval_s=self.interval,
                    first_rss_bytes=rss[0] if rss else None,last_rss_bytes=rss[-1] if rss else None,
                    sampled_peak_rss_bytes=max(rss) if rss else None,
                    average_cpu_core_equivalents=last["process_cpu_s"]/last["elapsed_s"] if last["elapsed_s"]>0 else None,
                    rss_status="SAMPLED_PROCESS_RSS" if rss else "UNAVAILABLE",
                    gpu_usage=None,gpu_memory_bytes=None,gpu_status="NOT_RUN",
                    sampler_error=self.error,leak_status="NOT_ESTABLISHED")
