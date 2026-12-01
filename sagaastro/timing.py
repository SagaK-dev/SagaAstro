"""Host clock diagnostics only; never infer sensor exposure UTC."""
from datetime import datetime
from math import isfinite

class TimingMonitor:
    def __init__(self,tolerance_s=.25):
        if not isfinite(tolerance_s) or tolerance_s<=0: raise ValueError("invalid tolerance")
        self.tolerance=tolerance_s
        self.previous=None
    def sample(self,frame):
        try:
            utc=datetime.fromisoformat(frame.arrival_utc)
            if utc.utcoffset() is None: raise ValueError("naive timestamp")
            wall=utc.timestamp()
        except (ValueError,TypeError,OverflowError,OSError):
            wall=None
        prior=self.previous
        self.previous=(wall,frame.arrival_monotonic_ns,frame.media_position_ms,frame.generation)
        status="HOST_CLOCK_UNVERIFIED"
        delta=None
        media_status="UNKNOWN"
        if wall is None: status="INVALID_HOST_UTC"
        if prior is not None and prior[3]==frame.generation:
            if frame.arrival_monotonic_ns<=prior[1]:
                status="NONMONOTONIC_HOST_CLOCK"
            elif wall is not None and prior[0] is not None:
                delta=(wall-prior[0])-(frame.arrival_monotonic_ns-prior[1])/1e9
                if abs(delta)>self.tolerance: status="HOST_CLOCK_STEP_SUSPECTED"
            if frame.media_position_ms is not None and prior[2] is not None:
                media_status=("ADVANCING_UNVERIFIED" if frame.media_position_ms>prior[2]
                              else "REPEATED_OR_REVERSED")
        return dict(host_clock_status=status,wall_monotonic_delta_s=delta,
                    media_clock_status=media_status,exposure_utc=None,
                    exposure_uncertainty_s=None,time_sync="NOT_ESTABLISHED")
