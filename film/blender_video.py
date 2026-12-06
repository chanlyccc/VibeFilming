"""Render a .blend shot on VF 2.0's fixed frame clock."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess

from .beat_sync import _run
from .renderer_tools import blender_binary
from .vf2_plan import project_file

WORKER = Path(__file__).with_name("blender_worker.py")


def render(root, plan, shot, target):
    exe = blender_binary()
    if exe is None:
        raise RuntimeError("找不到 Blender，设置 VIBEFILMING_BLENDER_BIN 或安装本地运行时")
    scene = project_file(root, shot["code"]["scene"])
    if scene.suffix.lower() != ".blend":
        raise ValueError("Blender 镜头必须来自项目内的 .blend 场景")
    frames = shot["end_frame"] - shot["start_frame"]
    code = shot["code"]
    with TemporaryDirectory(dir=Path(target).parent, prefix="blender-") as temporary:
        work = Path(temporary)
        args = work / "render.json"
        args.write_text(json.dumps({
            "width": plan["width"], "height": plan["height"],
            "scale": code["resolution_percent"], "engine": code["engine"], "samples": code["samples"],
            "fps": plan["fps"], "frames": frames, "prefix": str(work / "frame-"),
        }), encoding="utf-8")
        result = subprocess.run([exe, "--background", "--factory-startup", "--disable-autoexec",
                                 scene, "--python-exit-code", "2", "--python", WORKER, "--", args],
                                capture_output=True, text=True, timeout=max(180, frames * 12))
        if result.returncode:
            raise RuntimeError(f"Blender 渲染失败：{(result.stderr or result.stdout)[-1800:]}")
        suffix = "jpg" if code["engine"] == "workbench" else "png"
        if len(list(work.glob(f"frame-*.{suffix}"))) != frames:
            raise RuntimeError("Blender 输出帧数与导演计划不一致")
        _run(["-framerate", plan["fps"], "-start_number", 1, "-i", work / f"frame-%04d.{suffix}",
              "-vf", f"scale={plan['width']}:{plan['height']}:flags=lanczos,setsar=1", "-r", plan["fps"],
              "-an", "-c:v", "libx264", "-preset", "fast", "-crf", plan.get("encoding_crf", 18),
              "-pix_fmt", "yuv420p", target])
