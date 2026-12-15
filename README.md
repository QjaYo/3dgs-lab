<h1 align="center">3D Gaussian Splatting Relighting &amp; Simulation</h1>

<p align="center">
  Relight pretrained 3D Gaussian splats directly from a PLY using Ellipsoid Shading, without retraining.
</p>

<p align="center">
  <a href="#relighting">Relighting</a> · <a href="#simulation">Simulation</a>
</p>

## Relighting

1. ### Demos

   - #### Objects

     <table align="center">
     <tr>
       <th width="28%">Original · SH</th>
       <th width="28%">Relit · Ellipsoid</th>
       <th width="44%">Moving light · 1080p60</th>
     </tr>
     <tr>
       <td colspan="2" align="center" height="46" valign="bottom"><strong>Footwear 02</strong> · Leather and laces</td>
       <td rowspan="2" align="center" valign="top">

     https://github.com/user-attachments/assets/c607801e-2a2a-422a-9af3-00f195944537

       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" valign="middle">
         <img src="docs/demo/footwear.gif" width="100%" alt="Footwear 02 turntable. Original SH on the left, fixed point light on the right.">
       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" height="46" valign="bottom"><strong>Casual 01</strong> · Hood and zipper</td>
       <td rowspan="2" align="center" valign="top">

     https://github.com/user-attachments/assets/724c6a05-2e86-4b2a-af7a-17296f565f3b

       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" valign="middle">
         <img src="docs/demo/casual.gif" width="100%" alt="Casual 01 turntable. Original SH on the left, fixed point light on the right.">
       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" height="46" valign="bottom"><strong>Red Panda Plush</strong> · Muzzle and fur</td>
       <td rowspan="2" align="center" valign="top">

     https://github.com/user-attachments/assets/d6fc592b-112b-4a5f-9ffd-916e270f4dee

       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" valign="middle">
         <img src="docs/demo/red-panda.gif" width="100%" alt="Red Panda Plush turntable. Original SH on the left, fixed point light on the right.">
       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" height="46" valign="bottom"><strong>Housefly</strong> · Eye and bristles</td>
       <td rowspan="2" align="center" valign="top">

     https://github.com/user-attachments/assets/ec83395f-e196-4d4c-b3b9-0987929267dc

       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" valign="middle">
         <img src="docs/demo/housefly.gif" width="100%" alt="Housefly turntable. Original SH on the left, fixed point light on the right.">
       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" height="46" valign="bottom"><strong>Carder Bee</strong> · Fine hairs</td>
       <td rowspan="2" align="center" valign="top">

     https://github.com/user-attachments/assets/d8184a18-e5ce-42a7-8fbf-cd6004a4c4d7

       </td>
     </tr>
     <tr>
       <td colspan="2" align="center" valign="middle">
         <img src="docs/demo/carder-bee.gif" width="100%" alt="Carder Bee turntable. Original SH on the left, fixed point light on the right.">
       </td>
     </tr>
     </table>

   - #### Room

     <table align="center">
     <tr>
       <th width="28%">Original · SH</th>
       <th width="28%">Relit · 6 panels</th>
       <th width="44%">Panel sequence · 1080p60</th>
     </tr>
     <tr>
       <td colspan="2" align="center" height="46" valign="bottom"><strong>Gunja 514</strong> · Front view</td>
       <td rowspan="2" align="center" valign="top">

     https://github.com/user-attachments/assets/868664d6-ba81-43fe-b31c-bee321c14b2e

       </td>
     </tr>
     <tr>
       <td align="center" valign="middle"><img src="docs/demo/gunja514-source.png" width="100%" alt="Gunja 514 facing the whiteboard, rendered with the original spherical harmonics."></td>
       <td align="center" valign="middle"><img src="docs/demo/gunja514-fixed.png" width="100%" alt="The same view of Gunja 514 lit by six ceiling panels."></td>
     </tr>
     </table>

