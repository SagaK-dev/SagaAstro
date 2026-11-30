"""Experimental pixel-only positive-transient extraction, not classification."""
from collections import deque
from dataclasses import dataclass
from math import isfinite
from time import perf_counter
from .robust_stats import background,median_mad

DETECTOR_ALGORITHM = 'EXACT_UINT8_HISTOGRAM_V1'

@dataclass(frozen=True)
class Blob:
    x: float
    y: float
    pixels: int
    length_px: float
    linearity: float | None
    peak_difference: float
    axis_endpoints_xy: tuple | None = None

@dataclass(frozen=True)
class Detection:
    status: str
    blobs: tuple
    threshold: float | None = None
    foreground_fraction: float | None = None

class TransientDetector:
    def __init__(self, history=5, min_delta=15.0, sigma=6.0,
                 min_pixels=3, global_fraction=0.25, *, engine='optimized', profile=False):
        if type(history) is not int or not 3 <= history <= 31:
            raise ValueError("history must be 3–31")
        if type(min_pixels) is not int or min_pixels < 1:
            raise ValueError("min_pixels must be positive")
        if any(not isfinite(v) or v <= 0 for v in (min_delta, sigma, global_fraction)) or global_fraction > 1:
            raise ValueError("invalid detector thresholds")
        import numpy as np
        import cv2
        if engine not in ('optimized','reference'):
            raise ValueError('unknown detector engine')
        self.engine,self.profile=engine,profile
        self.stage_seconds={}
        self.np, self.cv = np, cv2
        self.history = deque(maxlen=history)
        self.min_delta, self.sigma = min_delta, sigma
        self.min_pixels, self.global_fraction = min_pixels, global_fraction

    def process(self, image):
        np, cv = self.np, self.cv
        self.stage_seconds={}
        tick=perf_counter() if self.profile else 0
        def stage(name):
            nonlocal tick
            if self.profile:
                now=perf_counter(); self.stage_seconds[name]=now-tick;tick=now
        if image.dtype != np.uint8:
            raise ValueError("experimental detector accepts 8-bit decoded frames only")
        converted=False
        if image.ndim == 3 and image.shape[2] == 3:
            image = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
            converted=True
        if image.ndim != 2 or not image.size:
            raise ValueError("expected nonempty grayscale or BGR image")
        gray = image.astype(np.float32) if self.engine=='reference' else (image if converted else image.copy())
        stage('grayscale_copy')
        if self.history and self.history[0].shape != gray.shape:
            self.history.clear()
        if len(self.history) < self.history.maxlen:
            self.history.append(gray)
            return Detection("WARMUP", ())
        bg = (np.median(np.stack(self.history),axis=0) if self.engine=='reference'
              else background(self.history,cv,np))
        stage('background')
        difference = gray-bg
        stage('difference')
        if self.engine=='reference':
            median=float(np.median(difference))
            mad=float(np.median(np.abs(difference-median)))
        else:
            median,mad=median_mad(difference,cv,np)
        stage('median_mad')
        threshold = max(self.min_delta, median + self.sigma*1.4826*mad)
        mask = difference >= threshold
        fraction = float(mask.mean())
        self.history.append(gray)
        stage('mask')
        if fraction >= self.global_fraction:
            # Keep diagnostic state instead of claiming no meteor occurred.
            return Detection("GLOBAL_CHANGE_UNRESOLVED", (), threshold, fraction)
        if self.engine=='optimized' and fraction==0:
            return Detection('NO_THRESHOLD_COMPONENT',(),threshold,fraction)
        count, labels, stats, centroids = cv.connectedComponentsWithStats(
            mask.astype(np.uint8), connectivity=8)
        stage('components')
        blobs = []
        for label in range(1,count):
            left, top, width, height, area = map(int,stats[label])
            if area < self.min_pixels:
                continue
            local = labels[top:top+height,left:left+width] == label
            ys, xs = np.nonzero(local)
            points = np.column_stack((xs,ys)).astype(float)
            centered = points-points.mean(axis=0)
            endpoints = None
            if area > 1:
                _, singular, axes = np.linalg.svd(centered, full_matrices=False)
                total = float(np.sum(singular**2))
                linearity = float(singular[0]**2/total) if total else None
                projected = centered @ axes[0]
                length = float(projected.max()-projected.min())
                if linearity is not None and linearity >= .8 and length > 0:
                    center=points.mean(axis=0)+np.array([left,top])
                    ends=[tuple(map(float,center+v*axes[0])) for v in (projected.min(),projected.max())]
                    endpoints=tuple(sorted(ends))
            else:
                linearity, length = None, 0.0
            x,y = map(float,centroids[label])
            peak = float(difference[top:top+height,left:left+width][local].max())
            blobs.append(Blob(x,y,area,length,linearity,peak,endpoints))
        stage('features')
        return Detection("PIXEL_CANDIDATES" if blobs else "NO_THRESHOLD_COMPONENT",
                         tuple(blobs), threshold, fraction)
