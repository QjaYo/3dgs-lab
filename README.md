<h1 align="center">3DGS Lab</h1>

<p align="center">
  Relight pretrained 3D Gaussian splats directly from a PLY, without retraining.<br>
  <sub>Ellipsoid shading · Point and area lights · Optional MPM deformation</sub>
</p>

<p align="center">
  <a href="#objects">Objects</a> ·
  <a href="#room">Room</a> ·
  <a href="#how-relighting-works">Method</a> ·
  <a href="#setup">Setup</a> ·
  <a href="#run">Run</a> ·
  <a href="#optional-deformation">PhysGaussian</a> ·
  <a href="#credits">Credits</a>
</p>

## Objects

Each GIF pairs two views of the same 2-second turntable, synchronized frame by frame. **Original** uses the learned spherical harmonics (SH). **Relit** keeps the camera and light fixed while the object turns. Play the **MP4** to see the light move around the stationary object, then inspect two close-ups.

<table align="center">
<tr>
  <th width="26%">Original · SH</th>
  <th width="26%">Relit · Ellipsoid</th>
  <th width="48%">Moving light · 1080p60</th>
</tr>
<tr>
  <td colspan="2" align="center">
    <img src="https://github.com/user-attachments/assets/4aad2eef-fbe5-47fb-9929-091dcc4f7839" width="100%" alt="Footwear 02 turntable. Original SH on the left, fixed point light on the right."><br>
    <strong>Footwear 02</strong> · Leather and laces<br>
    <sub><a href="docs/demo/footwear-source.gif">Original GIF</a> · <a href="docs/demo/footwear-fixed.gif">Relit GIF</a></sub>
  </td>
  <td align="center">

https://github.com/user-attachments/assets/c607801e-2a2a-422a-9af3-00f195944537

  </td>
</tr>
<tr>
  <td colspan="2" align="center">
    <img src="https://github.com/user-attachments/assets/4990edee-8bc0-45bb-a837-de1cc3417727" width="100%" alt="Casual 01 turntable. Original SH on the left, fixed point light on the right."><br>
    <strong>Casual 01</strong> · Hood and zipper<br>
    <sub><a href="docs/demo/casual-source.gif">Original GIF</a> · <a href="docs/demo/casual-fixed.gif">Relit GIF</a></sub>
  </td>
  <td align="center">

https://github.com/user-attachments/assets/724c6a05-2e86-4b2a-af7a-17296f565f3b

  </td>
</tr>
<tr>
  <td colspan="2" align="center">
    <img src="https://github.com/user-attachments/assets/e32b26e7-4434-4a70-8c81-69d5f24b3ac1" width="100%" alt="Stitch turntable. Original SH on the left, fixed point light on the right."><br>
    <strong>Stitch</strong> · Fur around the eyes<br>
    <sub><a href="docs/demo/stitch-source.gif">Original GIF</a> · <a href="docs/demo/stitch-fixed.gif">Relit GIF</a></sub>
  </td>
  <td align="center">

https://github.com/user-attachments/assets/e17f884c-dc22-4237-8283-55cc85534282

  </td>
</tr>
<tr>
  <td colspan="2" align="center">
    <img src="https://github.com/user-attachments/assets/79721319-516e-4c17-a5c0-e10f2ba0efc1" width="100%" alt="Red Panda Plush turntable. Original SH on the left, fixed point light on the right."><br>
    <strong>Red Panda Plush</strong> · Muzzle and fur<br>
    <sub><a href="docs/demo/red-panda-source.gif">Original GIF</a> · <a href="docs/demo/red-panda-fixed.gif">Relit GIF</a></sub>
  </td>
  <td align="center">

https://github.com/user-attachments/assets/d6fc592b-112b-4a5f-9ffd-916e270f4dee

  </td>
</tr>
<tr>
  <td colspan="2" align="center">
    <img src="https://github.com/user-attachments/assets/3463fc3e-1b83-4b89-ad18-00945469868a" width="100%" alt="Housefly turntable. Original SH on the left, fixed point light on the right."><br>
    <strong>Housefly</strong> · Eye and bristles<br>
    <sub><a href="docs/demo/housefly-source.gif">Original GIF</a> · <a href="docs/demo/housefly-fixed.gif">Relit GIF</a></sub>
  </td>
  <td align="center">

