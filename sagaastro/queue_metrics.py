"""Bounded FIFO with exact high-water and aggregate residence measurements."""
from queue import Queue
from time import perf_counter_ns

class MeasuredQueue(Queue):
    def __init__(self,maxsize):
        super().__init__(maxsize)
        self.high_water=0
        self.put_count=self.get_count=0
        self.total_residence_ns=self.max_residence_ns=0
        # Fixed buckets: 1, 5, 10, 20, 33.333, 50, 100, 250, 1000 ms.
        self.edges=(1,5,10,20,33.333,50,100,250,1000)
        self.histogram=[0]*(len(self.edges)+1)

    def _put(self,item):
        super()._put((perf_counter_ns(),item))
        self.put_count+=1
        self.high_water=max(self.high_water,self._qsize())

    def _get(self):
        timestamp,item=super()._get()
        elapsed=max(0,perf_counter_ns()-timestamp)
        self.get_count+=1
        self.total_residence_ns+=elapsed
        self.max_residence_ns=max(self.max_residence_ns,elapsed)
        ms=elapsed/1e6
        idx=next((i for i,edge in enumerate(self.edges) if ms<=edge),len(self.edges))
        self.histogram[idx]+=1
        return item

    def metrics(self):
        with self.mutex:
            return dict(capacity=self.maxsize,high_water=self.high_water,
                        put_count=self.put_count,get_count=self.get_count,
                        remaining=self._qsize(),
                        mean_residence_ms=self.total_residence_ns/1e6/self.get_count if self.get_count else None,
                        max_residence_ms=self.max_residence_ns/1e6 if self.get_count else None,
                        residence_bucket_upper_ms=[*self.edges,None],
                        residence_bucket_counts=list(self.histogram),
                        scope="HOST_FIFO_ONLY_NOT_SENSOR_LATENCY")
