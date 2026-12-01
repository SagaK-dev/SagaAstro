"""Exact decoded presentation timestamps, never sensor exposure time."""
from fractions import Fraction
from math import isfinite

def timestamp(pts,time_base):
    if pts is None or time_base is None:return None
    if type(pts) is not int or abs(pts)>=2**63:raise ValueError("invalid presentation timestamp")
    f=Fraction(time_base)
    if not 0<f.numerator<2**31 or not 0<f.denominator<2**31:raise ValueError("invalid PTS time base")
    return dict(pts=pts,time_base_num=f.numerator,time_base_den=f.denominator)

def exact_time(value):
    if value is None:return None
    if not isinstance(value,dict) or set(value)!={"pts","time_base_num","time_base_den"} or any(type(v) is not int for v in value.values()):
        raise ValueError("invalid PTS record")
    if abs(value["pts"])>=2**63 or not 0<value["time_base_num"]<2**31 or not 0<value["time_base_den"]<2**31:
        raise ValueError("invalid PTS bounds")
    return Fraction(value["pts"]*value["time_base_num"],value["time_base_den"])

def milliseconds(value):
    t=exact_time(value)
    return float(t*1000) if t is not None and t>=0 else None

class PresentationMonitor:
    def __init__(self):
        self.frames=self.missing=self.repeated=self.reversed=self.positive=0
        self.previous=self.first=self.last=self.min_step=self.max_step=None
    def sample(self,value):
        t=exact_time(value);self.frames+=1
        if t is None:self.missing+=1;self.previous=None;return
        if self.first is None:self.first=t
        self.last=t
        if self.previous is not None:
            d=t-self.previous
            if d==0:self.repeated+=1
            elif d<0:self.reversed+=1
            else:
                self.positive+=1
                self.min_step=d if self.min_step is None else min(self.min_step,d)
                self.max_step=d if self.max_step is None else max(self.max_step,d)
        self.previous=t
    def report(self):
        def rational(t):return [t.numerator,t.denominator] if t is not None else None
        status=("NO_FRAMES" if not self.frames else "MISSING_OR_NONMONOTONIC" if self.missing or self.repeated or self.reversed else
            "INSUFFICIENT_INTERVALS" if self.positive<2 else "VARIABLE_PTS_INTERVALS" if self.min_step!=self.max_step else "UNIFORM_PTS_INTERVALS")
        return dict(status=status,frames=self.frames,missing=self.missing,repeated=self.repeated,reversed=self.reversed,
            positive_intervals=self.positive,first_seconds=rational(self.first),last_seconds=rational(self.last),
            min_interval_seconds=rational(self.min_step),max_interval_seconds=rational(self.max_step),
            exposure_time="NOT_ESTABLISHED",frame_rate_classification="PTS_INTERVAL_DIAGNOSTIC_ONLY")

class PyAVCapture:
    """Single local video stream; software BGR conversion, no display rotation."""
    def __init__(self,source):
        import av
        from .video_input import video_path
        self.av=av;self.index=0;self.closed=False
        self.handle=av.open(str(video_path(source)),mode="r")
        try:
            streams=self.handle.streams.video
            if len(streams)!=1:raise ValueError("PTS decoder requires exactly one video stream")
            self.stream=streams[0]
            self.iterator=iter(self.handle.decode(self.stream))
        except BaseException:
            self.close();raise
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):
        if not self.closed:self.closed=True;self.handle.close()
    def reported_properties(self):
        s=self.stream;rate=float(s.average_rate) if s.average_rate else None
        return dict(width_px=s.width,height_px=s.height,fps=rate if rate and isfinite(rate) and rate>0 else None,
            frame_count=s.frames if s.frames>0 else None,nominal_duration_s=None,
            source="PYAV_STREAM_METADATA_UNVERIFIED",decoder="pyav",pyav_version=self.av.__version__,
            libraries={k:list(v) for k,v in self.av.library_versions.items()},
            stream_index=s.index,codec=s.codec_context.name,rotation="NOT_APPLIED",color_conversion="BGR24_DECODER")
    def read(self):
        from .capture import Frame
        from datetime import datetime,timezone
        from time import monotonic_ns
        if self.closed:raise RuntimeError("capture closed")
        try:f=next(self.iterator)
        except StopIteration:return None
        except self.av.error.FFmpegError as e:raise OSError("recorded decode failed") from e
        if not 1<=f.width*f.height<=8_294_400:raise ValueError("PTS frame exceeds pixel budget")
        # Do not silently convert HDR/high bit depth to ordinary 8-bit.
        if f.format.name not in ("yuv420p","yuvj420p","yuv422p","yuvj422p","yuv444p","yuvj444p","nv12","rgb24","bgr24","gray"):
            raise ValueError("unsupported decoded format for PTS analysis: "+f.format.name)
        ts=timestamp(f.pts,f.time_base)
        image=f.to_ndarray(format="bgr24")
        r=Frame(self.index,image,datetime.now(timezone.utc).isoformat(),monotonic_ns(),milliseconds(ts),
            timing_status="DECODED_PTS_NOT_EXPOSURE" if ts is not None else "PTS_MISSING",
            source_frame_index=self.index,presentation_timestamp=ts)
        self.index+=1
        return r

def capture_for(source,decoder="opencv"):
    if decoder=="pyav":return PyAVCapture(source)
    if decoder!="opencv":raise ValueError("invalid decoder")
    from .capture import LocalCapture
    return LocalCapture(source)
