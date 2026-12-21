"""Offline Blender 4.3 worker. Default mode validates one native job without sampling."""
import bpy
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys


def check(test, message):
    if not test:
        raise RuntimeError(message)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


# Counts refer to the empty first slot only. Do not recolour existing surfaces.
MODULES = {
    "01 Zarya - (FGB) Funtional Cargo Block": 2559,
    "02 Unity Node 1": 348,
    "05 Zvezda (SM) Service Module": 5871,
    "09 Destiny Space Laboratory": 228,
    "12 Quest Airlock": 58,
    "26 Harmony Node 2": 348,
    "27 Columbus Space Laboratory": 58,
    "28 Kibo Space Laboratory (JPM)": 494,
    "30 Kibo Space Laboratory (ELM-PS)": 290,
    "37 Tranquility (Node 3)": 348,
    "40 Leonardo_Raffaello Perm Multi-Purpose Logistics Module (PMM)": 58,
}


def repair_slots(scene, job):
    """Use a review finish only on the audited holes. Leave input files unchanged."""
    if not job["iss_slot_faces"]:
        return {}
    changed = {}
    for key, count in MODULES.items():
        obj = scene.objects.get(key)
        if obj is None and key.startswith(("28 ", "30 ", "37 ", "01 ", "40 ")):
            matches = [o for o in scene.objects if o.name.startswith(key[:3])
                       and o.type == 'MESH' and any(tag in o.name for tag in ("Kibo","Tranquility","Zarya","Leonardo"))]
            if len(matches) == 1:
                obj = matches[0]
        if obj is None or obj.hide_render or obj.type != 'MESH':
            continue
        if not obj.material_slots or obj.material_slots[0].material is not None:
            continue
        actual = sum(p.material_index == 0 for p in obj.data.polygons)
        check(obj.data.users == 1 and actual == count and obj.data.uv_layers.active is not None,
              "Changed station mesh " + key)
        check(any(s.material and 'ISS_' in s.material.name for s in obj.material_slots),
              "Unknown material family " + key)
        port = count in {58, 228, 348}
        mat = bpy.data.materials.new("Provisional ISS port" if port else "Provisional ISS fittings")
        mat.use_nodes = True
        tree = mat.node_tree
        shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Base Color"].default_value = ((.20,.21,.22,1) if port else (.42,.45,.46,1))
        shader.inputs["Metallic"].default_value = .58 if port else .75
        r = .47 if port else .38
        shader.inputs["Roughness"].default_value = r
        coords = tree.nodes.new("ShaderNodeTexCoord")
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 178 if port else 316
        noise.inputs["Detail"].default_value = 2.3
        noise.inputs["Roughness"].default_value = .62
        mapping = tree.nodes.new("ShaderNodeMapRange")
        mapping.inputs["To Min"].default_value = r - .09
        mapping.inputs["To Max"].default_value = r + .09
        tree.links.new(coords.outputs["Generated"], noise.inputs["Vector"])
        tree.links.new(noise.outputs["Fac"], mapping.inputs[0])
        tree.links.new(mapping.outputs[0], shader.inputs["Roughness"])
        obj.material_slots[0].material = mat
        changed[obj.name] = actual
    check(sum(changed.values()) == job["iss_slot_faces"], "Station repair count differs")
    if job.get("helper_faces"):
        helper = scene.objects.get("ISS")
        check(helper is not None and helper.type == "MESH" and not helper.children
              and not helper.material_slots and len(helper.data.vertices) == 4
              and len(helper.data.polygons) == 2
              and abs(sum(p.area for p in helper.data.polygons) - 1.75276363) < .0002,
              "Unexpected origin plane")
        helper.hide_render = True
    return changed


