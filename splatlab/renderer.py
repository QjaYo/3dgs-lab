"""Project and bin once for a fixed camera. Compute new light transport per frame."""
from functools import lru_cache
import math
from pathlib import Path

import torch
from torch import Tensor

from .asset import SUPPORT, Splats
from .geometry import look_at
from .lighting import Ceiling, PointLight
from .shadows import DensityGrid


@lru_cache(maxsize=1)
def extension():
    from torch.utils.cpp_extension import load
    source = Path(__file__).parent / "csrc" / "ellipsoid.cu"
    return load(name="splatlab_ellipsoid", sources=[str(source)],
                extra_cflags=["-O3"], extra_cuda_cflags=["-O3"])


def tile_lists(frame: Splats, view: Tensor, K: Tensor, width: int, height: int):
    import gsplat
    tile = 8
    nx, ny = (width + tile - 1)//tile, (height + tile - 1)//tile
    radii, xy, z, conics, _ = gsplat.fully_fused_projection(
        frame.centers, frame.covariance6(), None, None, view[None], K[None],
        width, height, near_plane=.01, opacities=frame.peak)
    _, indices, ids = gsplat.isect_tiles(xy, radii, z, tile, nx, ny,
                                         conics=conics, opacities=frame.peak[None])
    offsets = gsplat.isect_offset_encode(indices, 1, nx, ny)
    return xy, conics, offsets.long(), ids


class Renderer:
    """Cache the density field per geometry frame and the tile lists per view."""
    @torch.no_grad()
    def __init__(self, frame: Splats, *, eye=(0., .65, 3.18), target=(0., 0., 0.),
                 width=1080, height=1080, fov=21., grid_size=384, shadow_size=256,
                 roughness=.8, f0=.025):
        if not frame.centers.is_cuda:
            raise ValueError("Rendering requires CUDA")
        if min(width, height) <= 0 or not 0 < fov < 180 or shadow_size < 8:
            raise ValueError("Invalid image size, field of view or shadow resolution")
        if not (.02 <= roughness <= 1 and 0 <= f0 <= 1):
            raise ValueError("Use roughness in [.02, 1] and F0 in [0, 1]")
        self.frame, self.width, self.height = frame, width, height
        self.shadow_size, self.roughness, self.f0 = shadow_size, roughness, f0
        self.base_eye, self.target = frame.centers.new_tensor([eye, target])
        self.base_view = look_at(self.base_eye, self.target)
        focal = .5 * height / math.tan(math.radians(fov) / 2)
        self.K = self.base_view.new_tensor([[focal, 0., width/2], [0., focal, height/2], [0., 0., 1.]])
        self.set_object_yaw(0.)
        self.shells = frame.ellipsoids()
        self.grid = DensityGrid(frame, grid_size)

    @torch.no_grad()
    def set_object_yaw(self, degrees: float):
        """Rotate the object around target using the inverse pose of the camera in object space."""
        a = math.radians(degrees)
        c, s = math.cos(a), math.sin(a)
        R = self.base_view.new_tensor([[c, 0., s], [0., 1., 0.], [-s, 0., c]])
        self.eye = self.target + R.T @ (self.base_eye - self.target)
        view = self.base_view.clone()
        view[:3, :3] = self.base_view[:3, :3] @ R
        view[:3, 3] = -view[:3, :3] @ self.eye
        self.bins = tile_lists(self.frame, view, self.K, self.width, self.height)
        self.directions = torch.linalg.inv(self.K).T @ view[:3, :3]
        self.yaw = degrees

    @torch.inference_mode()
    def render(self, light: PointLight | Ceiling, *, normals=False) -> Tensor:
        """Return [height, width, 4] sRGB and accumulated alpha on the GPU."""
        if min(light.intensity, light.ambient) < 0:
            raise ValueError("Light intensity and ambient must be nonnegative")
        nodes, visibility, mask = None, None, 0
        delta = torch.zeros_like(self.eye)
        if normals:
            material = torch.cat((self.frame.albedo, self.frame.peak[:, None]), 1)
        elif isinstance(light, Ceiling):
            if self.yaw:
                raise ValueError("Ceiling visibility assumes a stationary object")
            if light.frame is not self.frame:
                raise ValueError("Ceiling visibility belongs to another frame")
            material = light.material
            nodes, visibility, mask = light.nodes, light.visibility, light.enabled
        else:
            position = light.position(self.target, object_yaw=self.yaw)
            delta = position - self.eye
            transmittance = self.grid.trace(position, self.target, self.shadow_size)
            material = torch.cat((self.frame.albedo, transmittance), 1)
        xy, conics, offsets, ids = self.bins
        camera = torch.cat((self.eye[None], delta[None], self.directions))
        return extension().render(self.shells, material, xy, conics, self.frame.peak,
                                  offsets, ids, camera, self.width, self.height, SUPPORT,
                                  self.roughness, self.f0, light.intensity, light.ambient,
                                  normals, nodes, visibility, mask)
