"""Space at the Limit | Blender 4.3.2 material and light revisions.
Usage: python3 first_three.py Originals NewOutput [SHOT_ID ...]
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

# Register selections, independent of any machine-specific paths.
SOURCES = {
    "AP-V8-DIAG-BAY": (
        0, "AP-V8-DIAG-BAY.blend", "AP-V8-DIAG-BAY",
        "bbae7b8002b0945a3e6afe24e5ec31967469ca04b46a4523adf79d63b4bb5892"),
    "AP-V8-DIAG-SUPPLY": (
        2, "anim17_apollo_oxygen_failure_v02_20261220.blend", "AP-O2-PILOT-R1",
        "5cb7fe177a48cf4382f63e4adc8bdca84e863196245ae2dbea7527987a337b51"),
    "AP-V8-FREE-RETURN": (
        5, "AP-V8-FREE-RETURN-3D-R1.blend", "AP-V8-FREE-RETURN-3D-R1",
        "9634ba1407a3462b9a3063c9a13ecd6d72857ffc75e213d0398bf28f7826dbd4"),
    "AP-V8-PC2": (
        6, "AP-V8-PC2-3D-R1.blend", "AP-V8-PC2-3D-R1",
        "31ee8423614839b27e296a9daa4741c32b1307f1005ef827495f87a1486e4161"),
    "AP-V8-ENTRY": (
        10, "AP-V8-ENTRY.blend", "AP-V8-ENTRY",
        "004eb709caa8184053e635696f6a2d21f9c5e09ed60d7511f15be263c6122e6d"),
    "ISS-V8-OVERVIEW": (
        11, "ISS-V8-OVERVIEW-R2.blend", "ISS-V8-OVERVIEW__PICTURE",
        "a039742df76b47bf8efc953b4e258aa15c2d7d69922d7c5b237dd4d235a6c670"),
    "ISS-ORBIT-CONTEXT": (
        16, "ISS-ORBIT-CONTEXT-R1.blend", "ISS-ORBIT-CONTEXT__PICTURE",
        "66be349098707c656d76772b04af1a0a714e54637fd27785fd390c8951878ba5"),
    "CUR-V8-PARACHUTE": (
        19, "CUR-V8-PARACHUTE-R2.blend", "CUR-V8-PARACHUTE-R2",
        "cfcdaff109d853cae908842ea3b7261a6ac854113dfcde50d63f3dff226edae6"),
    "CUR-V8-COMPUTER": (
        20, "CUR-V8-COMPUTER.blend", "CUR-V8-COMPUTER",
        "4798fe9f88319fd8af7e5f9fb3b877d507a6b4fc0f5dd4161c45feb4bd4beb60"),
    "CUR-V8-ENTRY": (
        21, "CUR-V8-ENTRY-R3.blend", "CUR-V8-ENTRY",
        "cde4f009bded63356a2c6afecb7965af3a028a9c602f581e22ebdb8cdb1f3b06"),
    "CUR-V8-SHIELD-RADAR": (
        22, "CUR-V8-SHIELD-RADAR-R2.blend", "CUR-V8-SHIELD-RADAR",
        "94c5987f010c9bae44e15b93878dcff3958f97a66823336c8ba441990be02e9e"),
    "CUR-V8-BACKSHELL-DIVERT": (
        23, "CUR-V8-BACKSHELL-DIVERT-R2.blend", "CUR-V8-BACKSHELL-DIVERT",
        "7af12a90832842c91b44b65df24f4f19f3f3820ecd390980282f245409bb0858"),
    "CUR-EARTH-MARS-SIGNAL": (
        28, "CUR-EARTH-MARS-SIGNAL-R1.blend", "CUR-EARTH-MARS-SIGNAL__PICTURE",
        "63b7ff58b82c64a9bad9392ac08edccac07dd1277b40a7772ce590a1d5afae4b"),
    "ISS-CARGO-CAPTURE": (
        29, "ISS-CARGO-CAPTURE-R1.blend", "ISS-CARGO-CAPTURE__PICTURE",
        "0eaf9d6e55c9172ccb80b9797fef14f06659952b46694e228d9e2e434dd9df89"),
    "ISS-EVA-CONTEXT": (
        30, "ISS-EVA-CONTEXT-R1.blend", "ISS-EVA-CONTEXT__PICTURE",
        "fbc71ef9f8fa5860a0a839ee98d620d582d3dd6fac7d9aec990290d27d0377b4"),
}


def require(test, reason):
    if not test:
        raise RuntimeError(reason)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def run_batch():
    args = sys.argv[1:]
    if len(args) < 2:
        raise SystemExit(__doc__)
    folder, output = [Path(s).resolve() for s in args[:2]]
    require(folder.is_dir(), "Missing input directory")
    shots = list(dict.fromkeys(args[2:] or SOURCES))
    blender = shutil.which(os.environ.get("BLENDER", "blender"))
    require(blender, "Install Blender 4.3.2 or set BLENDER to its full path")
    files = {}
    for shot in shots:
        require(shot in SOURCES, "Unknown shot " + shot)
        _, name, _, original = SOURCES[shot]
        src = next((p for p in folder.rglob(name)
                    if p.is_file() and digest(p) == original), None)
        require(src, "Missing selected source " + name)
        files[shot] = src
    output.mkdir(parents=True, exist_ok=False)
    command = [blender, "-b", "-t", "2", "--factory-startup", "-noaudio",
               "--disable-autoexec", "--python-exit-code", "1", "--python",
               str(Path(__file__).resolve()), "--", "space-r5"]
    failures = []
    for shot, src in files.items():
        for mode in ("build", "check"):
            result = subprocess.run(command + [mode, shot, str(src), str(output)])
            if result.returncode:
                failures.append(shot + " / " + mode)
                break
    require(not failures, "Review failures: " + ", ".join(failures))
    print("Reopen checks passed for", len(files), "setups.")


if "--" not in sys.argv or "space-r5" not in sys.argv:
    run_batch()
    raise SystemExit(0)

import bpy

token, mode, shot, src, out = sys.argv[sys.argv.index("--") + 1:]
require(token == "space-r5" and mode in {"check", "build"}, "Invalid operation")
i, _, scene_name, expected = SOURCES[shot]
src = Path(src)
out = Path(out)
dest = out / (shot + "-R5.blend")
report = dest.with_suffix(".json")
materials = {}
lights = {}


def light(name, gain=1, width=1, tint=None):
    lamp = scene.objects[name].data
    previous = lamp.energy
    lamp.energy *= gain
    if lamp.type == "AREA":
        lamp.size *= width
        if lamp.shape in {"RECTANGLE", "ELLIPSE"}:
            lamp.size_y *= width
    if lamp.type == "SUN":
        lamp.angle = math.radians(0.53)
    if tint:
        lamp.color = tint
    lights[name] = dict(previous=previous, energy=lamp.energy, color=list(lamp.color),
                        angle=getattr(lamp, "angle", None), size=getattr(lamp, "size", None))


def surface(pattern, detail, offset, variation, frequency, aspect=1, aniso=0,
            sheen=0, coat=0, contact=None, relief=None, translucent=0):
    for m in bpy.data.materials:
        if not m.use_nodes or not re.search(pattern, m.name, re.I):
            continue
        if re.search("WORD_INK|MAT_CUE|editorial|label|/ ink|emphasis", m.name, re.I):
            continue
        tree = m.node_tree
        shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if shader is None or m.name in materials:
            continue

        def node(kind, x, y=-850):
            n = tree.nodes.new("ShaderNode" + kind)
            n.label = "R5 / " + detail
            n.location = (shader.location.x + x, shader.location.y + y)
            return n

        wire = tree.links.new
        coord = node("TexCoord", -1210)
        scale = node("VectorMath", -970)
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = (1, aspect, 1)
        wire(coord.outputs["Generated"], scale.inputs[0])
        noise = node("TexNoise", -750)
        noise.inputs["Scale"].default_value = frequency
        noise.inputs["Detail"].default_value = 3.2
        noise.inputs["Roughness"].default_value = 0.59
        wire(scale.outputs[0], noise.inputs["Vector"])
        remap = node("MapRange", -500)
        for key, v in [("From Min", .18), ("From Max", .82),
                       ("To Min", offset - variation), ("To Max", offset + variation)]:
            remap.inputs[key].default_value = v
        wire(noise.outputs["Fac"], remap.inputs[0])
        add = node("Math", -220)
        add.operation = "ADD"
        add.use_clamp = True

        def retain(original, target):
            if original.is_linked:
                wire(original.links[0].from_socket, target)
            else:
                target.default_value = original.default_value

        rough = shader.inputs["Roughness"]
        retain(rough, add.inputs[0])
        wire(remap.outputs[0], add.inputs[1])
        wire(add.outputs[0], rough)
        if relief:
            bump = node("Bump", -220, -1100)
            bump.inputs["Strength"].default_value = relief[0]
            bump.inputs["Distance"].default_value = relief[1]
            wire(noise.outputs["Fac"], bump.inputs["Height"])
            normal = shader.inputs["Normal"]
            if normal.is_linked:
                retain(normal, bump.inputs["Normal"])
            wire(bump.outputs[0], normal)
        if contact:
            ao = node("AmbientOcclusion", -530, -1250)
            ao.samples = 6
            ao.inputs["Distance"].default_value = contact[0]
            mix = node("MixRGB", -225, -1400)
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = contact[1]
            base = shader.inputs["Base Color"]
            retain(base, mix.inputs[1])
            wire(ao.outputs["AO"], mix.inputs[2])
            wire(mix.outputs[0], base)
        for name, value in (("Anisotropic IOR Level", aniso), ("Sheen Weight", sheen),
                            ("Coat Weight", coat)):
            slot = shader.inputs.get(name)
            if value and slot is not None and not slot.is_linked:
                slot.default_value = value
        if translucent:
            for n in tree.nodes:
                if n.type != "MIX_SHADER" or n.inputs[0].is_linked:
                    continue
                if any(k.is_linked and k.links[0].from_node.type == "BSDF_TRANSLUCENT"
                       for k in list(n.inputs)[1:]):
                    n.inputs[0].default_value = translucent
        m["R5 treatment"] = detail
        materials[m.name] = detail

def apply():
    if i in (0, 2):
        surface("stainless jacket|formed nitrogen vessel|brushed structural",
                "Drawn jackets and stack edges", .023, .048, 13, 5, .22)
        surface("machined stainless|compression fittings", "Machined connectors",
                -.012, .028, 20, 6, .27, contact=(.013, .19))
        surface("elastomer|graphite sealing|graphite / anodized",
                "Recessed seals and side sockets", .035, .035, 32, contact=(.009, .15))
        surface("woven cream|woven fabric", "Woven insulation restraint",
                .015, .036, 49, 1.8, sheen=.21)
        surface("aluminized thermal blanket|reflective film layer",
                "Restrained foil lobe", .062, .04, 9, 2, .1)
        if i == 0:
            light("LGT_Bay", 1.17, 1.3)
            light("LGT_Rim", 1.12, 1.13)
            light("LGT_Key", .96, 1.25)
        else:
            light("LGT_key", .96, 1.18)
            light("LGT_fill", 1.16, 1.05)
            light("LGT_rim", 1.06, 1.13)
    if i in (5, 6, 10):
        surface("aluminized Kapton|LM silver multilayer blanket|LM gold aluminized|dark thermal-control coating",
                "Panel-scale foil response", .052, .061, 10, 2.7, .13)
        surface("phenolic ablative", "Porous shield surface",
                .019, .05, 47, relief=(.14, .00014))
        surface("dark window glazing", "Layered cabin glazing", .006, .013, 6, coat=.12)
        if i == 10:
            light("LGT_Key", .94, 1.17)
            light("LGT_Bounce", 1.18, 1.04)
            light("LGT_Rim", 1.23, 1.5)
        else:
            surface("MAT_Moon_NASA_Global_Surface", "Lunar regolith", .016, .024, 56)
            surface("NASA BMNG", "Earth surface reflections", .014, .009, 32)
            light("LGT_Sun", tint=(1, .985, .963))
    if i in (11, 16):
        surface("pale thermal cover fabric", "Module fabric", .032, .047, 46, 1.8, sheen=.19)
        surface("module satin aluminium edge|foil_silver", "Panel edge", .037, .046, 21, 3, .24)
        surface("shiny_panel", "Array glazing", .03, .027, 13, coat=.08)
        if i == 11:
            light("Direct sunlight")
            light("Broad Earth-reflected fill", 1.15)
    if i in (16, 28):
        surface("NASA BMNG", "Surface reflections under clouds", .027, .015, 34)
        light("Sun.001", tint=(1, .983, .956))
        if i == 28:
            surface("Default OBJ", "Mars globe", .01, .02, 31)
    if i == 19:
        surface("ripstop nylon", "Ripstop transmission", -.016, .042, 48,
                1.4, sheen=.19, translucent=.19)
        surface("Kevlar reinforcement|riser webbing", "Reinforcement bands",
                .018, .032, 28, 3.4, sheen=.12)
        surface("Technora suspension", "Braided cord", .016, .048, 24, 3.5, sheen=.18)
        light("Daylight / directional Sun", tint=(1, .949, .884))
    if i == 20:
        surface("gold plated contact", "Plated contacts", -.019, .031, 14, 5.1, .31)
        surface("tin solder", "Solder fillets", .023, .032, 24, contact=(.014, .18))
        surface("solder mask", "Solder-mask lacquer", .023, .03, 14, coat=.16)
        surface("ceramic package|ceramic insulation", "Ceramic grain", .078, .03, 44)
        light("Fine edge", 1.07, 1.22)
        light("Soft cool return", 1.13)
    if i in (21, 22, 23):
        surface("continuous fibrous surface", "Thermal protection fibres",
                .018, .034, 25, 2.1, relief=(.07, .00017))
        surface("SLA-V backshell coating|Acusil", "Backshell coating", .034, .035, 21)
        if i == 21:
            light("V8 heatshield inspection fill", 1.16, 1.2)
            light("V8 heatshield inspection key", .94, 1.19)
        else:
            surface("Radar / dielectric", "Matte antenna", .055, .041, 15)
            surface("Radar / support alloy|Brushed tank bands",
                    "Stage hardware", .009, .038, 14, 4, .26)
            surface("Engine bell Engine graphite|black restraint webbing",
                    "Engine bell and harness contrast", .055, .038, 20)
            light("Teaching daylight / broad key", .98, 1.04, (1, .963, .917))
            light("Teaching daylight / edge", 1.12, 1.13)
            light("Teaching daylight / broad fill", 1.11, 1.08)
    if i == 29:
        surface("Dragon_Dark_PV_Coverglass", "Photovoltaic glazing", .027, .017, 10, coat=.12)
        surface("Dragon_Fastener_Steel|Dragon_Machined_Aluminium", "Grapple fasteners",
                .012, .04, 21, 4.6, .27, contact=(.022, .14))
        surface("Dragon_Connector_Foil|Dragon_Trunk_Thermal_Panel",
                "Trunk and connector foil", .04, .044, 12, 1.4)
        surface("Dragon_SPAM_Warm_White", "Pressure shell", .01, .024, 16)
        light("LGT_Earth_Bounce", 1.18, 1.1)
        light("LGT_Sun", tint=(1, .98, .95))
    if i == 30:
        surface("EMU:.*emusuit5_lambert2SG|EMU:emusuit21_lambert2SG",
                "EMU outer fabric", .015, .035, 41, 1.35, sheen=.23)
        surface("Tether / braided|Tether / woven", "Tether fibres", .013, .04, 28, 4, sheen=.21)
        surface("Tether / station handrail|SAFER / satin aluminium|SAFER / fasteners",
                "Handrail metal", .012, .043, 19, 4, .28)
        surface("SAFER / recessed|SAFER / off-white", "SAFER ports",
                .03, .023, 21, contact=(.022, .18))
        light("Broad Earth-reflected fill", 1.11)
        light("Direct sunlight")
    require(materials and lights, "No editable surfaces or lights for " + shot)


def snapshot(s):
    r = s.render
    return dict(scene=s.name, camera=s.camera.name,
                frames=[s.frame_start, s.frame_end], fps=[r.fps, r.fps_base],
                resolution=[r.resolution_x, r.resolution_y, r.resolution_percentage],
                render_engine=r.engine, samples=s.cycles.samples,
                layers=[layer.name for layer in s.view_layers],
                meshes=len(bpy.data.meshes),
                packed=sum(bool(im.packed_file) for im in bpy.data.images),
                unpacked=[im.name for im in bpy.data.images
                          if im.source == "FILE" and not im.packed_file],
                libraries=[lib.name for lib in bpy.data.libraries])


def write_report(data):
    report.write_text(json.dumps(data, indent=2), encoding="utf-8")


require(digest(src) == expected, "Source changed")
if mode == "build":
    require(not dest.exists() and not report.exists(), "Output already exists")
    bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=False, use_scripts=False)
    scene = bpy.data.scenes[scene_name]
    before = snapshot(scene)
    require(not before["unpacked"] and not before["libraries"], "External dependency")
    apply()
    scene["R5 source"] = expected
    scene["R5 scope"] = "Material and lighting review. No visual approval."
    require(snapshot(scene) == before, "Scene configuration changed")
    bpy.context.preferences.filepaths.save_version = 0
    saved = bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True, relative_remap=False)
    require("FINISHED" in saved and dest.is_file(), "Save failed")
    write_report(dict(shot=shot, source_sha256=expected, output_sha256=digest(dest),
                      before=before, materials=materials, lights=lights,
                      reopened=False, rendered=False))
else:
    d = json.loads(report.read_text(encoding="utf-8"))
    require(digest(dest) == d["output_sha256"], "Output changed")
    bpy.ops.wm.open_mainfile(filepath=str(dest), load_ui=False, use_scripts=False)
    scene = bpy.data.scenes[scene_name]
    require(scene["R5 source"] == expected and snapshot(scene) == d["before"],
            "Reopen mismatch")
    for name, role in d["materials"].items():
        mat = bpy.data.materials[name]
        require(mat["R5 treatment"] == role, name)
        require(any(n.label == "R5 / " + role and n.type == "MATH" and n.outputs[0].is_linked
                    for n in mat.node_tree.nodes), "Disconnected roughness on " + name)
    for name, settings in d["lights"].items():
        lamp = scene.objects[name].data
        for key in ("energy", "size", "angle"):
            if settings[key] is not None:
                require(abs(getattr(lamp, key) - settings[key]) < .001, name)
        require(max(abs(x-y) for x, y in zip(lamp.color, settings["color"])) < .001, name)
    d["reopened"] = True
    write_report(d)
    print("PASS", shot, len(d["materials"]), "materials", len(d["lights"]), "lights")