https://github.com/user-attachments/assets/ec83395f-e196-4d4c-b3b9-0987929267dc

  </td>
</tr>
<tr>
  <td colspan="2" align="center">
    <img src="https://github.com/user-attachments/assets/e19291d0-0e7a-48ea-acc0-c46718e308c9" width="100%" alt="Carder Bee turntable. Original SH on the left, fixed point light on the right."><br>
    <strong>Carder Bee</strong> · Fine hairs<br>
    <sub><a href="docs/demo/carder-bee-source.gif">Original GIF</a> · <a href="docs/demo/carder-bee-fixed.gif">Relit GIF</a></sub>
  </td>
  <td align="center">

https://github.com/user-attachments/assets/d8184a18-e5ce-42a7-8fbf-cd6004a4c4d7

  </td>
</tr>
</table>

**Turntables** use a point light 10° forward from camera left, 35° above the horizontal, with ambient 0.05. **Videos** start with the light behind the object. Each orbit takes 2.5 seconds at a fixed elevation of 0°, 35° or 70°, with ambient 0.03. Both use intensity 4.

## Room

In **Gunja 514**, the camera pans in place. Six panels illuminate the right half of the GIF. The video switches among 16 ceiling panels, with at most five on at once. The inset shows which panels are active.

<table align="center">
<tr>
  <th width="26%">Original · SH</th>
  <th width="26%">Relit · 6 panels</th>
  <th width="48%">Panel sequence · 1080p60</th>
</tr>
<tr>
  <td colspan="2" align="center">
    <img src="https://github.com/user-attachments/assets/c795a7e9-3cb4-494a-b8f5-f786e2e43b9e" width="100%" alt="Gunja 514 panorama. Original SH on the left, six ceiling panels on the right."><br>
    <strong>Gunja 514</strong> · Camera pan<br>
    <sub><a href="docs/demo/gunja514-source.gif">Original GIF</a> · <a href="docs/demo/gunja514-fixed.gif">Relit GIF</a></sub>
  </td>
  <td align="center">

https://github.com/user-attachments/assets/868664d6-ba81-43fe-b31c-bee321c14b2e

  </td>
</tr>
</table>

## How relighting works

