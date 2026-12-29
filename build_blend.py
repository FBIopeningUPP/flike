#!/usr/bin/env python3
"""
Headless Blender script to assemble the exported 2" and 3.5" FPV frames into
clean, ready-to-edit .blend files (metric mm unit scale 0.001, organized
collections, procedural carbon fiber & metal shaders, clearance proxies,
studio lighting, and isometric camera) plus preview renders.

Run with:
  blender --background --python /home/milind/Designs/flike/build_blend.py
"""

import json
import math
import os
import sys

import bpy
from mathutils import Vector


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001  # 1 Blender Unit = 1 mm
    scene.unit_settings.length_unit = "MILLIMETERS"
    return scene


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def make_carbon_mat(name="Carbon_Fiber_Mat", base_val=0.06):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.34
    bsdf.inputs["Metallic"].default_value = 0.12
    # Subtle fine realistic 3K carbon weave (NOT oversized checkerboard!)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.8, 1.8, 1.8)
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(45.0))
    checker = nt.nodes.new("ShaderNodeTexChecker")
    checker.inputs["Scale"].default_value = 1.0
    checker.inputs["Color1"].default_value = (base_val, base_val, base_val * 1.06, 1.0)
    checker.inputs["Color2"].default_value = (base_val * 2.05, base_val * 2.08, base_val * 2.2, 1.0)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.08

    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], checker.inputs["Vector"])
    nt.links.new(checker.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(checker.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    # Viewport / Workbench dark charcoal matte carbon color
    mat.diffuse_color = (base_val * 1.45, base_val * 1.48, base_val * 1.58, 1.0)
    mat.metallic = 0.15
    mat.roughness = 0.36
    return mat


def make_tpu_mat(name="TPU_Racing_Red", color=(0.82, 0.09, 0.08)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.44
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.42
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.12
    # Also set viewport diffuse_color so Workbench renders exact vibrant red!
    mat.diffuse_color = (*color, 1.0)
    mat.roughness = 0.44
    return mat


def make_metal_mat(name, color, metallic=0.92, roughness=0.25):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    mat.diffuse_color = (*color, 1.0)
    mat.metallic = metallic
    mat.roughness = roughness
    return mat


def make_glass_proxy_mat(name, color, alpha=0.14):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Alpha"].default_value = alpha
    bsdf.inputs["Roughness"].default_value = 0.25
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def import_stl_object(filepath, name, col, mat):
    # Blender 4+/5+ uses wm.stl_import
    if hasattr(bpy.ops.wm, "stl_import"):
        bpy.ops.wm.stl_import(filepath=filepath, global_scale=1.0)
    else:
        bpy.ops.import_mesh.stl(filepath=filepath, global_scale=1.0)
    obj = bpy.context.selected_objects[0]
    obj.name = name
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    # Keep crisp faceted shading on PCB/chips/electronics too!
    if "plate" in name or "gummie" in name or name.startswith("ref_"):
        bpy.ops.object.shade_flat()
        if "plate" in name or "gummie" in name:
            bev = obj.modifiers.new(name="CNC_MicroBevel", type="BEVEL")
            bev.width = 0.16 if "plate" in name else 0.10
            bev.segments = 2
            bev.limit_method = "ANGLE"
            bev.angle_limit = math.radians(38.0)
    else:
        bpy.ops.object.shade_smooth()
        if hasattr(obj.data, "use_auto_smooth"):
            obj.data.use_auto_smooth = True
    return obj


def add_clearance_proxies(cfg, col):
    """Add prop disc circles & DJI O4 Lite + Analog Nano camera boxes (viewport wireframe)."""
    s = cfg["wheelbase"] / (2.0 * math.sqrt(2.0))
    mx = cfg.get("motor_x") or s
    my = cfg.get("motor_y") or s
    prop_r = cfg["prop_in"] * 25.4 / 2.0
    prop_z = cfg["t_bot"] + (10.0 if cfg["name"] == "2in" else 13.0)
    prop_mat = make_glass_proxy_mat("Proxy_Prop_Mat", (0.15, 0.65, 1.0), 0.12)

    for idx, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=64,
            radius=prop_r,
            depth=0.6,
            location=(sx * mx, sy * my, prop_z),
        )
        p = bpy.context.active_object
        p.name = f"PROXY_prop_disc_{idx+1}"
        p.display_type = "WIRE"
        p.hide_render = True
        p.data.materials.append(prop_mat)
        for c in list(p.users_collection):
            c.objects.unlink(p)
        col.objects.link(p)

    tilt = -cfg.get("cam_slot_tilt_deg", 28.0)
    # DJI O4 Lite camera adapter proxy (14 x 11 x 20 mm)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]))
    cam_box = bpy.context.active_object
    cam_box.name = "PROXY_DJI_O4_Lite_cam_14x20"
    cam_box.scale = (14.0, 11.0, 20.0)
    cam_box.rotation_euler = (math.radians(tilt), 0.0, 0.0)
    cam_box.display_type = "WIRE"
    cam_box.hide_render = True
    for c in list(cam_box.users_collection):
        c.objects.unlink(cam_box)
    col.objects.link(cam_box)

    # Full-size 19x19 mm Micro camera proxy on 3.5"
    if cfg["name"] == "3.5in":
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]))
        micro_box = bpy.context.active_object
        micro_box.name = "PROXY_FullSize_Micro_19x19"
        micro_box.scale = (19.0, 19.0, 19.0)
        micro_box.rotation_euler = (math.radians(tilt), 0.0, 0.0)
        micro_box.display_type = "WIRE"
        micro_box.hide_render = True
        for c in list(micro_box.users_collection):
            c.objects.unlink(micro_box)
        col.objects.link(micro_box)

    # Analog nano camera proxy (14 x 12 x 14 mm)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]))
    ana_box = bpy.context.active_object
    ana_box.name = "PROXY_Analog_Nano_14x14"
    ana_box.scale = (14.0, 12.0, 14.0)
    ana_box.rotation_euler = (math.radians(tilt), 0.0, 0.0)
    ana_box.display_type = "WIRE"
    ana_box.hide_render = True
    for c in list(ana_box.users_collection):
        c.objects.unlink(ana_box)
    col.objects.link(ana_box)

    def add_wire_box(name, size_xyz, loc_xyz, rot_z_deg=0.0, hide_viewport=False):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc_xyz)
        obj = bpy.context.active_object
        obj.name = name
        obj.scale = size_xyz
        obj.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
        obj.display_type = "WIRE"
        obj.hide_render = True
        obj.hide_set(hide_viewport)
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        col.objects.link(obj)
        return obj

    t_bot = cfg["t_bot"]
    is_35 = cfg["name"] == "3.5in"
    # 1. 45°-rotated 25.5x25.5 AIO FC/ESC (approx 30x30x5 mm on 2 mm gummies)
    add_wire_box("PROXY_AIO_25p5_45deg", (30.0, 30.0, 5.0), (0.0, 0.0, t_bot + 2.0 + 2.5), rot_z_deg=45.0)
    # 2. HDZero Race V3 VTX (28 x 32 x 5 mm, 20x20 mounting, stacked above AIO w/ grommets)
    vtx_z = t_bot + (9.0 if not is_35 else 10.5) + 2.5
    add_wire_box("PROXY_HDZero_RaceV3_28x32x5", (28.0, 32.0, 5.0), (0.0, 0.0, vtx_z), rot_z_deg=0.0)
    # 3. DJI O4 Lite VTX board (30.5 x 30.5 x 5 mm, toggleable alternative to Race V3)
    add_wire_box("PROXY_DJI_O4_Lite_VTX_30p5x30p5x5", (30.5, 30.5, 5.0), (0.0, 0.0, vtx_z), rot_z_deg=0.0, hide_viewport=True)
    # 4. TBS Unify Pro32 Nano 5G8 (15 x 13 x 2.5 mm, rear deck / upper slot alternative)
    add_wire_box("PROXY_TBS_Pro32_Nano_15x13x2p5", (15.0, 13.0, 2.5), (0.0, -10.0 if not is_35 else -12.0, t_bot + cfg["h_stack"] - 2.0), rot_z_deg=0.0)
    # 5. ELRS Nano RX (EP1/RP1: 18 x 10 x 3 mm sideways in rear bay ahead of standoffs!)
    rx_y = cfg["rear_so_y"] + (6.8 if not is_35 else 7.8)
    add_wire_box("PROXY_ELRS_Nano_RX_18x10x3", (18.0, 10.0, 3.0), (0.0, rx_y, t_bot + 3.5), rot_z_deg=0.0)


