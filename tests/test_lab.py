"""Numerical checks on a small scene. No downloaded asset is needed."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
from plyfile import PlyData, PlyElement
import torch

from splatlab.asset import read_ply, Splats
from splatlab.geometry import orbit, orientation, principal_axes
from splatlab.lighting import Ceiling, Panel, PointLight
from splatlab.physics import deform, ElasticDrop, reference_volumes
from splatlab.renderer import Renderer
from splatlab.shadows import DensityGrid


def cube(device="cpu", n=10):
    t = torch.linspace(-.25, .25, n, device=device)
    p = torch.cartesian_prod(t, t, t)
    q = p.new_tensor([[1., .1, .3, -.2]]).expand(len(p), -1)
    peak = p.new_full((len(p),), .5)
    return Splats(p, principal_axes(q), p.new_tensor([[.038, .026, .019]]).expand_as(p),
                  peak, -torch.log1p(-peak), p.new_full(p.shape, .27))


class GeometryTest(unittest.TestCase):
    def test_reference_frame(self):
        R = orientation([0, 0, 2], [0, -1, .1], device="cpu")
        torch.testing.assert_close(R @ R.T, torch.eye(3))
        self.assertAlmostEqual(torch.det(R).item(), 1.)
        with self.assertRaises(ValueError):
            orientation([0, 1, 0], [0, 2, 0], device="cpu")
        l = orbit(-80, 35, 2.4, device="cpu")
        self.assertAlmostEqual(l.norm().item(), 2.4, places=5)
        self.assertTrue(l[0] < 0 and l[1] > 0 and l[2] > 0)
        self.assertAlmostEqual(torch.atan2(l[2], -l[0]).rad2deg().item(), 10., places=4)

    def test_ply(self):
        attrs = "x y z rot_0 rot_1 rot_2 rot_3 scale_0 scale_1 scale_2 f_dc_0 f_dc_1 f_dc_2"
        for field, values in (("opacity", [-np.inf, 0., np.inf]), ("opacity_linear", [0., .5, 1.])):
            data = np.zeros(3, dtype=[(k, 'f4') for k in attrs.split()+[field]])
            data["rot_0"] = 1.
            data[field] = values
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "test.ply"
                PlyData([PlyElement.describe(data, "vertex")]).write(str(path))
                splats = read_ply(path, device="cpu")
            torch.testing.assert_close(splats.peak, torch.tensor([0., .5, 1.]))
            self.assertTrue(torch.isfinite(splats.optical_depth).all())
            self.assertAlmostEqual(splats.albedo[0, 0].item(), .21404114, places=6)

    def test_density_and_ray_integral(self):
        grid = DensityGrid(cube(n=3), 48)
        self.assertLess(grid.mass_error, 5.e-6)
        # A homogeneous volume gives transmittance exp(-density * length).
        grid.volume.fill_(.8)
        lamp = torch.zeros(3)
        expected = torch.exp(-.8 * grid.p.norm(dim=-1))
        torch.testing.assert_close(grid.trace_segments(lamp).flatten(), expected)

    def test_panel(self):
        pts = Panel((0., 2., -.5), 1.2, .3, yaw=33.).samples(torch.zeros(1))
        self.assertEqual(pts.shape, (8, 4))
        torch.testing.assert_close(pts[:, :3].mean(0), torch.tensor([0., 2., -.5]))
        self.assertAlmostEqual(pts[:, 3].sum().item(), .36, places=6)

    def test_covariance_pushforward(self):
        frame = cube(n=2)
        J = torch.tensor([[1., .42, -.2], [0., .8, .3], [.1, 0., 1.1]])
        cov = frame.axes.mT @ torch.diag_embed(frame.scales.square()) @ frame.axes
        expected = J @ cov @ J.T
        a, b = torch.triu_indices(3, 3)
        moved = deform(frame, frame.centers @ J.T, J)
        torch.testing.assert_close(moved.covariance6(), expected[:, a, b], atol=2.e-9, rtol=1.e-5)

    def test_cell_volume(self):
        x = torch.tensor([[.2, .2, .2], [.22, .21, .20], [.8, .8, .8]])
        v = reference_volumes(x, 4)
        torch.testing.assert_close(v*64, torch.tensor([.5, .5, 1.]))


@unittest.skipUnless(torch.cuda.is_available(), "Requires CUDA")
class IntegrationTest(unittest.TestCase):
    def test_renderer(self):
        frame = cube("cuda")
        view = Renderer(frame, width=117, height=101, grid_size=64, shadow_size=64)
        left = view.render(PointLight(-80, 35, ambient=.05))
        right = view.render(PointLight(80, 35, ambient=.05))
        self.assertTrue(torch.isfinite(left).all())
        self.assertGreater((left[..., :3] - right[..., :3]).abs().mean().item(), .01)
        torch.testing.assert_close(left[..., 3], right[..., 3])
        ceiling = Ceiling(frame, view.grid, [Panel((0., 1., .4), 2., 1.)])
        lit = view.render(ceiling)
        ceiling.enabled = 0
        off = view.render(ceiling)
        torch.testing.assert_close(lit[..., 3], off[..., 3])
        self.assertGreater((lit - off).mean().item(), 0.)

    def test_turntable(self):
        frame = cube("cuda", n=4)
        view = Renderer(frame, width=60, height=60, grid_size=32, shadow_size=32,
                        eye=(.17, .35, 3.), target=(.1, -.1, .05))
        point = PointLight(-80, 35)
        reference = view.render(point)
        for yaw in (90., 213., 360.):
            view.set_object_yaw(yaw)
            # Recover the world-space lamp vector in the camera frame from the raster rays.
            cam_to_object = (view.K.T @ view.directions).T
            delta = point.position(view.target, object_yaw=yaw) - view.eye
            expected = view.base_view[:3, :3] @ (point.position(view.target) - view.base_eye)
            torch.testing.assert_close(cam_to_object.T @ delta, expected)
        torch.testing.assert_close(view.render(point), reference, atol=1.e-5, rtol=1.e-5)

    def test_physgaussian(self):
        import importlib.util
        if importlib.util.find_spec("warp") is None:
            self.skipTest("Install requirements-mpm.txt for the optional solver test")
        rest = cube("cuda")
        sim = ElasticDrop(rest)
        free = sim.advance(.04)
        displacement = (free.centers - rest.centers) * sim.factor
        # Compare with ballistic free fall before reaching the floor.
        self.assertAlmostEqual(displacement[:, 1].mean().item(), -.5 * 9.81 * .04**2, delta=.0002)
        self.assertLess(displacement[:, (0, 2)].abs().amax().item(), 1.e-4)
        contact = sim.advance(.14)
        self.assertLess(contact.centers[:, 1].mean().item(), 0.)
        ref = sim.solver.export_particle_cov_to_torch().reshape(-1, 6)
        sim.wp.synchronize()
        actual = contact.covariance6() * sim.factor**2
        self.assertGreater((contact.covariance6() - rest.covariance6()).abs().max().item(), 1.e-5)
        torch.testing.assert_close(actual, ref, atol=1.e-8, rtol=1.e-4)
        print(f"Mean fall at 40 ms: {displacement[:, 1].mean().item():.7f}, "
              f"max covariance error after contact: {(actual-ref).abs().max().item():.3g}")
