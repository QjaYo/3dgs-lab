"""Point-light poses and rectangular diffuse emitters in render coordinates."""
from dataclasses import dataclass
import math

import torch
from torch import Tensor

from .asset import Splats
from .geometry import orbit
from .shadows import DensityGrid


@dataclass(frozen=True)
class PointLight:
    longitude: float = 0.
    latitude: float = 35.
    radius: float = 2.4
    intensity: float = 4.
    ambient: float = .03

    def position(self, target: Tensor, *, object_yaw: float = 0.) -> Tensor:
        if self.radius <= 0 or not -90 <= self.latitude <= 90:
            raise ValueError("Use a positive radius and latitude in [-90, 90]")
        return target + orbit(self.longitude - object_yaw, self.latitude, self.radius, device=target.device)


@dataclass(frozen=True)
class Panel:
    center: tuple[float, float, float]
    width: float
    depth: float
    yaw: float = 0.

    def samples(self, like: Tensor) -> Tensor:
        """Eight equal-area patch centers, plus their areas. Facing -Y."""
        if self.width <= 0 or self.depth <= 0:
            raise ValueError("Panel dimensions must be positive")
        a = math.radians(self.yaw)
        u = like.new_tensor([math.cos(a), 0, -math.sin(a)]) * self.width
        v = like.new_tensor([math.sin(a), 0, math.cos(a)]) * self.depth
        points = [like.new_tensor(self.center) + ((i + .5)/4 - .5)*u + ((j + .5)/2 - .5)*v
                  for i in range(4) for j in range(2)]
        area = like.new_full((8, 1), self.width * self.depth / 8.)
        return torch.cat((torch.stack(points), area), 1)


class Ceiling:
    """Reuse visibility while switching individual panels in a static scene."""
    @torch.no_grad()
    def __init__(self, frame: Splats, grid: DensityGrid, panels: list[Panel],
                 *, bias: float = 0., intensity: float = 8., ambient: float = .05):
        if not 1 <= len(panels) <= 16:
            raise ValueError("Expected 1 to 16 panels")
        if bias < 0:
            raise ValueError("Shadow bias must be nonnegative")
        self.frame = frame
        self.intensity, self.ambient = intensity, ambient
        self.nodes = torch.cat([p.samples(frame.centers) for p in panels])
        self.enabled = (1 << len(panels)) - 1
        # Only shift the shadow-ray origin. A scan may contain a diffuser.
        shift = frame.centers.new_tensor([0., -bias, 0.])
        shadows = torch.empty((len(self.nodes), len(frame.centers)),
                              dtype=torch.uint8, device=frame.centers.device)
        for dest, node in zip(shadows, self.nodes):
            dest.copy_((255 * grid.trace_segments(node[:3] + shift).flatten()).round())
        self.visibility = shadows.T.contiguous()
        # No implicit guessing of which input splats represent emitting fixtures.
        self.material = torch.cat((frame.albedo, torch.zeros_like(frame.peak[:, None])), 1)