def setup_studio(cfg, col):
    wb = cfg["wheelbase"]
    # Clean bright studio backdrop (Kayoumini product-render aesthetic!)
    world = bpy.data.worlds.new("StudioWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.86, 0.87, 0.89, 1.0)
        bg.inputs["Strength"].default_value = 0.52
    world.color = (0.86, 0.87, 0.89)

    # Seamless light studio floor catching crisp contact shadows
    floor_mat = bpy.data.materials.new("Studio_Floor_Mat")
    floor_mat.use_nodes = True
    f_bsdf = floor_mat.node_tree.nodes.get("Principled BSDF")
    f_bsdf.inputs["Base Color"].default_value = (0.86, 0.87, 0.89, 1.0)
    f_bsdf.inputs["Roughness"].default_value = 0.72
    floor_mat.diffuse_color = (0.86, 0.87, 0.89, 1.0)
    bpy.ops.mesh.primitive_plane_add(size=wb * 14.0, location=(0.0, 0.0, -1.94))
    floor_obj = bpy.context.active_object
    floor_obj.name = "Studio_Floor"
    floor_obj.data.materials.append(floor_mat)
    for c in list(floor_obj.users_collection):
        c.objects.unlink(floor_obj)
    col.objects.link(floor_obj)

    # Balanced Key, Fill, Rim studio lights (rich shadows, zero washout!)
    lights = [
        ("Key_Light", "AREA", (wb * 0.9, wb * 0.9, wb * 1.15), 72000.0 * (wb / 105.0) ** 2, wb * 0.55),
        ("Fill_Light", "AREA", (-wb * 1.2, wb * 0.45, wb * 0.7), 18000.0 * (wb / 105.0) ** 2, wb * 1.1),
        ("Rim_Light", "AREA", (0.0, -wb * 1.25, wb * 0.85), 42000.0 * (wb / 105.0) ** 2, wb * 0.8),
    ]
    target = Vector((0.0, 6.0, cfg["h_stack"] * 0.40))
    for lname, ltype, loc, energy, size in lights:
        ldata = bpy.data.lights.new(lname, type=ltype)
        ldata.energy = energy
        ldata.size = size
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.location = loc
        direction = target - lobj.location
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        col.objects.link(lobj)

    # Full-frame low aggressive 3/4 Kayoumini hero camera (all 4 red bumpers clearly visible!)
    cam_data = bpy.data.cameras.new("Hero_Camera")
    cam_data.lens = 50.0
    cam_data.clip_start = 0.5
    cam_data.clip_end = 5000.0
    cam_obj = bpy.data.objects.new("Hero_Camera", cam_data)
    cam_obj.location = (wb * 1.05, wb * 1.48, wb * 0.62)
    direction = target - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    # Clean exposure tuning for AgX so blacks stay deep charcoal & red pops crimson!
    bpy.context.scene.view_settings.exposure = -0.35

    # Viewport clipping in mm
    for area in bpy.context.screen.areas if bpy.context.screen else []:
        if area.type == "VIEW_3D":
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.clip_start = 0.2
                    space.clip_end = 5000.0


def add_real_refer_cad(cfg, col, mat_alu, mat_pcb_blk, mat_pcb_grn, mat_cam, mat_motor, mat_rx):
    """Import real manufacturer/community STEP->STL meshes from refer-cad/cache_stl/ if present."""
    cache_dir = "/home/milind/Designs/flike/refer-cad/cache_stl"
    if not os.path.isdir(cache_dir):
        return False

    def load_mesh(filename, obj_name, mat, loc=(0, 0, 0), rot_deg=(0, 0, 0), origin_shift=None, hide_render=False, rot_mode="XYZ"):
        path = os.path.join(cache_dir, filename)
        if not os.path.isfile(path):
            return None
        if hasattr(bpy.ops.wm, "stl_import"):
            bpy.ops.wm.stl_import(filepath=path, global_scale=1.0)
        else:
            bpy.ops.import_mesh.stl(filepath=path, global_scale=1.0)
        obj = bpy.context.selected_objects[0]
        obj.name = obj_name
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        col.objects.link(obj)
        if obj.data.materials:
            obj.data.materials[0] = mat
        else:
            obj.data.materials.append(mat)
        bpy.ops.object.shade_smooth()
        if origin_shift is not None:
            for v in obj.data.vertices:
                v.co.x -= origin_shift[0]
                v.co.y -= origin_shift[1]
                v.co.z -= origin_shift[2]
            obj.data.update()
        obj.location = loc
        obj.rotation_mode = rot_mode
        obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        obj.hide_render = hide_render
        obj.hide_set(hide_render)
        return obj

    t_bot = cfg["t_bot"]
    h_stack = cfg["h_stack"]
    tilt = cfg.get("cam_slot_tilt_deg", 28.0)
    is_35 = cfg["name"] == "3.5in"
    mx = cfg.get("motor_x") or (cfg["wheelbase"] / (2.0 * math.sqrt(2.0)))
    my = cfg.get("motor_y") or mx

    # 1. Real NeutronRC AT32 AIO (45° diamond, Z=-3.05..+4.46 -> seated 1.0 mm above bottom CF)
    aio_z = t_bot + 1.0 + 3.05
    load_mesh("neutronrc_at32_aio.stl", "REAL_NeutronRC_AT32_AIO", mat_pcb_blk,
              loc=(0.0, 0.0, aio_z), rot_deg=(0.0, 0.0, 45.0))

    # 2. Real DJI O4 Lite VTX (Z=-2.80..+3.24 -> seated right under top plate w/ 0.8 mm gap)
    vtx_z = t_bot + h_stack - 3.24 - 0.8
    load_mesh("dji_o4_lite_vtx.stl", "REAL_DJI_O4_Lite_VTX", mat_alu,
              loc=(0.0, 0.0, vtx_z), rot_deg=(0.0, 0.0, 0.0))

    # 3. Toggleable REAL HDZero Race V2 VTX (hidden in O4 render so no overlap!)
    load_mesh("hdzero_race2.stl", "REAL_HDZero_RaceV2_VTX", mat_pcb_grn,
              loc=(0.0, 0.0, t_bot + h_stack - 3.5), rot_deg=(90.0, 0.0, 0.0), hide_render=True)

    # 4. Real Camera: DJI O4 Lite cam (2") / Caddx Ratel Pro V2 19mm (3.5" — toggleable O4!)
    if not is_35:
        # O4 Lite cam: width=Y(-22.96..-8.96), lens points +X -> rotZ(90) aligns +Y, then rotX(+tilt) pitches UP!
        load_mesh("dji_o4_lite_cam.stl", "REAL_DJI_O4_Lite_Cam", mat_cam,
                  loc=(0.0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                  rot_deg=(tilt, 0.0, 90.0),
                  origin_shift=(71.0, -15.96, -5.0),
                  rot_mode="XZY")
    else:
        # Caddx Ratel Pro V2 18.95x18.95 mm: lens points +Z -> rotX(-90 + tilt)
        load_mesh("caddx_ratel_pro_v2.stl", "REAL_Caddx_Ratel_Pro_V2_19mm", mat_cam,
                  loc=(0.0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                  rot_deg=(-90.0 + tilt, 0.0, 0.0),
                  origin_shift=(0.0, 0.0, -4.0))
        load_mesh("dji_o4_lite_cam.stl", "REAL_DJI_O4_Lite_Cam", mat_cam,
                  loc=(0.0, cfg["cam_pivot_y"], cfg["cam_pivot_z"]),
                  rot_deg=(tilt, 0.0, 90.0),
                  origin_shift=(71.0, -15.96, -5.0), hide_render=True, rot_mode="XZY")

    # 5. Real HGLRC 1804 Brushless motors x4 on 3.5" (base Z=-10.00 seated on top of bottom plate!)
    if is_35:
        for idx, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            load_mesh("hglrc_1804_motor.stl", f"REAL_HGLRC_1804_Motor_{idx+1}", mat_motor,
                      loc=(sx * mx, sy * my, t_bot + 10.00), rot_deg=(0.0, 0.0, 0.0))

    # 6. Real Nano RX Pro tucked in rear bay ahead of standoffs
    load_mesh("nano_rx_pro.stl", "REAL_Nano_RX_Pro", mat_rx,
              loc=(0.0, cfg["rear_so_y"] + 7.5, t_bot + 2.8), rot_deg=(90.0, 0.0, 0.0))
    return True


def build_blend(manifest_path, out_blend, render_path):
    with open(manifest_path, "r") as f:
        man = json.load(f)
    cfg = man["cfg"]
    scene = reset_scene()

    col_cf = get_or_create_collection("Carbon_Plates")
    col_tpu = get_or_create_collection("TPU_Parts")
    col_hw = get_or_create_collection("Hardware")
    col_el = get_or_create_collection("Reference_Electronics")
    col_real = get_or_create_collection("Real_Refer_CAD")
    col_px = get_or_create_collection("Clearance_Proxies")
    col_st = get_or_create_collection("Studio")

    mat_cf = make_carbon_mat("Carbon_Fiber_3K", 0.012)
    mat_cf_cam = make_carbon_mat("Carbon_Fiber_CamSide", 0.010)
    mat_tpu = make_tpu_mat("TPU_Amber_Gold", (0.86, 0.56, 0.06))
    mat_so = make_metal_mat("Anodized_Crimson_Standoff", (0.58, 0.032, 0.030), metallic=0.88, roughness=0.22)
    mat_sc = make_metal_mat("Stainless_M2_Screw", (0.82, 0.84, 0.88), metallic=0.96, roughness=0.16)
    # Realistic electronics shaders (PCB, heatsink, gold pads, red gummies, dark camera, sapphire glass!)
    mat_pcb_blk = make_metal_mat("PCB_Matte_Black", (0.045, 0.052, 0.058), metallic=0.05, roughness=0.45)
    mat_pcb_grn = make_metal_mat("PCB_DJI_Green", (0.04, 0.16, 0.09), metallic=0.05, roughness=0.42)
    mat_alu = make_metal_mat("Brushed_Alu_Heatsink", (0.34, 0.36, 0.39), metallic=0.90, roughness=0.30)
    mat_gold = make_metal_mat("ENIG_Gold_Pads", (0.88, 0.68, 0.16), metallic=0.96, roughness=0.18)
    mat_ic = make_metal_mat("IC_Epoxy_Black", (0.06, 0.06, 0.07), metallic=0.0, roughness=0.52)
    mat_gum_red = make_tpu_mat("Silicone_Gummy_Red", (0.68, 0.04, 0.04))
    mat_cam_body = make_metal_mat("Cam_Anodized_Dark", (0.09, 0.095, 0.11), metallic=0.65, roughness=0.34)
    mat_lens = make_metal_mat("Lens_Sapphire_Glass", (0.04, 0.16, 0.44), metallic=0.85, roughness=0.04)

    for p in man["parts"]:
        pname = p["name"]
        grp = p["group"]
        if grp == "Carbon_Plates":
            col = col_cf
            mat = mat_cf_cam if "camera_side" in pname else mat_cf
        elif grp == "TPU_Parts":
            col = col_tpu
            mat = mat_tpu
        elif grp == "Reference_Electronics":
            col = col_el
            if "gummies" in pname:
                mat = mat_gum_red
            elif "pads" in pname or "connectors" in pname:
                mat = mat_gold
            elif "usbc" in pname or "heatsink" in pname or "spacer" in pname:
                mat = mat_alu
            elif "vtx_pcb" in pname:
                mat = mat_pcb_grn
            elif "aio_pcb" in pname:
                mat = mat_pcb_blk
            elif "glass" in pname:
                mat = mat_lens
            elif "cam_" in pname:
                mat = mat_cam_body
            else:
                mat = mat_ic
        else:
            col = col_hw
            mat = mat_sc if "screw" in pname else mat_so
        import_stl_object(p["stl"], pname, col, mat)

    add_clearance_proxies(cfg, col_px)
    mat_motor = make_metal_mat("Motor_Anodized_Titanium", (0.20, 0.22, 0.25), metallic=0.92, roughness=0.24)
    has_real = add_real_refer_cad(cfg, col_real, mat_alu, mat_pcb_blk, mat_pcb_grn, mat_cam_body, mat_motor, mat_pcb_grn)
    # Default view: show REAL refer-cad models whenever present (procedural dummy stays toggleable)!
    if has_real:
        col_el.hide_render = True
        col_el.hide_viewport = True
        col_real.hide_render = False
        col_real.hide_viewport = False
    setup_studio(cfg, col_st)

    # Save .blend file first
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    print(f"[{cfg['name']}] Saved Blender assembly: {out_blend}")

    # Render gorgeous bright Kayoumini-style hero shot!
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 900
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = render_path
    # Prefer BLENDER_EEVEE for real shadows, glossy metal, & 3K carbon weave; fallback to bright Workbench!
    rendered = False
    try:
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = 32
        bpy.ops.render.render(write_still=True)
        print(f"[{cfg['name']}] Rendered EEVEE preview: {render_path}")
        rendered = True
        # Also render dedicated REAL-CAD hero shot using user's actual refer-cad STEP models!
        if has_real:
            col_el.hide_render = True
            col_real.hide_render = False
            real_path = render_path.replace("_3d_blender_preview.png", "_real_cad_preview.png")
            scene.render.filepath = real_path
            bpy.ops.render.render(write_still=True)
            print(f"[{cfg['name']}] Rendered REAL refer-cad preview: {real_path}")
            col_el.hide_render = False
            col_real.hide_render = True
    except Exception as exc:
        print(f"[{cfg['name']}] EEVEE unavailable ({exc}), falling back to bright Workbench")
    if not rendered:
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        scene.display.shading.show_shadows = True
        scene.display.shading.show_cavity = True
        scene.display.shading.cavity_type = "WORLD"
        scene.display.shading.show_object_outline = True
        scene.display.shading.object_outline_color = (0.05, 0.05, 0.06)
        scene.display.shading.background_type = "WORLD"
        try:
            bpy.ops.render.render(write_still=True)
            print(f"[{cfg['name']}] Rendered bright Workbench preview: {render_path}")
        except Exception as exc:
            print(f"[{cfg['name']}] Headless render skipped: {exc}")


def main():
    base = "/home/milind/Designs/flike/assembled_output"
    stl_dir = os.path.join(base, "parts_stl")
    prev_dir = os.path.join(base, "previews")
    os.makedirs(prev_dir, exist_ok=True)
    for name in ("2in", "3.5in"):
        build_blend(
            os.path.join(stl_dir, f"{name}_manifest.json"),
            os.path.join(base, f"{name}_frame_assembled.blend"),
            os.path.join(prev_dir, f"{name}_3d_blender_preview.png"),
        )


main()
