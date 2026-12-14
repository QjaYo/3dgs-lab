"""Light-space ray marching through a static 3D Gaussian extinction field."""
import math

import torch
import torch.nn.functional as F

from .asset import SUPPORT, Splats
from .geometry import look_at


def deposit(volume, point, mass):
    """Trilinear splat. Coordinates are in voxel indices, ordered xyz."""
    n = volume.shape[-1]
    ijk = point.floor().long()
    x, y, z = (point - ijk).unbind(1)
    index = ijk[:, 0] + n * (ijk[:, 1] + n * ijk[:, 2])
    for dz, wz in enumerate((1 - z, z)):
        for dy, wy in enumerate((1 - y, y)):
            start = index + n * (dy + n * dz)
            value = mass * wz * wy
            volume.view(-1).scatter_add_(0, start, value * (1 - x))
            volume.view(-1).scatter_add_(0, start + 1, value * x)


class DensityGrid:
    """Cache one extinction volume. Integrate it afresh for each light position."""
    @torch.no_grad()
    def __init__(self, frame: Splats, resolution=384):
        if resolution < 8:
            raise ValueError('Grid resolution must be at least 8')
        p = self.p = frame.centers
        sig = frame.scales
        basis = frame.axes * sig[:, :, None]
        bounds = SUPPORT * basis.norm(dim=1)
        lo = (p - bounds).amin(0)
        hi = (p + bounds).amax(0)
        dx = (hi - lo) / (resolution - 3)
        if (dx <= 0).any():
            raise ValueError('The density grid needs nonzero extent along each axis')
        self.center = (hi + lo) / 2
        self.half = dx * ((resolution - 1) / 2)
        self.radius = SUPPORT * sig.amax(1)
        self.volume = p.new_zeros((1, 1, resolution, resolution, resolution))

        # Total extinction mass inside the truncated 3.35 sigma
        # ellipsoid. Allocate more samples to splats spanning many voxels.
        retained = (math.erf(SUPPORT / math.sqrt(2)) -
                    math.sqrt(2 / math.pi) * SUPPORT * math.exp(-.5 * SUPPORT**2))
        tau = frame.optical_depth / sig.amin(1)
        mass = (2 * math.pi * retained / dx.prod()) * tau * sig.prod(1)
        count = (2.5 * sig / dx.mean()).clamp_min(1).prod(1).mul(4).ceil().clamp_max(4096)
        engine = torch.quasirandom.SobolEngine(3, scramble=True, seed=42)
        normal = math.sqrt(2) * torch.erfinv(2 * engine.draw(4096) - 1)
        normal = normal[normal.norm(dim=1) <= SUPPORT][:2048].to(p)
        sample = torch.stack([normal, -normal], dim=1).reshape(-1, 3)
        previous = 0
        for n in (4, 16, 64, 256, 1024, 4096):
            use = torch.nonzero((count > previous) & (count <= n)).flatten()
            previous = n
            for ids in use.split(2**21 // n):
                if len(ids) == 0:
                    continue
                loc = sample[:n] @ basis[ids] + p[ids, None]
                coords = (loc.reshape(-1, 3) - lo) / dx + 1
                weights = (mass[ids] / n).repeat_interleave(n)
                deposit(self.volume, coords, weights)
        expected = mass.sum()
        self.mass_error = float((self.volume.sum() - expected).abs() / expected.clamp_min(1e-12))

    @torch.no_grad()
    def trace_segments(self, lamp, steps=192):
        """March finite lamp-to-center segments in all directions, including behind the lamp."""
        origin = (lamp - self.center) / self.half
        t = (torch.arange(steps, device=self.p.device) + .5) / steps
        output = self.p.new_empty(len(self.p))
        for points, result in zip(self.p.split(65536), output.split(65536)):
            delta = points - lamp
            ray = delta / self.half
            # Clip to both the segment and the box. A parallel axis imposes
            # no constraint inside the slab and rejects the ray outside it.
            parallel = ray == 0
            inv = torch.where(parallel, 1., ray).reciprocal()
            a, b = (-1 - origin) * inv, (1 - origin) * inv
            entry = torch.minimum(a, b).masked_fill(parallel, -torch.inf).amax(1).clamp(0, 1)
            exit = torch.maximum(a, b).masked_fill(parallel, torch.inf).amin(1).clamp(0, 1)
            length = (exit - entry).clamp_min(0)
            length.masked_fill_((parallel & (origin.abs() > 1)).any(1), 0)
            start = origin + entry[:, None] * ray
            samples = t[:, None] * (ray * length[:, None])[:, None, :]
            samples.add_(start[:, None, :])
            rho = F.grid_sample(self.volume, samples[None, None], align_corners=True)
            depth = rho.view(len(points), steps).mean(1) * length * delta.norm(dim=1)
            result.copy_((-depth).exp())
        return output[:, None]

    @torch.no_grad()
    def trace(self, lamp, target, resolution=256):
        """Trace perspective rays. Sample cumulative optical depth at splat centers."""
        rotation = look_at(lamp, target)[:3, :3]
        pp = (self.p - lamp) @ rotation.T
        z = pp[:, 2]
        if z.min() <= 0:
            raise ValueError("Place the lamp outside the asset or use trace_segments for interior lights")
        slopes = pp[:, :2] / z[:, None]
        lo, hi = slopes.amin(0), slopes.amax(0)
        mid, half = (hi + lo) * .5, ((hi - lo) * .51).clamp_min(.005)
        near = (z - self.radius).amin().clamp_min(0)
        far = (z + self.radius).amax()
        t = torch.linspace(-1., 1., resolution, device=pp.device)
        x, y = (mid[None] + t[:, None] * half[None]).unbind(1)
        yy, xx = torch.meshgrid(y, x, indexing='ij')
        rays = torch.stack((xx, yy, torch.ones_like(xx)), -1) @ rotation
        dz = (far - near) / (resolution - 1)
        depths = torch.linspace(0., 1., resolution, device=pp.device) * (far - near) + near
        samples = depths[:, None, None, None] * (rays / self.half)
        samples.add_((lamp - self.center) / self.half)
        rho = F.grid_sample(self.volume, samples[None], align_corners=True)
        tau = (rho.cumsum(2) - .5 * rho) * (dz * rays.norm(dim=-1))
        lookup = torch.cat([(slopes - mid) / half, (2 * (z - near) / (far - near) - 1)[:, None]], 1)
        depth = F.grid_sample(tau, lookup.view(1, 1, 1, -1, 3), align_corners=True)
        return (-depth).exp().reshape(-1, 1)
