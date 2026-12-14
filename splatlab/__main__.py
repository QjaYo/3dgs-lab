"""Render PNG or H.264 from a pretrained 3DGS PLY."""
import argparse
from dataclasses import replace
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image
import torch

from .asset import read_ply
from .lighting import Ceiling, Panel, PointLight
from .renderer import Renderer


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ply", type=Path)
    p.add_argument("output", type=Path, help="New .png or .mp4 file")
    p.add_argument("--up", type=float, nargs=3, default=(0, 1, 0))
    p.add_argument("--front", type=float, nargs=3, default=(0, 0, 1))
    p.add_argument("--native-scale", action="store_true", help="Keep input origin and units")
    p.add_argument("--eye", type=float, nargs=3, default=(0, .65, 3.18))
    p.add_argument("--target", type=float, nargs=3, default=(0, 0, 0))
    p.add_argument("--fov", type=float, default=21., help="Vertical field of view in degrees")
    p.add_argument("--size", type=int, nargs=2, default=(1080, 1080), metavar=("WIDTH", "HEIGHT"))
    p.add_argument("--grid", type=int, default=384, help="Resolution of the 3D density field")
    p.add_argument("--shadow", type=int, default=256, help="Resolution of point light integration")
    p.add_argument("--roughness", type=float, default=.8)
    p.add_argument("--f0", type=float, default=.025)
    p.add_argument("--normals", action="store_true")
    p.add_argument("--longitude", type=float)
    p.add_argument("--latitude", type=float, default=35.)
    p.add_argument("--radius", type=float, default=2.4)
    p.add_argument("--intensity", type=float)
    p.add_argument("--ambient", type=float)
    p.add_argument("--panel", action="append", nargs=5, type=float, metavar=("X","Y","Z","WIDTH","DEPTH"))
    p.add_argument("--fps", type=int, default=60)
    p.add_argument("--seconds", type=float, help="Clip duration or simulation time for a still")
    motion = p.add_mutually_exclusive_group()
    motion.add_argument("--drop", action="store_true", help="Run the optional PhysGaussian elastic drop")
    motion.add_argument("--turntable", action="store_true", help="Rotate the object with a fixed point light and camera")
    args = p.parse_args()
    video = args.output.suffix.lower() == ".mp4"
    if not video and args.output.suffix.lower() != ".png":
        p.error("Output must end with .png or .mp4")
    if args.output.exists():
        p.error("Choose a new output filename")
    if min(args.size) < 1 or (video and any(x % 2 for x in args.size)):
        p.error("Dimensions must be positive and even for MP4")
    if args.fps < 1 or (args.seconds is not None and args.seconds <= 0):
        p.error("Use positive time and frame rate")
    if args.turntable and (not video or args.panel):
        p.error("--turntable needs MP4 and a point light")
    if video and (args.panel or args.normals) and not (args.drop or args.turntable):
        p.error("For a stationary ceiling or normals use .png, or animate the geometry with --drop")
    if video and shutil.which("ffmpeg") is None:
        p.error("MP4 output needs ffmpeg with libx264 on PATH")
    if args.seconds is None:
        args.seconds = .35 if args.drop else (2. if args.turntable else 2.5)
    return args


def frames(a, n):
    rest = read_ply(a.ply, up=a.up, front=a.front, normalize=not a.native_scale)
    sim = None
    if a.drop:
        from .physics import ElasticDrop
        sim = ElasticDrop(rest)
    moving_light = n > 1 and not (a.drop or a.turntable)
    default_angle = -180. if moving_light else (-80. if a.turntable else -45.)
    angle = a.longitude if a.longitude is not None else default_angle
    intensity = a.intensity if a.intensity is not None else (8. if a.panel else 4.)
    ambient = a.ambient if a.ambient is not None else (.05 if a.panel or a.turntable else .03)
    point = PointLight(angle, a.latitude, a.radius, intensity, ambient)
    for i in range(n):
        if i == 0 or sim:
            frame = rest
            if sim and (i or n == 1):
                frame = sim.advance(a.seconds if n == 1 else 1. / a.fps)
            renderer = Renderer(frame, eye=a.eye, target=a.target, width=a.size[0],
                                height=a.size[1], fov=a.fov, grid_size=a.grid,
                                shadow_size=a.shadow, roughness=a.roughness, f0=a.f0)
            if a.panel:
                panels = [Panel(tuple(v[:3]), *v[3:]) for v in a.panel]
                light = Ceiling(frame, renderer.grid, panels, intensity=intensity, ambient=ambient)
            else:
                light = point
        if a.turntable and i:
            renderer.set_object_yaw(360. * i / n)
        elif moving_light:
            light = replace(point, longitude=angle + 360. * i / n)
        pixels = renderer.render(light, normals=a.normals)
        yield (pixels[..., :3].clamp(0, 1) * 255).round().byte().cpu().numpy()
        if sim:
            del renderer, light, frame, pixels


def main():
    a = arguments()
    if not torch.cuda.is_available():
        raise SystemExit("A CUDA-capable PyTorch installation is required.")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    if a.output.suffix.lower() == ".png":
        Image.fromarray(next(frames(a, 1))).save(a.output)
    else:
        n = round(a.seconds * a.fps)
        if n < 2:
            raise SystemExit("Video duration must span at least two frames.")
        w, h = a.size
        with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
            encoded = Path(tmp) / "render.mp4"
            cmd = ["ffmpeg", "-loglevel", "error", "-nostdin", "-f", "rawvideo",
                   "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-framerate", str(a.fps),
                   "-i", "pipe:0", "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt",
                   "yuv420p", "-movflags", "+faststart", str(encoded)]
            with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
                for image in frames(a, n):
                    proc.stdin.write(image.tobytes())
            if proc.returncode:
                raise RuntimeError(f"ffmpeg exited with status {proc.returncode}")
            encoded.rename(a.output)
    print(a.output)


if __name__ == "__main__":
    main()
