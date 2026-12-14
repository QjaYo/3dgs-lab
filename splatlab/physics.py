"""PhysGaussian adapter for a short, single-material elastic drop on CUDA."""
from dataclasses import replace
import math

import torch
from torch import Tensor

from .asset import Splats


def reference_volumes(x: Tensor, grid: int) -> Tensor:
    """Divide each occupied cell's volume equally among its particles."""
    cells = (x * grid).floor().long()
    index = cells[:, 0] + grid * (cells[:, 1] + grid * cells[:, 2])
    return (grid ** -3) / torch.bincount(index, minlength=grid**3)[index].float()


def deform(rest: Splats, positions: Tensor, gradient: Tensor) -> Splats:
    """Factor F @ R @ diag(s) directly, preserving thin splats without squaring s."""
    basis = rest.axes.mT * rest.scales[:, None, :]
    axes, scales, _ = torch.linalg.svd(gradient @ basis, full_matrices=False)
    if not torch.isfinite(scales).all() or (scales <= 0).any():
        raise ValueError("Degenerate deformed splat. Check material, timestep and particle spacing.")
    return replace(rest, centers=positions, axes=axes.mT, scales=scales)


class ElasticDrop:
    """Fixed rest transform. The contact plane lies under the normalized object."""
    def __init__(self, frame: Splats, *, grid=32, young=5e4, poisson=.25, density=1000.):
        from third_party.PhysGaussian.mpm_solver_warp.mpm_solver_warp import MPM_Simulator_WARP
        import warp as wp

        if frame.centers.device != torch.device("cuda:0"):
            raise ValueError("Select a single GPU via CUDA_VISIBLE_DEVICES")
        if not 16 <= grid <= 128 or young <= 0 or density <= 0 or not 0 <= poisson < .49:
            raise ValueError("Invalid MPM grid size or elastic material")
        wp.init()
        self.wp = wp
        self.rest = frame
        p = frame.centers
        lo, hi = p.amin(0), p.amax(0)
        span = (hi - lo).max().item()
        if span <= 0:
            raise ValueError("MPM needs particles with spatial extent")
        self.factor = .50 / span
        self.offset = p.new_tensor([.5, .24, .5]) - .5 * (lo + hi) * self.factor
        self.offset[1] = .24 - lo[1] * self.factor
        initial = (p * self.factor + self.offset).contiguous()
        volumes = reference_volumes(initial, grid)
        covariance = frame.covariance6() * self.factor**2
        torch.cuda.synchronize()
        solver = MPM_Simulator_WARP(len(p), n_grid=grid)
        solver.load_initial_data_from_torch(initial, volumes, covariance, n_grid=grid)
        solver.set_parameters_dict({"material": "jelly", "E": float(young), "nu": float(poisson),
                                    "density": float(density), "g": [0., -9.81, 0.]})
        solver.finalize_mu_lam()
        solver.add_surface_collider([0., .16, 0.], [0., 1., 0.], surface="slip")
        solver.add_bounding_box()
        self.solver = solver
        self.step = 0
        # Conservative wave-speed estimate for the example's short drop.
        speed = math.sqrt(young * (1-poisson) / (density * (1+poisson) * (1-2*poisson)))
        self.max_dt = min(.0005, .25 / (grid * (speed + 3.)))

    def advance(self, seconds: float) -> Splats:
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Pass positive simulation time in seconds")
        n = math.ceil(seconds / self.max_dt)
        for _ in range(n):
            self.solver.p2g2p(self.step, seconds / n)
            self.step += 1
        # Use the current trial F, as in PhysGaussian's compute_cov_from_F kernel.
        self.wp.synchronize()
        pos = self.solver.export_particle_x_to_torch()
        F = self.wp.to_torch(self.solver.mpm_state.particle_F_trial).reshape(-1, 3, 3)
        if not torch.isfinite(pos).all() or not torch.isfinite(F).all():
            raise RuntimeError("Nonfinite PhysGaussian state")
        state = deform(self.rest, (pos - self.offset) / self.factor, F)
        torch.cuda.synchronize()
        return state
