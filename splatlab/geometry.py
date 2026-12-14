"""All render-space axes are right handed: +Y up, +Z toward the front camera."""
import math

import torch
from torch import Tensor
from torch.nn.functional import normalize


def orientation(up, front, *, device) -> Tensor:
    """Orthonormal world-to-display matrix with the supplied up axis fixed."""
    y, z = torch.as_tensor([up, front], device=device, dtype=torch.float32)
    x = torch.linalg.cross(y, z)
    if not torch.isfinite(x).all() or torch.linalg.norm(x) < 1e-7:
        raise ValueError("up and front must be finite and nonparallel")
    x, y = normalize(x, dim=0), normalize(y, dim=0)
    return torch.stack((x, y, torch.linalg.cross(x, y)))


def principal_axes(quaternions: Tensor) -> Tensor:
    """Unit axes as rows, i.e. transpose of each wxyz rotation matrix."""
    if (quaternions.norm(dim=1) < 1e-10).any():
        raise ValueError("Invalid zero rotation quaternion")
    w, x, y, z = normalize(quaternions, dim=1).unbind(-1)
    return torch.stack((
        1 - 2*(y*y + z*z), 2*(x*y + w*z), 2*(x*z - w*y),
        2*(x*y - w*z), 1 - 2*(x*x + z*z), 2*(y*z + w*x),
        2*(x*z + w*y), 2*(y*z - w*x), 1 - 2*(x*x + y*y),
    ), dim=1).reshape(-1, 3, 3)


def orbit(longitude: float, latitude: float, radius: float, *, device) -> Tensor:
    """Degrees. Longitude zero points along +Z and increases toward +X."""
    a, b = math.radians(longitude), math.radians(latitude)
    return radius * torch.tensor([math.sin(a) * math.cos(b), math.sin(b),
                                  math.cos(a) * math.cos(b)], dtype=torch.float32, device=device)


def look_at(eye: Tensor, target: Tensor) -> Tensor:
    """Pinhole camera in the OpenCV convention, with +Z forward and +Y down."""
    if torch.linalg.norm(eye - target) < 1e-6:
        raise ValueError("Camera position must differ from its target")
    forward = normalize(target - eye, dim=0)
    up = eye.new_tensor([0, 1, 0] if abs(float(forward[1])) < .995 else [0, 0, 1])
    right = normalize(torch.linalg.cross(forward, up), dim=0)
    rotation = torch.stack([right, torch.linalg.cross(forward, right), forward])
    view = torch.eye(4, device=eye.device)
    view[:3, :3] = rotation
    view[:3, 3] = -rotation @ eye
    return view