2. ### How Relighting Works

   **(1) Estimate base color** from the pretrained splats’ spherical harmonics.

   **(2) Find surface normals** by treating each Gaussian as an ellipsoid and intersecting it with camera rays. These normals let the renderer recompute diffuse and specular lighting.

   **(3) Estimate shadows** from the density between each light and Gaussian, then composite the relit splats.

   <table align="center">
   <tr>
     <th width="33%">Roughness</th>
     <th width="33%">X variance (σₓ²)</th>
     <th width="33%">Base color</th>
   </tr>
   <tr>
     <td><img src="docs/demo/single-roughness.gif" width="100%" alt="Roughness sweeps from 0.30 to 0.80. A sharp white highlight spreads across the orange splat."></td>
     <td><img src="docs/demo/single-variance.gif" width="100%" alt="Horizontal variance sweeps from 0.25 to 2.25 times its initial value. The splat changes width and the highlight moves."></td>
     <td><img src="docs/demo/single-base-color.gif" width="100%" alt="The base color cycles through different hues. The white reflection stays in place."></td>
   </tr>
   <tr valign="top">
     <td>A rougher surface produces a broader, dimmer highlight.</td>
     <td>A wider splat changes the surface normals and shifts the highlight.</td>
     <td>The diffuse color changes. The specular reflection keeps the light’s color.</td>
   </tr>
   </table>

   <details>
     <summary>Limitations</summary>

   - **Surface geometry.** The renderer derives normals from each ellipsoid without refining the geometry. Standard 3DGS can match the input photos even when splats do not follow the true surface. This can break a smooth highlight into bright speckles.
   - **Lighting baked into color.** There is no inverse rendering step to separate reflectance from illumination. The SH DC term can retain shadows, highlights and color casts. A shadow from the original capture may stay in place as the new light moves. Soft, even lighting from many directions works best.
   - **Shared material.** All Gaussians share one roughness value and one F₀. The renderer cannot give fabric and a glossy button different finishes in the same render.
   - **Shadow boundaries.** Each splat uses a shadow estimate taken at its center. If a large splat crosses a shadow boundary, that single estimate can blur the edge or put it in the wrong place. A uniform ambient term also leaves out bounced light and color bleeding.

   </details>

<details>
  <summary>Asset credits and licenses</summary>

The linked scans are from the SuperSplat downloadable collection. These renders use modified camera paths and lighting. The Red Panda Plush adaptations retain the [CC BY-NC-SA 4.0][byncsa] license. Source PLY files are not distributed here.

