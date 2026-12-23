"""Transport schema. Safe to import in Blender, including Python 3.10."""
from dataclasses import dataclass
from math import isfinite


PROTOCOL = 1
ENGINE_REVISION = "7fdfb8c074c44d8257089f992e37cb431ed58933"
CHECKPOINT = "2026-12-05.pt"
WEIGHT_SHA256 = "2be06733c735120e89ad008b1a79e216290a3026db9b83d5cb6389e06b3c498f"

# Artist starting points in SI units. These are not measured fabric constants.
FABRICS = {
    "WOVEN": dict(density=0.20, stretch=16.0, area=32.0, bending=0.0008, friction=0.55,
                  tear_ratio=1.42, fatigue=0.32, anisotropy=0.12, propagation=0.30,
                  scatter=0.055, radius=0.00035, ladders=0.0),
    "STOCKING": dict(density=0.055, stretch=6.0, area=10.0, bending=0.000045, friction=0.38,
                     tear_ratio=1.68, fatigue=0.16, anisotropy=0.82, propagation=0.55,
                     scatter=0.06, radius=0.00013, ladders=0.75),
    "FISHNET": dict(density=0.08, stretch=9.0, area=0.0, bending=0.0, friction=0.45,
                    tear_ratio=1.65, fatigue=0.24, anisotropy=0.0, propagation=0.16,
                    scatter=0.10, radius=0.00048, ladders=0.0),
}
QUALITY = {
    # substeps per 24 fps frame, NeDO iterations per substep, damage samples per frame
    "PREVIEW": (4, 6, 1),
    "BALANCED": (7, 12, 2),
    "FINE": (12, 24, 4),
}


@dataclass(frozen=True)
class Settings:
    fabric: str = "WOVEN"
    net_source: str = "EDGES"
    knot_shear: float = 0.
    fps: float = 24.0
    frames: int = 48
    start: int = 1
    unit: float = 1.0
    substeps: int = 7
    iterations: int = 12
    checks: int = 2
    gravity: float = 9.81
    damping: float = 1.4
    self_collision: bool = False
    clearance: float = 0.002
    density: float = 0.2
    stretch: float = 16.0
    area: float = 32.0
    bending: float = 0.0008
    friction: float = 0.55
    tearing: bool = True
    tear_ratio: float = 1.42
    fatigue: float = 0.32
    anisotropy: float = 0.12
    propagation: float = 0.30
    scatter: float = 0.055
    radius: float = 0.00035
    ladders: float = 0.0
    ladder_span: float = 6.0
    seed: int = 17
    limit: int = 12
    protect_pins: bool = True
    grain: str = "V"
    refine: int = 0
    graph: bool = True
    grip: bool = False
    grip_friction: float = 0.8
    grip_strength: float = 1.0
    grip_start: int = 1
    grip_close: int = 7
    grip_release: int = 27
    grip_end: int = 31
    finger_collision: bool = False
    finger_margin: float = 0.0004
    finger_friction: float = 0.45
    swept_contact: bool = True
    microfibers: bool = False
    fiber_count: int = 4
    fiber_friction: float = 0.35
    fiber_twist: float = 24.0
    fiber_geometry: bool = False
    fiber_collision: bool = False
    fiber_iterations: int = 3
    fiber_breaks: bool = False
    fiber_variation: float = 0.16
    stitch: bool = False
    stitch_detail: int = 1
    stitch_lock: float = 0.65
    stitch_bend: float = 0.12
    rung_fibers: int = 1
    run_opening: float = 0.0

    def __post_init__(self):
        if self.fabric not in FABRICS or self.grain not in ("U", "V", "X", "Y", "Z"):
            raise ValueError("Unknown material or grain direction")
        if self.net_source not in ("EDGES", "DIAMOND"):
            raise ValueError("Unknown net source")
        for name, value in vars(self).items():
            if isinstance(value, (float, int)) and not isfinite(value):
                raise ValueError(f"Non-finite setting: {name}")
        for name, lo, hi in (
            ("rung_fibers", 1, 6),
            ("frames", 2, 100000), ("substeps", 1, 120), ("iterations", 1, 100),
            ("stitch_detail", 1, 3), ("fiber_count", 2, 8), ("fiber_iterations", 1, 16),
            ("checks", 1, 120), ("limit", 1, 4096), ("refine", 0, 2), ("seed", 0, 2**31 - 1),
        ):
            v = getattr(self, name)
            if type(v) is not int or not lo <= v <= hi:
                raise ValueError(f"Out of range: {name}")
        for name in ("fps", "unit", "density", "stretch", "clearance", "radius", "ladder_span"):
            if not getattr(self, name) > 0:
                raise ValueError(f"Expected positive {name}")
        if self.tear_ratio <= 1 or min(self.area, self.bending, self.fatigue, self.damping,
                                       self.gravity, self.friction) < 0:
            raise ValueError("Invalid cloth material")
        for name in ("anisotropy", "propagation", "scatter", "ladders", "knot_shear"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"Out of range: {name}")
        if type(self.run_opening) not in (int, float) or not 0 <= self.run_opening <= 1:
            raise ValueError("Out of range: run_opening")
        if self.propagation >= 1:
            raise ValueError("Propagation must leave positive residual strength")
        if self.stitch and not self.knit:
            raise ValueError("逐针编织仅适用于丝袜针织预设")
        if not (0.05 <= self.stitch_lock <= 2 and 0 <= self.stitch_bend <= 1):
            raise ValueError("Invalid stitch parameters")
        if self.finger_margin < 0 or not 0 <= self.finger_friction <= 2:
            raise ValueError("Invalid finger contact parameters")
        if self.fiber_breaks and not (self.tearing and self.fiber_collision):
            raise ValueError("逐股断裂需要同时启用撕裂和全空间独立碰撞")
        if not 0 <= self.fiber_variation <= .6:
            raise ValueError("Invalid microfiber strength variation")
        if self.fiber_collision and not self.microfibers:
            raise ValueError("三维分股碰撞需要启用微纤维")
        if self.microfibers and not self.yarn:
            raise ValueError("多股微纤维需要逐针编织或渔网纱线")
        if not (0 <= self.fiber_friction <= 2 and 0 <= self.fiber_twist <= 500):
            raise ValueError("Invalid microfiber parameters")
        if self.grip:
            if not (0 <= self.grip_friction <= 2 and 0 <= self.grip_strength <= 2):
                raise ValueError("抓力和摩擦必须在 0 到 2 之间")
            timing = (self.grip_start, self.grip_close, self.grip_release, self.grip_end)
            if (any(type(t) is not int for t in timing) or self.grip_close < self.grip_start
                    or (self.grip_release and not self.grip_close <= self.grip_release <= self.grip_end)):
                raise ValueError("手撕帧顺序应为开始夹持、夹紧、松开、完全放手。松开帧为 0 时保持夹紧")

    @property
    def dt(self):
        return 1.0 / (self.fps * self.substeps)

    @property
    def net(self):
        return self.fabric == "FISHNET"

    @property
    def yarn(self):
        return self.net or self.stitch

    @property
    def knit(self):
        return self.fabric == "STOCKING"

    @property
    def diamond(self):
        return self.net and self.net_source == "DIAMOND"

    @classmethod
    def preset(cls, fabric, **overrides):
        return cls(fabric=fabric, **{**FABRICS[fabric], **overrides})
