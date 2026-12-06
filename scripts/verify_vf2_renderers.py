"""Exercise actual VF 2.0 Blender, Three.js, Canvas, WebGL and composition routes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch
import argparse
import json
import platform
import subprocess

import numpy as np

from film import tools, workspace
from film.beat_sync import _run
from film.renderer_tools import blender_binary

BLENDER_SETUP = """import bpy, sys
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
bpy.ops.mesh.primitive_cube_add(size=2)
cube=bpy.context.object
mat=bpy.data.materials.new('Vermilion')
mat.diffuse_color=(0.63,.015,.006,1)
cube.data.materials.append(mat)
cube.rotation_euler=(0,.32,0)
cube.keyframe_insert(data_path='rotation_euler',frame=1)
cube.rotation_euler=(.6,.32,1.35)
cube.keyframe_insert(data_path='rotation_euler',frame=4)
bpy.ops.object.camera_add(location=(4,-5,3))
cam=bpy.context.object
cam.rotation_euler=(-cam.location).to_track_quat('-Z','Y').to_euler()
scene.camera=cam
bpy.ops.object.light_add(type='AREA', location=(1,-3,4))
bpy.context.object.data.energy=360
scene.world=bpy.data.worlds.new('Studio')
scene.world.color=(.18,.18,.18)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index('--')+1])
"""
THREE = """<!doctype html><canvas></canvas><script>
let r, s, camera, cube;
window.vf2Init = ({width,height}) => {
 r=new THREE.WebGLRenderer({canvas:document.querySelector('canvas'),preserveDrawingBuffer:true});
 r.setSize(width,height,false);r.setClearColor(0x182638);
 s=new THREE.Scene();camera=new THREE.PerspectiveCamera(40,width/height,.1,20);camera.position.z=4;
 cube=new THREE.Mesh(new THREE.BoxGeometry(1.6,1.1,.7),new THREE.MeshNormalMaterial());
 s.add(cube);
};
window.vf2RenderFrame = f => {cube.rotation.y=f*.37;cube.rotation.x=f*.21;r.render(s,camera);return r.domElement;};
</script>"""
WEBGL = """<!doctype html><canvas></canvas><script>
let canvas,gl;
window.vf2Init=({width,height})=>{
 canvas=document.querySelector('canvas');canvas.width=width;canvas.height=height;
 gl=canvas.getContext('webgl2',{preserveDrawingBuffer:true});if(!gl)throw new Error('WebGL2 unavailable');
};
window.vf2RenderFrame=f=>{gl.clearColor(.25+f*.19,.16,.28,1);gl.clear(gl.COLOR_BUFFER_BIT);return canvas};
</script>"""
CANVAS = """<!doctype html><canvas></canvas><script>
let canvas, context;
window.vf2Init=({width,height})=>{
 canvas=document.querySelector('canvas');canvas.width=width;canvas.height=height;
 context=canvas.getContext('2d');
};
window.vf2RenderFrame=f=>{
 context.fillStyle='#192833';context.fillRect(0,0,canvas.width,canvas.height);
 context.fillStyle='#fd9570';context.fillRect(canvas.width*f/5,0,canvas.width/4,canvas.height);
 return canvas;
};
</script>"""


def measure(output, *, strict=True):
    with TemporaryDirectory(prefix="vf2-renderer-check-") as work, patch.object(workspace, "PROJECTS_ROOT", Path(work)):
        pid = workspace.project_create("VF 2.0 renderer preflight", project_id="renderer-check",
                                       execution_mode="autonomous", video_model="2.5")["project_id"]
        h = SimpleNamespace(_film_active_project=pid)
        root = workspace.project_dir(pid)
        from film.input_analysis import analyze

        analyze(pid,h,{})
        (root/"script.md").write_text("# Renderer dispatch preflight\n",encoding="utf-8")
        (root/"materials/three.html").write_text(THREE,encoding="utf-8")
        (root/"materials/gl.html").write_text(WEBGL,encoding="utf-8")
        (root/"materials/canvas.html").write_text(CANVAS,encoding="utf-8")
        setup = root/"materials/build.py"
        setup.write_text(BLENDER_SETUP,encoding="utf-8")
        catalog = tools._vf2_renderer_inventory(h,{})
        definitions = []
        binary = blender_binary()
        if binary:
            try:
                subprocess.run([binary,"--background","--factory-startup","--disable-autoexec",
                                "--python-exit-code","2","--python",setup,"--",root/"materials/model.blend"],
                               check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=80)
            except (OSError, subprocess.SubprocessError) as exc:
                catalog["renderers"]["blender"]["probe_error"] = str(exc)[-550:]
            else:
                definitions.append(("blender","materials/model.blend","blender","workbench"))
        definitions.extend([("threejs","materials/three.html","canvas",None),
                            ("canvas","materials/canvas.html","canvas",None),
                            ("webgl","materials/gl.html","canvas",None)])
        def build(rows):
            result = []
            for i,(renderer,scene,kind,engine) in enumerate(rows,1):
                code={"kind":kind,"title":renderer,"scene":scene}
                if engine:
                    code.update(engine=engine,resolution_percent=75)
                else:
                    code.update(renderer=renderer,variant="smoke")
                result.append({"id":renderer,"route":"code2video","end_s":i*4/24,
                               "reason":"verify deterministic frame dispatch","code":code,
                               "tool_choice":{"renderer":renderer,"build":"procedural primitive",
                                              "selection_reason":"preflight the actual backend"}})
            return {"width":960,"height":540,"fps":24,"shots":result,"caption_style":"film",
                    "captions":[{"text":"VF 2.0 render check","start_s":0,"end_s":len(rows)*4/24}]}
        spec=build(definitions)
        plan=tools._vf2_plan(h,{"plan":spec})
        good = []
        for row,shot in zip(definitions,plan["shots"],strict=True):
            started=perf_counter()
            renderer=row[0]
            try:
                result=tools._vf2_render_shot(h,{"id":renderer})
            except (OSError,RuntimeError,ValueError) as exc:
                catalog["renderers"][renderer]["probe_error"]=str(exc)[-550:]
                continue
            raw=_run(["-i",root/result["path"],"-an","-vf","scale=128:72","-pix_fmt","rgb24","-f","rawvideo","-"])
            if result["observed_frames"] != 4 or renderer not in result["backend"] or len(raw) != 4 * 128 * 72 * 3:
                catalog["renderers"][renderer]["probe_error"] = "片段解码帧数或后端不符"
                continue
            frames=np.frombuffer(raw,dtype=np.uint8).reshape(4,-1)
            delta=float(np.abs(frames[0].astype(np.int16)-frames[-1].astype(np.int16)).mean())
            if delta <= 1:
                catalog["renderers"][renderer]["probe_error"] = "片段未显示预设运动"
                continue
            catalog["renderers"][renderer].update(verified=True,backend=result["backend"],
                observed_frames=4, seconds=round(perf_counter()-started,3), motion_delta=round(delta,3),
                frame_size=[960,540],engine=row[3])
            good.append(row)
            print(renderer,"verified",catalog["renderers"][renderer]["seconds"],flush=True)
        if good == definitions and good:
            clip=tools._vf2_compose(h,{})
            composition_valid = (clip["frames"] == len(good)*4 and len(clip["cut_frames"]) == len(good)-1
                                 and clip["code2video"]["caption_style"] == "film")
            catalog["composition"]={"verified":composition_valid,"frames":clip["frames"],"cuts":clip["cut_frames"],
                                    "code2video_captions":bool(clip["code2video"]["caption_intervals"])}
        else:
            catalog["composition"]={"verified":False}
    catalog["machine_budget"]={"tested_frame_size":[960,540],
        "render_concurrency":1,"blender_resolution_percent":75,"browser_multisampling":False,
        "note":"Probe records decoded output and duration. Production scene complexity may change memory use."}
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        memory = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=5))
        catalog["machine_budget"]["apple_unified_memory_gib"] = round(memory / (1024 ** 3), 1)
    output.write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if strict and (len(good) != 4 or not catalog["composition"]["verified"]):
        raise RuntimeError("One or more renderers did not complete. See " + str(output))
    return catalog


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("output",type=Path)
    p.add_argument("--allow-partial", action="store_true")
    args = p.parse_args()
    measure(args.output, strict=not args.allow_partial)