1. **Read the Gaussians.** [asset.py](splatlab/asset.py) converts the constant SH term to RGB with `0.5 + 0.28209479 × f_dc`, clamps it and converts sRGB to linear color. This estimates base color. Shadows and highlights from the capture can remain, especially under directional lighting.
2. **Find visible surfaces.** [renderer.py](splatlab/renderer.py) uses [gsplat](https://github.com/nerfstudio-project/gsplat) to project Gaussians and sort candidates by center depth within each tile. The [CUDA kernel](splatlab/csrc/ellipsoid.cu) intersects each camera ray with the candidates’ 3.35σ ellipsoids. At a hit $x$, the normal is proportional to $\Sigma^{-1}(x-\mu)$.
3. **Estimate shadows.** [shadows.py](splatlab/shadows.py) integrates a voxelized density field along light rays. All pixels of one Gaussian share a visibility value per light sample. [lighting.py](splatlab/lighting.py) represents each downward-facing panel with eight samples. Emission falls off with the cosine of the angle from straight down.
4. **Shade and composite.** The kernel combines diffuse and GGX specular reflection, then composites the splats front to back using their projected alpha. All Gaussians share the same roughness (default 0.8) and dielectric F₀ (default 0.025). Ambient approximates indirect light. There is no multi-bounce transport.

The demos use this shading approach with custom framing, light indicators and close-ups. The CLI renders individual shots without the overlays or cuts and leaves the source PLY unchanged.

## Run

Run from the repository root with the environment below active. Replace `data/object.ply` with your asset and choose a fresh output filename. MP4 requires FFmpeg with libx264.

```bash
python -m splatlab data/object.ply outputs/still.png --longitude -80 --latitude 35 --ambient .05
python -m splatlab data/object.ply outputs/light.mp4 --latitude 35 --seconds 2.5
python -m splatlab data/object.ply outputs/object.mp4 --turntable
python -m splatlab data/object.ply outputs/panel.png --panel 0 1.5 1 1 .5
python -m splatlab data/object.ply outputs/drop.mp4 --drop --seconds .35 --fov 28
```

- Use a Graphdeco-style PLY with XYZ, log scales, wxyz quaternion, RGB `f_dc_*` and either `opacity` logits or `opacity_linear`. Use `--up` and `--front` to align the source. The object is centered and scaled to roughly unit extent unless you pass `--native-scale`.
- Coordinates use +Y up, +Z toward the front camera and +X right. Angles are in degrees. Longitude 0° points to +Z and latitude 90° points up. The point light must stay outside the object. Its default radius is 2.4 and its intensity is 4 in relative units.
- By default, an MP4 orbits the light from −180° with ambient 0.03. `--turntable` rotates the object in two seconds with a stationary camera and light at (−80°, 35°), ambient 0.05. `--panel X Y Z WIDTH DEPTH` places a downward rectangular emitter. Repeat for up to 16 panels. Each render uses one point light or one group of panels.
- `--normals` inspects surface normals. `--grid` and `--shadow` control density and point-light integration resolution. Reduce both before reducing output size if the volumes exhaust GPU memory.

## Optional deformation

[physics.py](splatlab/physics.py) maps each Gaussian to one particle in the [PhysGaussian](https://github.com/XPandora/PhysGaussian) material point method (MPM) solver. A single elastic material falls onto a slip plane. The solver advances particle positions and deformation gradients $F$. The renderer updates shape using $\Sigma' = F\Sigma F^\top$, retains color and opacity, and rebuilds visibility each frame. Physics uses normalized simulation units. Sparse or hollow scans can deform poorly because the example does no interior filling.

## Setup

Tested on Linux with an RTX 4090, Python 3.11, CUDA Toolkit 12.8, GCC 13 and PyTorch 2.9.1+cu128. The local extension compiles on first use. Adjust the toolkit, compiler and GPU architecture for other hosts.

```bash
conda create -n 3dgs-lab python=3.11 pip -y
conda activate 3dgs-lab
export CUDA_HOME=/usr/local/cuda-12.8 CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13
export PATH="$CUDA_HOME/bin:$PATH" TORCH_CUDA_ARCH_LIST=8.9 MAX_JOBS=4
export BUILD_3DGS=1 BUILD_2DGS=0 BUILD_3DGUT=0 BUILD_EXPERIMENTAL=0 BUILD_ADAM=0 BUILD_RELOC=0 BUILD_LOSSES=0
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
python -m pip install setuptools wheel ninja numpy rich packaging
python -m pip install --no-build-isolation -r requirements.txt

# Only for --drop
git submodule update --init third_party/PhysGaussian
python -m pip install -r requirements-mpm.txt

python -m unittest discover -s tests -v
```

The tests generate their own particles. They check projection and shading, volume integration, the fixed-light turntable, free fall and covariance against the upstream solver. PhysGaussian is an optional pinned Git submodule. gsplat is installed from the revision pinned in [requirements.txt](requirements.txt). No assets, trained weights or viewer are required by the tests.

## Credits

The linked scans are from the SuperSplat downloadable collection. We changed the camera paths and lighting for these renders. The Red Panda Plush adaptations retain the [CC BY-NC-SA 4.0][byncsa] license. Source PLY files are not distributed here.

| Scan | Creator | License or capture |
| :--- | :--- | :--- |
| [Footwear 02](https://superspl.at/scene/3657aa30) | Christoph SCHINDELAR | [CC BY 4.0][by] |
| [Casual 01](https://superspl.at/scene/c297db17) | Christoph SCHINDELAR | [CC BY 4.0][by] |
| Stitch | QjaYo | iPhone 16 · 180 views |
| [Red Panda Plush](https://superspl.at/scene/9134385f) | Ryan Van de Vreken | [CC BY-NC-SA 4.0][byncsa] |
| [Housefly](https://superspl.at/scene/37c13067) | macroscans | [CC BY 4.0][by] |
| [Carder Bee](https://superspl.at/scene/4a6133a8) | macroscans | [CC BY 4.0][by] |
| [Gunja 514](https://superspl.at/scene/d152f2df) | Lee Kyumin | [CC BY 4.0][by] |

[by]: https://creativecommons.org/licenses/by/4.0/
[byncsa]: https://creativecommons.org/licenses/by-nc-sa/4.0/
