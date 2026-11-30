"""Ideal camera projections; no claim of real optical calibration."""
from dataclasses import dataclass
from math import sin,cos,atan2,hypot,radians,degrees,isfinite,pi

def _dot(a,b): return sum(x*y for x,y in zip(a,b))
def _unit(v):
    if len(v)!=3 or any(not isfinite(x) for x in v): raise ValueError("finite 3-vector required")
    n=hypot(*v)
    if n==0: raise ValueError("zero direction")
    return tuple(x/n for x in v)

@dataclass(frozen=True)
class IdealCamera:
    focal_px:float
    cx:float
    cy:float
    projection:str="pinhole"
    max_theta_deg:float=80

    def __post_init__(self):
        if any(not isfinite(x) for x in (self.focal_px,self.cx,self.cy,self.max_theta_deg)) or self.focal_px<=0:
            raise ValueError("invalid optical parameters")
        if self.projection not in {"pinhole","equidistant"}: raise ValueError("unknown projection")
        limit=90 if self.projection=="pinhole" else 180
        if not 0<self.max_theta_deg<limit: raise ValueError("invalid projection domain")

    def ray_to_pixel(self,ray):
        x,y,z=_unit(ray)
        rho=hypot(x,y)
        theta=atan2(rho,z)
        if theta>radians(self.max_theta_deg)+1e-12: return None
        if rho==0: return (self.cx,self.cy)
        radius=self.focal_px*(rho/z if self.projection=="pinhole" else theta)
        return (self.cx+radius*x/rho,self.cy+radius*y/rho)

    def pixel_to_ray(self,x,y):
        if not isfinite(x) or not isfinite(y): raise ValueError("nonfinite pixel")
        dx,dy=x-self.cx,y-self.cy
        radius=hypot(dx,dy)
        theta=atan2(radius,self.focal_px) if self.projection=="pinhole" else radius/self.focal_px
        if theta>radians(self.max_theta_deg)+1e-12: return None
        if radius==0: return (0.,0.,1.)
        return (sin(theta)*dx/radius,sin(theta)*dy/radius,cos(theta))

@dataclass(frozen=True)
class Orientation:
    """Camera x right/y down/z forward; local vector east/north/up."""
    azimuth_deg:float
    altitude_deg:float
    roll_deg:float=0

    def __post_init__(self):
        if not all(isfinite(v) for v in (self.azimuth_deg,self.altitude_deg,self.roll_deg)):
            raise ValueError("nonfinite orientation")
        if not 0<=self.azimuth_deg<360 or not -90<=self.altitude_deg<=90:
            raise ValueError("orientation outside domain")

    def basis(self):
        a,h,r=map(radians,(self.azimuth_deg,self.altitude_deg,self.roll_deg))
        forward=(cos(h)*sin(a),cos(h)*cos(a),sin(h))
        right=(cos(a),-sin(a),0.)
        down=(sin(h)*sin(a),sin(h)*cos(a),-cos(h))
        # Positive roll rotates the camera right basis toward camera down.
        x=tuple(cos(r)*u+sin(r)*v for u,v in zip(right,down))
        y=tuple(-sin(r)*u+cos(r)*v for u,v in zip(right,down))
        return x,y,forward

    def camera_to_enu(self,ray):
        v=_unit(ray)
        basis=self.basis()
        return _unit(tuple(sum(v[j]*basis[j][i] for j in range(3)) for i in range(3)))

    def enu_to_camera(self,ray):
        v=_unit(ray)
        return _unit(tuple(_dot(v,b) for b in self.basis()))

def horizontal_to_enu(az_deg,alt_deg):
    if not all(isfinite(v) for v in (az_deg,alt_deg)) or not 0<=az_deg<360 or not -90<=alt_deg<=90:
        raise ValueError("invalid horizontal direction")
    a,h=map(radians,(az_deg,alt_deg))
    return cos(h)*sin(a),cos(h)*cos(a),sin(h)

def enu_to_horizontal(ray):
    e,n,u=_unit(ray)
    rho=hypot(e,n)
    return dict(azimuth_deg=None if rho<1e-12 else degrees(atan2(e,n))%360,
                altitude_deg=degrees(atan2(u,rho)),status="IDEAL_MODEL_NOT_CALIBRATED")
