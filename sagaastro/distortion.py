"""Bounded radial/tangential camera models; diagnostic, not a real calibration."""
from dataclasses import dataclass
from math import hypot,isfinite,radians,tan
from .optics import IdealCamera

@dataclass(frozen=True)
class DistortedCamera(IdealCamera):
    k1:float=0.
    k2:float=0.
    p1:float=0.
    p2:float=0.

    def __post_init__(self):
        super().__post_init__()
        if any(not isfinite(v) or abs(v)>1 for v in (self.k1,self.k2,self.p1,self.p2)):
            raise ValueError("invalid distortion coefficients")
        if self.projection=="equidistant" and (self.p1 or self.p2):
            raise ValueError("equidistant model uses radial terms only")
        # Conservative sufficient injectivity bound across circular normalized
        # domain: ||J(distortion - identity)|| < 1.
        r=self.radius_limit
        bound=3*abs(self.k1)*r*r+5*abs(self.k2)*r**4+8*(abs(self.p1)+abs(self.p2))*r
        if bound>=.95:
            raise ValueError("distortion exceeds certified inverse domain")

    @property
    def radius_limit(self):
        theta=radians(self.max_theta_deg)
        return tan(theta) if self.projection=="pinhole" else theta

    def distort(self,x,y):
        r2=x*x+y*y
        s=1+self.k1*r2+self.k2*r2*r2
        return (x*s+2*self.p1*x*y+self.p2*(r2+2*x*x),
                y*s+self.p1*(r2+2*y*y)+2*self.p2*x*y)

    def ray_to_pixel(self,ray):
        pixel=super().ray_to_pixel(ray)
        if pixel is None: return None
        x,y=(pixel[0]-self.cx)/self.focal_px,(pixel[1]-self.cy)/self.focal_px
        u,v=self.distort(x,y)
        return self.cx+self.focal_px*u,self.cy+self.focal_px*v

    def pixel_to_ray(self,x,y):
        if not isfinite(x) or not isfinite(y): raise ValueError("nonfinite pixel")
        u,v=(x-self.cx)/self.focal_px,(y-self.cy)/self.focal_px
        # Projected fixed-point iteration on the closed circular domain.
        # Projection is nonexpansive, hence the conservative bound above
        # guarantees contraction. Verify the original residual before return.
        radius=self.radius_limit
        a,b=u,v
        for _ in range(1000):
            n=hypot(a,b)
            if n>radius: a,b=a*radius/n,b*radius/n
            du,dv=self.distort(a,b)
            if hypot(du-u,dv-v)<1e-11:
                return super().pixel_to_ray(self.cx+self.focal_px*a,self.cy+self.focal_px*b)
            na,nb=u-(du-a),v-(dv-b)
            n=hypot(na,nb)
            if n>radius: na,nb=na*radius/n,nb*radius/n
            if hypot(na-a,nb-b)<1e-13: break
            a,b=na,nb
        return None
