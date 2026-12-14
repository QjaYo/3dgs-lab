"""PLY input and the geometry shared by camera projection and shadow integration."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from plyfile import PlyData
from torch import Tensor

from .geometry import orientation, principal_axes

SH0 = 0.28209479177387814
SUPPORT = 3.35


@dataclass(frozen=True)
class Splats:
    """One frame, in a common coordinate system. Row i is the same particle throughout."""
    centers: Tensor      # [N,3]
    axes: Tensor         # [N,3,3], orthonormal principal axes as rows
    scales: Tensor       # [N,3], positive standard deviations
    peak: Tensor         # [N], linear screen-space opacity before the 0.99 cap
    optical_depth: Tensor  # [N], extinction proxy for a central crossing
    albedo: Tensor       # [N,3], linear RGB approximation

    def covariance6(self) -> Tensor:
        """Upper triangular covariance in xx, xy, xz, yy, yz, zz order."""
        basis = self.axes * self.scales[:, :, None]
        cov = basis.mT @ basis
        return torch.stack((cov[:, 0, 0], cov[:, 0, 1], cov[:, 0, 2],
                            cov[:, 1, 1], cov[:, 1, 2], cov[:, 2, 2]), dim=1)

    def ellipsoids(self) -> Tensor:
        """Pack B and center for the CUDA intersection ||B (x - center)|| = SUPPORT."""
        return torch.cat((self.axes / self.scales[:, :, None], self.centers[:, :, None]), 2)


def read_ply(path: Path, *, up=(0, 1, 0), front=(0, 0, 1), device="cuda",
             normalize=True) -> Splats:
    """Read Graphdeco conventions or explicit linear opacity. Ignore higher SH bands."""
    vertices = PlyData.read(str(path))["vertex"].data
    if not len(vertices):
        raise ValueError("Empty PLY")
    names = set(vertices.dtype.names)
    weights = names & {"opacity", "opacity_linear"}
    if len(weights) != 1:
        raise ValueError("Provide exactly one of opacity (logits) or opacity_linear")

    def columns(keys):
        missing = set(keys) - names
        if missing:
            raise ValueError(f"Missing 3DGS PLY fields: {sorted(missing)}")
        x = np.stack([vertices[k] for k in keys], axis=1).astype(np.float32, copy=False)
        # Logit exports sometimes encode exact probabilities 0 and 1 as infinities.
        # Keep extinction finite at those endpoints and reject NaNs throughout.
        if keys == ["opacity"]:
            x[np.isneginf(x)] = -100.
            x[np.isposinf(x)] = 20.
        if not np.isfinite(x).all():
            raise ValueError(f"Nonfinite values in {keys}")
        return torch.from_numpy(x).to(device)

    world = orientation(up, front, device=device)
    centers = columns(["x", "y", "z"]) @ world.T
    axes = principal_axes(columns([f"rot_{i}" for i in range(4)])) @ world.T
    scales = columns([f"scale_{i}" for i in range(3)]).exp()
    if normalize:
        # Robust framing, with an outer radius limit to keep the orbit outside.
        # Do this once for a sequence, never independently on deformed frames.
        bounds = torch.quantile(centers, centers.new_tensor([.0001, .9999]), dim=0)
        centers = centers - bounds.mean(dim=0)
        span = torch.maximum((bounds[1]-bounds[0]).max(), centers.norm(dim=1).max()/1.32)
        if span <= 0:
            span = scales.max()*2
        scales = scales / span
        centers = centers / span
    if not torch.isfinite(scales).all() or (scales <= 0).any():
        raise ValueError("Invalid 3DGS log scales")

    weight = columns(list(weights)).flatten()
    if "opacity" in weights:
        peak = weight.sigmoid()
        depth = torch.nn.functional.softplus(weight)
    else:
        if (weight < 0).any():
            raise ValueError("Linear opacity must be nonnegative")
        peak = weight
        depth = -torch.log1p(-peak.clamp(max=.99))
    rgb = (.5 + SH0*columns([f"f_dc_{i}" for i in range(3)])).clamp(0, 1)
    albedo = torch.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055)**2.4)
    return Splats(centers, axes, scales, peak, depth, albedo)
