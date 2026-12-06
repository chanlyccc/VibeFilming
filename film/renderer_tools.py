"""Discover local VF 2.0 renderers without importing heavyweight runtimes."""
from pathlib import Path
import hashlib
import importlib.util
import os
import platform
import shutil
import subprocess

REPO = Path(__file__).resolve().parents[1]
RUNTIMES = REPO / "outputs" / "vf2-renderer-tools"
THREE_FILENAME = "three.min.js"
BLENDER_RELATIVE = ("Blender.app", "Contents", "MacOS", "Blender")


def blender_binary():
    candidates = (
        os.environ.get("VIBEFILMING_BLENDER_BIN"),
        shutil.which("blender"),
        RUNTIMES.joinpath(*BLENDER_RELATIVE),
        Path("/Applications").joinpath(*BLENDER_RELATIVE),
    )
    return next((Path(item).resolve() for item in candidates if item and Path(item).is_file()
                 and os.access(item, os.X_OK)), None)


def three_runtime():
    custom = os.environ.get("VIBEFILMING_THREE_JS")
    install = RUNTIMES / "three" / THREE_FILENAME
    path = Path(custom) if custom else install
    if not custom and not install.is_file():
        path = REPO / "assets/vendor/three" / THREE_FILENAME
    if not path.is_file():
        raise RuntimeError("Three.js 本地运行时未就绪，请先安装兼容的独立 Three.js 浏览器构建")
    return path


def runtime_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _chromium_present():
    if importlib.util.find_spec("playwright") is None:
        return False
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        return Path(playwright.chromium.executable_path).is_file()


def discover():
    chrom = _chromium_present()
    blender = blender_binary()
    try:
        three = three_runtime()
    except RuntimeError:
        three = None
    details = {
        "platform": platform.system(),
        "architecture": platform.machine(),
        "renderers": {
            "blender": {
                "runtime_present": blender is not None,
                "purpose": "建模、物体材质、空间光照与可控摄影机",
                "reference": "https://docs.blender.org/manual/en/latest/advanced/command_line/render.html",
            },
            "threejs": {
                "runtime_present": chrom and three is not None,
                "purpose": "浏览器中的网格场景、摄影机动画和逐帧可控的界面三维对象",
                "reference": "https://threejs.org/manual/pages/creating-a-scene.html",
            },
            "canvas": {
                "runtime_present": chrom,
                "purpose": "精确的二维动画、故事中的屏幕与信号、文字和图表",
                "reference": "https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API",
            },
            "webgl": {
                "runtime_present": chrom,
                "purpose": "定制着色器、精确节奏图形和薄膜及光场效果",
                "reference": "https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices",
            },
            "seedance": {
                "runtime_present": True,
                "purpose": "现实风格的人体表演、布料和现场自然运动",
                "reference": "https://console.volcengine.com/ark/region%3Acn-beijing/docs/seedance-2-5",
            },
            "code2video_layer": {
                "runtime_present": True,
                "purpose": "按成片帧对齐的字幕、片名与剪辑画面叠层",
            },
        },
    }
    if blender is not None:
        try:
            version = subprocess.check_output([blender, "--version"], timeout=12, text=True)
            details["renderers"]["blender"]["version"] = version.splitlines()[0]
        except (OSError, subprocess.SubprocessError):
            details["renderers"]["blender"]["runtime_present"] = False
    return details
