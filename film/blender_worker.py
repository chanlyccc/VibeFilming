"""Run by Blender after loading a project-authored, non-executable .blend scene."""
from pathlib import Path
import json
import sys

import bpy

options = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
scene = bpy.context.scene
scene.render.resolution_x = options["width"]
scene.render.resolution_y = options["height"]
scene.render.resolution_percentage = options["scale"]
scene.render.fps = options["fps"]
scene.render.fps_base = 1
scene.render.threads_mode = "FIXED"
scene.render.threads = 4
scene.render.film_transparent = False
scene.render.use_persistent_data = False
scene.render.image_settings.file_format = "JPEG" if options["engine"] == "workbench" else "PNG"
scene.render.image_settings.quality = 95
scene.render.filepath = options["prefix"]
scene.frame_start = options.get("frame_first", 1)
scene.frame_end = scene.frame_start + options["frames"] - 1
if options["engine"].startswith("cycles_"):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    if options["engine"] == "cycles_metal":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.refresh_devices()
        if not any(device.type == "METAL" for device in prefs.devices):
            raise RuntimeError("Cycles could not find an Apple Metal render device")
        for device in prefs.devices:
            device.use = device.type == "METAL"
        scene.cycles.device = "GPU"
    scene.cycles.samples = options["samples"]
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.055
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 3
    scene.render.use_persistent_data = True
elif options["engine"] == "eevee":
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = options["samples"]
    scene.eevee.use_raytracing = True
else:
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.render_aa = "8"

if scene.camera is None:
    raise RuntimeError("The .blend scene has no active camera")
bpy.ops.render.render(animation=True)
