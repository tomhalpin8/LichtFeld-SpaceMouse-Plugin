"""Camera-local 6DOF integration; no dependency on the driver or host."""
from dataclasses import dataclass, replace
from math import atan2, copysign, cos, dist, exp, hypot, isfinite, radians, sin

PITCH_LIMIT = radians(89.5)


@dataclass(frozen=True)
class Settings:
    mode: str = "Orbit"
    move: float = 1.0
    turn: float = 1.0
    deadzone: float = 0.055
    dominant: bool = False
    pan: bool = True
    rotate: bool = True
    invert: tuple = (False,) * 6
    lock_roll: bool = False

    @classmethod
    def parse(cls, data):
        s = cls()
        if not isinstance(data, dict):
            return s
        def number(k, low, high):
            v = data.get(k)
            return max(low, min(high, v)) if type(v) in (float, int) and isfinite(v) else getattr(s, k)
        inv = data.get("invert")
        return replace(s, mode="Fly" if data.get("mode") == "Fly" else "Orbit",
                       move=number("move", .1, 5), turn=number("turn", .1, 5),
                       deadzone=number("deadzone", 0, .35),
                       invert=tuple(inv) if isinstance(inv, (list,tuple)) and len(inv)==6 and
                       all(type(x) is bool for x in inv) else s.invert,
                       **{k:data[k] for k in ("dominant","pan","rotate","lock_roll") if type(data.get(k)) is bool})


def shape(raw, s):
    result = []
    for i, v in enumerate(raw):
        mag = max(0., min(1., abs(v) / 350.) - s.deadzone) / (1.-s.deadzone)
        enabled = s.pan if i < 3 else s.rotate and not (i == 5 and s.lock_roll)
        sign = -v if s.invert[i] else v
        result.append(copysign(mag**1.4, sign) if enabled and isfinite(v) else 0.)
    if s.dominant:
        k = max(range(6), key=lambda i:abs(result[i]))
        result = [v if i==k else 0. for i,v in enumerate(result)]
    return tuple(result)




def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,k): return tuple(x*k for x in a)
def cross(a,b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def unit(v): return mul(v,1/hypot(*v))


def dot(a,b): return sum(x*y for x,y in zip(a,b))


def level_basis(back, up, vertical, pitch=0., yaw=0.):
    height = dot(back, vertical)
    flat = sub(back, mul(vertical,height))
    length = hypot(*flat)
    if length < 1e-6:
        # Directly above/below the pivot: recover heading from the camera right.
        flat = cross(cross(up,back),vertical)
        if hypot(*flat) < 1e-6:
            flat = (1.,0.,0.)
    flat = unit(flat)
    flat = add(mul(flat,cos(yaw)),mul(cross(vertical,flat),sin(yaw)))
    elevation = max(-PITCH_LIMIT,min(PITCH_LIMIT,atan2(height,length)-pitch))
    back = add(mul(flat,cos(elevation)),mul(vertical,sin(elevation)))
    right = unit(cross(vertical,flat))
    return back,right,cross(back,right)


def step(eye, target, up, axes, dt, s, vertical=(0.,1.,0.)):
    if not any(axes) or not all(map(isfinite, (*eye,*target,*up,*axes,dt))) or dt <= 0:
        return None
    dt = min(dt, .05)
    radius = dist(eye,target)
    if radius < 1e-5:
        return None
    back = unit(sub(eye,target))
    right = cross(up,back)
    if hypot(*right)<1e-6:
        return None
    right = unit(right)
    up = cross(back,right)
    if s.lock_roll:
        back,right,up = level_basis(back,up,vertical)
    def local(x,y,z): return add(add(mul(right,x),mul(up,y)),mul(back,z))
    # Orbit moves the object under the cap; Fly moves the eye with it.
    orbit = s.mode=="Orbit"
    sense = -1 if orbit else 1
    shift = mul(local(axes[0],axes[1],0 if orbit else axes[2]),sense*radius*s.move*dt)
    omega = local(*axes[3:])
    speed = hypot(*omega)
    if s.lock_roll:
        gain = sense*dt*s.turn*1.8/max(1.,hypot(*axes[3:5]))
        back,right,up = level_basis(back,up,vertical,axes[3]*gain,axes[4]*gain)
    elif speed:
        axis = unit(omega)
        angle = sense*dt*s.turn*1.8*min(1.,speed)
        def rot(v):
            return add(add(mul(v,cos(angle)),mul(cross(axis,v),sin(angle))),
                       mul(axis,sum(x*y for x,y in zip(v,axis))*(1-cos(angle))))
        back,up = rot(back),rot(up)
    if orbit:
        target = add(target,shift)
        radius = max(1e-4,radius*exp(-axes[2]*dt*s.move))
        eye = add(target,mul(back,radius))
    else:
        eye = add(eye,shift)
        target = sub(eye,mul(back,radius))
    return eye,target,up