| Scan | Creator | License |
| :--- | :--- | :--- |
| [Footwear 02](https://superspl.at/scene/3657aa30) | Christoph SCHINDELAR | [CC BY 4.0][by] |
| [Casual 01](https://superspl.at/scene/c297db17) | Christoph SCHINDELAR | [CC BY 4.0][by] |
| [Red Panda Plush](https://superspl.at/scene/9134385f) | Ryan Van de Vreken | [CC BY-NC-SA 4.0][byncsa] |
| [Housefly](https://superspl.at/scene/37c13067) | macroscans | [CC BY 4.0][by] |
| [Carder Bee](https://superspl.at/scene/4a6133a8) | macroscans | [CC BY 4.0][by] |
| [Gunja 514](https://superspl.at/scene/d152f2df) | Lee Kyumin | [CC BY 4.0][by] |

[by]: https://creativecommons.org/licenses/by/4.0/
[byncsa]: https://creativecommons.org/licenses/by-nc-sa/4.0/

</details>

## Simulation

### Demo

[PhysGaussian](https://github.com/XPandora/PhysGaussian) simulates one material point per Gaussian. The orange dot marks the grip. Watch how each object moves under gravity after release.

<table align="center">
<tr>
  <th width="36%">Grab and release</th>
  <th width="64%">Simulation · 1080p30 · 0.25×</th>
</tr>
<tr>
  <td align="center">
    <strong><a href="https://github.com/user-attachments/assets/f08fd2a1-1b90-40a7-b3f0-cae86538df4f">Footwear 02 ↗</a></strong><br>
    <sub>1,000,000 splats · 185 kPa</sub><br><br>
    Watch the collar flex as the sole tilts.
  </td>
  <td align="center">

https://github.com/user-attachments/assets/f08fd2a1-1b90-40a7-b3f0-cae86538df4f

  </td>
</tr>
<tr>
  <td align="center">
    <strong><a href="https://github.com/user-attachments/assets/64974e77-9fe8-42be-b2ea-a99a3ad1e571">Housefly ↗</a></strong><br>
    <sub>1,948,410 splats · 240 kPa</sub><br><br>
    Compare pulls on the body, wing (4.9 s) and front leg (10.0 s).
  </td>
  <td align="center">

https://github.com/user-attachments/assets/64974e77-9fe8-42be-b2ea-a99a3ad1e571

  </td>
</tr>
<tr>
  <td align="center">
    <strong><a href="https://github.com/user-attachments/assets/d8fed28a-49a9-4b86-9e76-85b764de404c">Carder Bee ↗</a></strong><br>
    <sub>3,992,326 splats · 34 kPa</sub><br><br>
    Watch the bee swing from its wing (5.2 s) and flip when lifted by a leg (10.5 s).
  </td>
  <td align="center">

https://github.com/user-attachments/assets/d8fed28a-49a9-4b86-9e76-85b764de404c

  </td>
</tr>
</table>

<sub>Each clip uses a single Young’s modulus chosen for the demo. Select an object name to open its MP4.</sub>

### How Simulation Works

## Run

From the repository root, replace `data/object.ply` with your pretrained 3DGS asset and choose a fresh output filename. MP4 export requires FFmpeg with libx264.

```bash
python -m splatlab data/object.ply outputs/still.png --longitude -80 --latitude 35 --ambient .05
python -m splatlab data/object.ply outputs/object.mp4 --turntable --intensity 20 --ambient 0.3 --grid 576 --shadow 448
```

<details>
  <summary>Installation and tested environment</summary>

Tested on Linux with an RTX 4090, Python 3.11, CUDA Toolkit 12.8, GCC 13, and PyTorch 2.9.1+cu128. The local CUDA extension builds on first use. Adjust the CUDA Toolkit, compiler, and GPU architecture for your machine.

```bash
conda create -n 3dgs-lab python=3.11 pip -y
conda activate 3dgs-lab
export CUDA_HOME=/usr/local/cuda-12.8 CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13
export PATH="$CUDA_HOME/bin:$PATH" TORCH_CUDA_ARCH_LIST=8.9 MAX_JOBS=4
export BUILD_3DGS=1 BUILD_2DGS=0 BUILD_3DGUT=0 BUILD_EXPERIMENTAL=0 BUILD_ADAM=0 BUILD_RELOC=0 BUILD_LOSSES=0
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
python -m pip install setuptools wheel ninja numpy rich packaging
python -m pip install --no-build-isolation -r requirements.txt
```

</details>

<details>
  <summary>Input format and render options</summary>

The CLI also renders a moving point light or a set of rectangular panels.

```bash
python -m splatlab data/object.ply outputs/light.mp4 --latitude 35 --seconds 2.5
python -m splatlab data/object.ply outputs/panel.png --panel 0 1.5 1 1 .5
```

- Use a Graphdeco-style PLY with XYZ, log scales, wxyz quaternion, RGB `f_dc_*` and either `opacity` logits or `opacity_linear`. Use `--up` and `--front` to align the source. The object is centered and scaled to roughly unit extent unless you pass `--native-scale`.
- Coordinates use +Y up, +Z toward the front camera and +X right. Angles are in degrees. Longitude 0° points to +Z and latitude 90° points up. The point light must stay outside the object. Its default radius is 2.4 and its intensity is 4 in relative units.
- By default, an MP4 orbits the light from −180° with ambient 0.03. `--turntable` rotates the object in two seconds with a stationary camera and light at (−80°, 35°). Its defaults are intensity 4 and ambient 0.05. `--panel X Y Z WIDTH DEPTH` places a downward rectangular emitter. Repeat for up to 16 panels. Each render uses one point light or one group of panels.
- `--normals` inspects surface normals. `--grid` and `--shadow` control density and point-light integration resolution. Reduce both before reducing output size if the volumes exhaust GPU memory.

</details>