def inspect(job):
    data = bpy.data
    path = Path(data.filepath)
    check(path.name == job["native"] and digest(path) == job["sha256"], "Wrong source")
    check(not data.libraries, "External Blender library")
    s = data.scenes[job["scene"]]
    bpy.context.window.scene = s
    r = s.render
    check((r.resolution_x, r.resolution_y, r.resolution_percentage) == (1920, 1080, 100)
          and not r.use_border, "Resolution or crop changed")
    check(r.engine == "CYCLES" and s.cycles.samples == 1024, "Renderer or samples changed")
    check(r.fps == job["source_fps"] and r.fps_base == 1 and r.frame_map_old == r.frame_map_new,
          "Timing changed")
    check(job["fps"] == 24 and (job["source_last"] - job["source_first"] + 1) * 24
          == r.fps * job["frames"], "Incorrect plate duration")
    check(s.frame_start <= job["source_first"] <= job["source_last"] <= s.frame_end, "Cut outside source")
    check(not (s.use_nodes and r.use_compositing), "Review compositor dependencies")
    check(not (s.sequence_editor and s.sequence_editor.sequences_all), "Review sequencer")
    check(s.world is not None and job["layer"] in s.view_layers, "Missing world or view layer")
    r.use_sequencer = False
    s.use_preview_range = False
    for layer in s.view_layers:
        layer.use = (layer.name == job["layer"])
    bpy.context.window.view_layer = s.view_layers[job["layer"]]
    maps = {}
    for img in data.images:
        if not img.users or img.source in {"VIEWER","GENERATED"} or img.type in {"COMPOSITING","RENDER_RESULT"}:
            continue
        check(img.source == 'FILE' and img.packed_file and img.packed_file.size > 0,
              "Missing or external image " + img.name)
        check(min(img.size) > 0 and len(img.pixels) > 0, "Image did not decode " + img.name)
        maps[img.name] = [img.packed_file.size, list(img.size), img.colorspace_settings.name]
        img.buffers_free()
    check(len(maps) == job["packed_images"], "Unexpected image count")
    for font in data.fonts:
        check(not font.users or font.filepath == '<builtin>' or font.packed_file, "External font")
    for collection in ("movieclips","sounds","volumes","cache_files"):
        check(not len(getattr(data, collection, [])), "Inspect " + collection)
    fixes = repair_slots(s, job)
    for o in s.objects:
        if o.hide_render:
            continue
        if o.type == "MESH" and len(o.data.polygons):
            check(len(o.material_slots) and all(x.material for x in o.material_slots), "Empty material on " + o.name)
        for m in o.modifiers:
            if m.show_render:
                check(m.type not in {"MESH_CACHE","MESH_SEQUENCE_CACHE","FLUID","CLOTH","OCEAN","DYNAMIC_PAINT"},
                      "Review cache on " + o.name)
    for owner in (*data.materials, *data.worlds, *data.lights, *data.node_groups):
        tree = getattr(owner, 'node_tree', owner if hasattr(owner,'nodes') else None)
        if tree is not None:
            for node in tree.nodes:
                if node.type in {"TEX_IMAGE","TEX_ENVIRONMENT"} and any(x.is_linked for x in node.outputs):
                    check(node.image is not None, "Unresolved texture on " + owner.name)
    style = s.view_settings
    light_data = sorted([[o.name, o.data.type, o.data.energy, list(o.data.color)] for o in s.objects
                         if o.type == "LIGHT" and not o.hide_render])
    return s, dict(maps=maps, repairs=fixes, world=s.world.name, lights=light_data,
                   materials=len(data.materials), alpha=r.film_transparent,
                   colour=[style.view_transform, style.look, style.exposure, style.gamma])


def place(s, job, k):
    t = Fraction(job["source_first"]) + Fraction((k-1)*job["source_fps"], 24)
    check(job["source_first"] <= t < job["source_last"]+1, "Frame outside cut")
    s.frame_set(int(t), subframe=float(t-int(t)))
    cam = next(name for first,name in reversed(job["camera_cuts"]) if first <= k)
    check(s.camera is not None and s.camera.name == cam, "Camera changed at " + str(t))
    return str(t)


def run():
    p = argparse.ArgumentParser()
    p.add_argument("--job", type=Path, default=Path(__file__).with_name("job.json"))
    p.add_argument("--mode", choices=["preflight","proof","clip"], default="preflight")
    p.add_argument("--output", type=Path)
    p.add_argument("--frame", type=int)
    opt = p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    job = json.loads(opt.job.read_text(encoding="utf8"))
    s, signature = inspect(job)
    if "signature" in job:
        check(job["signature"] == signature, "Lighting, maps, colour or finish changed")
    count = job["frames"]
    probes = {1, count, (count+1)//2}
    for k, name in job["camera_cuts"]:
        probes.update((max(1,k-1),k))
    for k in sorted(probes):
        place(s, job, k)
    print("SPACE_CHECK " + json.dumps(signature, separators=(',',':')), flush=True)
    if opt.mode == "preflight":
        return
    check("signature" in job and opt.output is not None, "Use a prepared job and a new output directory")
    check(not opt.output.exists(), "Output directory already exists")
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    devices = [d for d in prefs.devices if d.type == "OPTIX"]
    check(len(devices) == 1, "One OptiX GPU required. No CPU fallback.")
    for d in prefs.devices:
        d.use = (d == devices[0])
    s.cycles.device = "GPU"
    settings = s.render.image_settings
    settings.file_format = "PNG"
    settings.color_mode = "RGBA" if signature["alpha"] else "RGB"
    settings.color_depth = "16" if signature["alpha"] else "8"
    s.render.use_file_extension = True
    prefix = 'fuel' if job['id'] == 'AP-V8-DIAG-FUEL' else job['id'].lower()
    keys = range(1,count+1) if opt.mode == "clip" else [opt.frame if opt.frame is not None else (count+1)//2]
    check(all(1 <= k <= count for k in keys), "Frame out of range")
    opt.output.mkdir(parents=True)
    for k in keys:
        source = place(s, job, k)
        png = opt.output / (prefix + "-%04d.png" % k)
        s.render.filepath = str(png)
        check(bpy.ops.render.render(write_still=True, scene=s.name) == {"FINISHED"} and
              png.is_file() and png.stat().st_size > 0, "Frame incomplete")
        print("SPACE_FRAME", k, source, digest(png), flush=True)


if __name__ == "__main__":
    run()
